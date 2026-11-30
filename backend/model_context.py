"""Bounded, read-only context handed to the model before a decision.

Everything here inspects persisted state or registered evidence only; no
method acquires, plans or mutates a workflow.
"""
import hashlib
import json

from . import workflow_budget as task_budget
from .acquisition_budget import sampling_context
from .common import APIError, checked_path, file_hash, number
from .evidence_paths import evidence_path
from .prior_failure_context import (CHECKED_JSON_NAMES, MAX_CASES, MAX_CANDIDATES,
                                    load_audited_bindings, eligible_header, project_failure_case, bounded_context)


class ModelContext:
    def _model_readout_rescan_context(self, rt, wf, node, effective_parameters):
        """Read-only attestation for model bounds; never release or mutate a pin."""
        marker = wf.get('readoutRevalidations', {}).get(node['resourceId'])
        context = {'state': None, 'eligible': False, 'reason': '当前没有固定读出重建'}
        if node['procedureId'] != 'ro_optimize' or not isinstance(marker, dict) or marker.get('state') not in ('active', 'fixed_failed'):
            return context
        context.update(state=marker['state'], reason='固定候选尚未满足当前失败尝试及工作点核验；保留采样参数，未开放重扫')
        if (marker.get('state') != 'fixed_failed' or marker.get('optimizerNodeId') != node['id']
                or wf.get('currentNodeId') != node['id'] or not marker.get('id')):
            return context
        values, versions = marker.get('values'), marker.get('parameterVersions')
        committed, current_versions = self._parameters(rt, wf, {**node, 'parameterOverrides': {}})
        keys = ('readout_hz', 'readout_amp')
        if (not isinstance(values, dict) or not isinstance(versions, dict)
                or any(k not in values or not number(values[k]) or type(versions.get(k)) is not int for k in keys)
                or any(not self._same_parameter(value, committed.get(k))
                       or not self._same_parameter(value, effective_parameters.get(k))
                       or versions.get(k) != current_versions.get(k, 0) for k, value in values.items())):
            return context
        result = node.get('result') or {}
        attempt_id = node.get('latestAttemptId')
        actual = result.get('parameters') or {}
        if (not isinstance(attempt_id, str) or not attempt_id or marker.get('lastFixedAttemptId') != attempt_id
                or result.get('dataKind') != 'real' or result.get('partial') or result.get('stale')
                or result.get('quality', {}).get('status') != 'failed'
                or not isinstance(actual, dict)
                or any(not self._same_parameter(actual.get(k), values[k]) for k in keys)
                or actual.get('amplitudes') != [values['readout_amp']]):
            return context
        row = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=? AND workflow_id=? AND node_id=?',
                            (attempt_id, wf['id'], node['id'])).fetchone()
        if not row:
            return context
        try:
            attempt = json.loads(row['payload'])
        except (TypeError, ValueError):
            return context
        if not isinstance(attempt, dict):
            return context
        recorded_marker = attempt.get('readoutRevalidation') or {}
        if (attempt.get('mode') != 'real' or attempt.get('procedureId') != node['procedureId']
                or attempt.get('state') != 'attention' or not attempt.get('endedAt') or attempt.get('result') != result
                or not isinstance(recorded_marker, dict)
                or recorded_marker.get('id') != marker['id'] or recorded_marker.get('values') != values
                or recorded_marker.get('parameterVersions') != versions
                or any(attempt.get('parameterVersions', {}).get(k, 0) != current_versions.get(k, 0) for k in keys)):
            return context
        effects = list(rt.db.execute('SELECT operation_id,state,request,result FROM platform_effects WHERE workflow_id=? AND attempt_id=?',
                                    (wf['id'], attempt_id)))
        if (not isinstance(attempt.get('operationId'), str) or not attempt['operationId']
                or (attempt.get('verificationOperationId') is not None
                    and not isinstance(attempt['verificationOperationId'], str))):
            return context
        expected_operations = {attempt['operationId']}
        if attempt.get('verificationOperationId'):
            expected_operations.add(attempt['verificationOperationId'])
        if (not effects or any(e['state'] != 'completed' for e in effects) or self._has_lease(rt, wf['id'])
                or not all(isinstance(op, str) and op for op in expected_operations)
                or {e['operation_id'] for e in effects} != expected_operations
                or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (wf['id'],)).fetchone()):
            return context
        for effect in effects:
            try:
                request, receipt = json.loads(effect['request']), json.loads(effect['result'])
            except (TypeError, ValueError):
                return context
            if not isinstance(request, dict) or not isinstance(receipt, dict):
                return context
            if (any(request.get(k) != value for k, value in {'runId': wf['id'], 'nodeId': node['id'],
                    'resourceId': node['resourceId'], 'procedureId': node['procedureId'], 'attemptId': attempt_id,
                    'operationId': effect['operation_id']}.items()) or receipt.get('dataKind') != 'real' or receipt.get('partial')
                    or not isinstance(request.get('readoutRevalidation'), dict)
                    or request['readoutRevalidation'].get('id') != marker['id']):
                return context
            for evidence_parameters in (request.get('parameters'), receipt.get('parameters')):
                if (not isinstance(evidence_parameters, dict)
                        or any(not self._same_parameter(evidence_parameters.get(k), values[k]) for k in keys)
                        or evidence_parameters.get('amplitudes') != [values['readout_amp']]):
                    return context
        context.update(eligible=True, reason='当前固定点失败记录、实际工作点与已提交读出版本一致；只允许明确成对范围请求，仍需原控制器和计划复核')
        return context

    def _decision_execution_constraints(self, wf, node, payload):
        """Explain existing limits and saved scan geometry; never plan or acquire."""
        constraints = {
            'maximumTotalShots': self.profile.get('maximumTotalShots'),
            'maximumPoints': self.profile.get('maximumPoints'),
            'scope': 'per_operation',
            'maximumWorkflowShots': wf['maxTotalShots'],
            'reservedWorkflowShots': wf.get('reservedShots', 0),
            'remainingWorkflowShots': task_budget.remaining(wf, 'maxTotalShots', wf.get('reservedShots', 0)),
            'selectionAndVerificationBudgetedSeparately': True,
            'selectionAdmissionRequiresVerificationCapacity': self._physical_adapter,
            'budgetSemantics': 'maximumTotalShots 和 maximumPoints 分别限制一次原生操作。启动 selection 前必须有首测与后续独立 verification 的联合容量；该预检不扣预算，实际每个 operation 仍只预留一次。verification 只检查自身剩额，不再为首测计费；失败或取消不退还已预留预算。'}
        if task_budget.only_accounting(wf):
            constraints.update(budgetMode=task_budget.MODE, budgetSemantics='逐次记录真实操作及预留 shots。任务不设累计额度，单次原生上限与首复测要求仍须满足。')
        adapter_type = type(self.adapter)
        semantics = sampling_context(implementation_id=adapter_type.__module__ + '.' + adapter_type.__qualname__,
            profile_id=self.profile.get('id'), procedure_id=node['procedureId'])
        if semantics:
            constraints['samplingSemantics'] = semantics
        if node['procedureId'] != 'ro_power_shift':
            return constraints
        constraints['scanSemantics'] = {
            'formulaShotsPerOperation': 'frequencyPoints * powerPoints * capture_repeats * acquisitions_per_point * shots',
            'formulaPointsPerOperation': 'frequencyPoints * powerPoints * capture_repeats',
            'powerAxis': '当前 s21_power 使用已记录的 powers 数组；未显式提供时原生默认 [0.1,0.2,0.4,0.6,0.8]。',
            'ineffectivePowerAxisParameters': ['amp_start', 'amp_stop', 'readout_amp'],
            'notice': 'amp_start/amp_stop/readout_amp 不改变此方法的固定功率扫描轴，不能据此删去 0.1 档。模型仅可调整 shots、capture_repeats、acquisitions_per_point、points、span_hz；修改 readout_hz 必须回到上游读出定频并重新验证。'}
        result = node.get('result') or {}
        actual = result.get('parameters') or {}
        groups = payload.get('observations', {}).get('powerSeriesDiagnostics', {}).get('groups', [])
        series = [s for s in result.get('series', []) if isinstance(s, dict) and s.get('fit') is not True]
        values = {key: actual.get(key) for key in ('points', 'capture_repeats', 'acquisitions_per_point', 'shots')}
        recorded_powers = result.get('analysisQuality', {}).get('powers_waveform_scale')
        confirmed = (all(type(value) is int and value > 0 for value in values.values()) and bool(groups) and bool(series)
                     and isinstance(recorded_powers, list) and all(number(v) for v in recorded_powers)
                     and sorted(recorded_powers) == [g['powerWaveformScale'] for g in groups]
                     and len(series) == len(groups) * values['capture_repeats']
                     and all(g['captureCount'] == values['capture_repeats'] and g['sameFrequencyGrid'] and g['uniqueCaptureLabels'] for g in groups)
                     and all(len(s.get('x', [])) == values['points'] and len(s.get('y', [])) == values['points'] for s in series))
        constraints['currentScan'] = {'status': 'confirmed' if confirmed else 'unconfirmed',
            'source': '当前 result.parameters、analysisQuality.powers_waveform_scale 与保存的逐 capture series 交叉核对；未新采集或读取原始文件'}
        if confirmed:
            base = values['points'] * len(groups)
            per_capture = base * values['shots']
            total = per_capture * values['capture_repeats'] * values['acquisitions_per_point']
            constraints['currentScan'].update(frequencyPoints=values['points'], powerPoints=len(groups),
                powersWaveformScale=sorted(recorded_powers), pointsPerCapture=base,
                captureRepeats=values['capture_repeats'], acquisitionsPerPoint=values['acquisitions_per_point'],
                shotsPerAcquisition=values['shots'], pointsPerOperation=base * values['capture_repeats'],
                shotsPerOperation=total, selectionPlusVerificationShots=2 * total)
            limit = constraints['maximumTotalShots']
            if type(limit) is int and limit > 0:
                constraints['currentScan']['maximumCaptureAcquisitionProductAtCurrentGridAndShots'] = limit // per_capture
                constraints['illustrativeCostsAtCurrentGridAndShots'] = [
                    {'capture_repeats': captures, 'acquisitions_per_point': acquisitions,
                     'shotsPerOperation': per_capture * captures * acquisitions,
                     'selectionPlusVerificationShots': 2 * per_capture * captures * acquisitions,
                     'withinPerOperationShotLimit': per_capture * captures * acquisitions <= limit}
                    for captures, acquisitions in ((4, 4), (2, 4), (6, 4))]
        return constraints

    def _prior_failure_context(self, rt, wf, node):
        """Read-only archive projection; no adapter execution or DB writes.

        Staged after deployment SHA 6ab47e7785cb68405e8b88d86373d9354818b8e72d6dd7c4e6d4f740a7766a27.
        Root owns checkpoint deployment. Frozen native source/profile is unchanged.
        """
        cases, examined, excluded = [], 0, 0
        try:
            adapter_type = type(self.adapter)
            implementation = adapter_type.__module__ + '.' + adapter_type.__qualname__
            if implementation != 'adapters.arclight.ArcLightAdapter':
                return bounded_context([], wf, status='unsupported_identity')
            root = checked_path(self.adapter.root)
            bindings = load_audited_bindings(root, implementation)
            if (wf.get('adapterId') not in bindings
                    or wf.get('adapterProfileHash') != bindings[wf['adapterId']]['fingerprint']):
                return bounded_context([], wf, status='unaudited_binding')
            rows = rt.db.execute(
                'SELECT a.payload AS attempt_payload,w.payload AS workflow_payload '
                'FROM platform_attempts a JOIN platform_workflows w ON w.id=a.workflow_id '
                'WHERE a.node_id=? ORDER BY a.rowid DESC LIMIT ?', (node['id'], MAX_CANDIDATES))
            # Bounds archive verification I/O as well as prompt size. Large or
            # unverifiable files are excluded, never counted as trusted cases.
            remaining_bytes = 2 * 1024**3
            for row in rows:
                examined += 1
                try:
                    old_wf, attempt = json.loads(row['workflow_payload']), json.loads(row['attempt_payload'])
                    if not eligible_header(old_wf, attempt, wf, node, bindings):
                        excluded += 1
                        continue
                    effects = []
                    files_by_operation = {}
                    for stored in rt.db.execute('SELECT * FROM platform_effects WHERE attempt_id=?', (attempt['id'],)):
                        effect = dict(stored)
                        if effect['state'] != 'completed' or not effect['result']:
                            raise ValueError('incomplete_effect')
                        effect['request'], effect['result'] = json.loads(effect['request']), json.loads(effect['result'])
                        if not isinstance(effect['request'], dict) or not isinstance(effect['result'], dict):
                            raise ValueError('malformed_effect')
                        effects.append(effect)
                        operation = effect['operation_id']
                        op_root = checked_path(root / 'data/runs/arclight_operations' / hashlib.sha256(operation.encode()).hexdigest(), parent=root)
                        checked_files = []
                        inventory = effect['result'].get('artifacts')
                        if not isinstance(inventory, list) or not all(isinstance(a, dict) for a in inventory):
                            raise ValueError('malformed_artifacts')
                        needed = [a for a in inventory
                                  if a.get('kind') == 'raw' or a.get('name') in CHECKED_JSON_NAMES]
                        if not 1 <= len(needed) <= 128:
                            raise ValueError('artifact_inventory_limit')
                        for artifact in needed:
                            registered = rt.db.execute('SELECT * FROM platform_artifacts WHERE id=?', (artifact['id'],)).fetchone()
                            if (not registered or registered['sha256'] != artifact['sha256']
                                    or artifact['id'] != 'real-' + artifact['sha256'][:24]):
                                raise ValueError('artifact_not_registered')
                            registered_payload = json.loads(registered['payload'])
                            if not isinstance(registered_payload, dict) or registered_payload.get('kind') != artifact['kind']:
                                raise ValueError('artifact_kind_mismatch')
                            path = evidence_path(root, artifact['sourcePath'], parent=op_root)
                            size = path.stat().st_size
                            if size > remaining_bytes or (artifact['kind'] != 'raw' and size > 2 * 1024**2):
                                raise ValueError('archive_read_budget')
                            remaining_bytes -= size
                            document_bytes = None
                            if artifact['kind'] != 'raw':
                                with path.open('rb') as stream:
                                    document_bytes = stream.read(2 * 1024**2 + 1)
                            actual_sha = file_hash(path) if document_bytes is None else hashlib.sha256(document_bytes).hexdigest()
                            if (document_bytes is not None and len(document_bytes) > 2 * 1024**2
                                    or path.name != artifact['name'] or actual_sha != registered['sha256']):
                                raise ValueError('artifact_hash_mismatch')
                            entry = {'artifactRef': artifact['id'], 'sha256': artifact['sha256'],
                                     'name': artifact['name'], 'kind': artifact['kind'],
                                     'folder': path.parent.relative_to(op_root).as_posix(), 'registryHashVerified': True}
                            if artifact['kind'] != 'raw':
                                entry['document'] = json.loads(document_bytes.decode('utf-8-sig'))
                            checked_files.append(entry)
                        files_by_operation[operation] = checked_files
                    case = project_failure_case({'workflow': old_wf, 'attempt': attempt, 'effects': effects,
                        'files': files_by_operation}, wf, node, bindings)
                    if case is None:
                        excluded += 1
                    else:
                        cases.append(case)
                    if len(cases) >= MAX_CASES:
                        break
                except (APIError, OSError, ValueError, TypeError, KeyError):
                    excluded += 1
            return bounded_context(cases, wf, examined=examined, excluded=excluded)
        except (APIError, OSError, ValueError, TypeError, KeyError):
            return bounded_context([], wf, examined=examined, excluded=excluded, status='archive_unavailable')
