"""Freeze one or more reports in one read-only, consistent SQLite transaction.

Only the platform's pure evidence-path functions are imported. There is no Controller or Store.
The generated JSON is the sole input to export_report_pptx.mjs. Image paths
must be in --artifact-root and match the registered hash before export.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.common import APIError
from backend.evidence_paths import evidence_path


PROTECTED = Path('D:/qoskit-workspace')


def checked(path):
    value = Path(path).absolute()
    # Reject the named protected tree before resolving links or opening it.
    if value == PROTECTED or PROTECTED in value.parents:
        raise ValueError('Protected workspace is outside report scope')
    value = value.resolve()
    if value == PROTECTED or PROTECTED in value.parents:
        raise ValueError('Protected workspace is outside report scope')
    return value


def result_artifacts(result):
    if not isinstance(result, dict):
        return
    yield from result.get('artifacts', [])
    if isinstance(result.get('selectionResult'), dict):
        yield from result['selectionResult'].get('artifacts', [])


def _read_report(connection, workflow_id, artifact_root, generated_at):
    # Standalone fixtures may have an arbitrary artifact root. An installed
    # project keeps the database under data/; resolve its registrations against
    # this copy and still enforce the caller's narrower --artifact-root.
    db_file = Path(connection.execute('PRAGMA database_list').fetchone()[2])
    project = artifact_root
    if db_file.parent.name.casefold() == 'data' and artifact_root.is_relative_to(db_file.parent.parent):
        project = db_file.parent.parent
    row = connection.execute('SELECT payload FROM platform_workflows WHERE id=?', (workflow_id,)).fetchone()
    if row is None:
        raise ValueError('Workflow not found: ' + workflow_id)
    workflow = json.loads(row[0])
    if workflow.get('id') != workflow_id:
        raise ValueError('Workflow identity mismatch: ' + workflow_id)
    nodes, artifacts = [], {}
    for node in workflow['nodes']:
        attempts = [json.loads(r[0]) for r in connection.execute(
            'SELECT payload FROM platform_attempts WHERE workflow_id=? AND node_id=? ORDER BY number',
            (workflow_id, node['id']))]
        decisions = [json.loads(r[0]) for r in connection.execute(
            'SELECT payload FROM platform_decisions WHERE workflow_id=? AND node_id=? ORDER BY rowid',
            (workflow_id, node['id']))]
        nodes.append({'node': node, 'attempts': attempts, 'decisions': decisions})
        for attempt in attempts:
            for artifact in result_artifacts(attempt.get('result')):
                record = connection.execute('SELECT path,sha256,payload FROM platform_artifacts WHERE id=?',
                                            (artifact['id'],)).fetchone()
                if record is None:
                    raise ValueError('Unregistered artifact: ' + artifact['id'])
                if record[1] != artifact['sha256']:
                    raise ValueError('Result and registry hashes differ: ' + artifact['id'])
                if json.loads(record[2]).get('kind') != artifact.get('kind'):
                    raise ValueError('Result and registry types differ: ' + artifact['id'])
                try:
                    path = evidence_path(project, record[0], parent=artifact_root)
                except APIError as exc:
                    raise ValueError('Artifact is outside explicit root: ' + artifact['id']) from exc
                artifacts[artifact['id']] = {**json.loads(record[2]), 'id': artifact['id'],
                    'path': str(path), 'sha256': record[1]}
    # Freeze receipt evidence in this same read transaction. Keep the original
    # workflow/results verbatim; reader rendering derives its own display copy.
    stopped_receipts = []
    if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='platform_effects'").fetchone():
        for r in connection.execute(
                "SELECT attempt_id,operation_id,result FROM platform_effects WHERE workflow_id=? AND state IN ('cancelled','failed_after_shutdown') ORDER BY operation_id", (workflow_id,)):
            try:
                receipt = json.loads(r[2])
            except (TypeError, ValueError):
                continue
            if isinstance(receipt, dict):
                stopped_receipts.append({'workflowId': workflow_id, 'attemptId': r[0], 'operationId': r[1], 'receipt': receipt})
    committed = {}
    if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='parameters'").fetchone():
        resources = set(workflow.get('resourceIds') or [])
        resources.update(n.get('resourceId') for n in workflow['nodes'] if n.get('resourceId'))
        for resource in sorted(resources):
            prefix = workflow_id + ':' + resource + ':'
            values = {}
            for name, encoded, revision in connection.execute(
                    'SELECT name,value,revision FROM parameters WHERE substr(name,1,?)=? ORDER BY name', (len(prefix), prefix)):
                try:
                    value = json.loads(encoded)
                except (ValueError, TypeError):
                    continue
                if type(value) in (int, float) and math.isfinite(value) and type(revision) is int and revision >= 0:
                    values[name[len(prefix):]] = {'value': value, 'revision': revision}
            if values:
                committed[resource] = values
    return {'schema': 'qcal-report/1', 'generatedAt': generated_at,
        'source': 'recorded_data_only', 'workflow': workflow, 'nodes': nodes,
        'workflowComplete': workflow.get('workflowComplete') is True,
        'artifactRoot': str(artifact_root), 'artifactIndex': artifacts,
        'stoppedReceipts': stopped_receipts,
        'committedParameters': {'schema': 'qcal-report-committed-parameters/1', 'resources': committed},
        'snapshotSemantics': 'Consistent read-only SQLite snapshot. Ongoing attempts remain incomplete. Image bytes verified against registered SHA256.'}


def _verify_images(artifacts):
    for artifact in artifacts.values():
        if artifact.get('kind') == 'image':
            actual = hashlib.sha256(Path(artifact['path']).read_bytes()).hexdigest()
            if actual != artifact['sha256']:
                raise ValueError('Image integrity mismatch: ' + artifact['id'])


GATE_STEPS = ('sq_shape_rabi_amplitude_repeat5', 'sq_shape_half_verify', 'sq_drag_half_scan', 'sq_drag_irb')


def attach_smart_children(connection, report, artifact_root, generated_at):
    parent = report['workflow']
    smart = parent.get('smartRun') or {}
    if smart.get('schema') != 'q11-full-same-gate/1':
        return
    current = smart.get('children', {})
    history = smart.get('childrenHistory', [])
    if not isinstance(current, dict) or set(current) - set(GATE_STEPS) or not isinstance(history, list):
        raise ValueError('Invalid linked Q11 gate workflow index')
    refs = [(item['procedureId'], item['workflowId'], False) for item in history]
    refs.extend((method, current[method], True) for method in GATE_STEPS if method in current)
    seen = set()
    report['smartGateReports'] = []
    for method, child_id, is_current in refs:
        if method not in GATE_STEPS or child_id in seen or child_id == parent['id']:
            raise ValueError('Ambiguous linked Q11 gate workflow')
        seen.add(child_id)
        child = _read_report(connection, child_id, artifact_root, generated_at)
        wf = child['workflow']
        origin = wf.get('observedResourceBinding') or {}
        budget_parent = (wf.get('budget') or {}).get('parent') or {}
        link = wf.get('smartParent') or {}
        if (link.get('workflowId') != parent['id'] or link.get('procedureId') != method
                or budget_parent.get('parentWorkflowId') != parent['id']
                or origin.get('sourceWorkflowId') != parent['id']
                or origin.get('sourceAdapterProfileHash') != parent.get('adapterProfileHash')
                or origin.get('resourceId') != 'Q11' or wf.get('resourceIds') != ['Q11'] or wf.get('mode') != 'real'
                or [n['node']['procedureId'] for n in child['nodes']] != [method]):
            raise ValueError('Linked gate workflow does not match its parent, method and physical configuration')
        report['smartGateReports'].append({'procedureId': method, 'current': is_current, 'report': child})
        for key, artifact in child['artifactIndex'].items():
            previous = report['artifactIndex'].get(key)
            if previous and (previous['sha256'], previous['kind']) != (artifact['sha256'], artifact['kind']):
                raise ValueError('Artifact identity collision in linked gate workflows')
            report['artifactIndex'][key] = artifact


def snapshot_many(db, workflow_ids, artifact_root):
    if not workflow_ids or any(not isinstance(value, str) or not value.strip() for value in workflow_ids):
        raise ValueError('At least one explicit workflow ID is required')
    if len(set(workflow_ids)) != len(workflow_ids):
        raise ValueError('Duplicate workflow IDs are not allowed')
    db, artifact_root = checked(db), checked(artifact_root)
    generated_at = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as connection:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        reports = [_read_report(connection, workflow_id, artifact_root, generated_at) for workflow_id in workflow_ids]
        for report in reports:
            attach_smart_children(connection, report, artifact_root, generated_at)
        connection.rollback()
    # Hash files only after releasing the consistent, read-only database view.
    for report in reports:
        _verify_images(report['artifactIndex'])
    if len(reports) == 1:
        return reports[0]
    return {'schema': 'qcal-report-bundle/1', 'generatedAt': generated_at, 'source': 'recorded_data_only',
        'reports': reports,
        'snapshotSemantics': 'All tasks frozen in one read-only SQLite transaction. Each task retains its own profile, attempts and acceptance; no cross-task calibration reuse or merged pass status.'}


def snapshot(db, workflow_id, artifact_root):
    return snapshot_many(db, [workflow_id], artifact_root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True)
    parser.add_argument('--workflow', required=True)
    parser.add_argument('--additional-workflow', action='append', default=[], help='Additional explicit task ID; repeat for more tasks')
    parser.add_argument('--artifact-root', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = checked(args.output)
    if output.exists():
        raise ValueError('Use a new snapshot filename; existing snapshots are immutable')
    report = snapshot_many(args.db, [args.workflow, *args.additional_workflow], args.artifact_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    reports = report.get('reports', [report])
    summary = {'snapshot': str(output)}
    if len(reports) == 1:
        summary.update(nodes=len(report['nodes']), workflowComplete=report['workflowComplete'],
                       artifacts=len(report['artifactIndex']))
    else:
        summary['workflows'] = [{'id': item['workflow']['id'], 'nodes': len(item['nodes']),
            'workflowComplete': item['workflowComplete'], 'artifacts': len(item['artifactIndex'])}
            for item in reports]
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
