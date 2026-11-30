"""Read-only platform surface: health, ownership, report, archive, knowledge.

Every method here answers a question about persisted state or the model
service. None of them starts, pauses or mutates a measurement, so they sit
outside the controller run loop.
"""
import json
import time
import types
import urllib.parse

from .chat_acquisition_context import read_chat_snapshot
from .common import now


class PlatformSurface:
    def health(self):
        brain_address = urllib.parse.urlsplit(self.brain_url)
        agent_port = brain_address.port or (443 if brain_address.scheme == 'https' else 80)
        return {'status': 'ok', 'version': '0.2.0', 'projectId': 'qcal-local-f8-platform', 'projectRoot': str(self.root.resolve()), 'agentPort': agent_port, 'agent': self._brain('/health', timeout=3),
                'stabilityError': self._stability_error,
                'hardware': {**self.adapter.preflight(), 'ownership': self.hardware_ownership()}, 'capabilities': self.adapter.capabilities()}

    def hardware_ownership(self, refresh=False):
        if not self._physical_adapter:
            return {'verified': True, 'owners': [], 'reason': 'Explicit test adapter; no physical endpoint'}
        if refresh or self._ownership_cache is None or time.time() - self._ownership_cache.get('checkedAt', 0) > 15:
            try:
                value = self.adapter.hardware_ownership(refresh=refresh)
            except Exception:
                value = {'verified': False, 'owners': [], 'check':{'schema':'qcal-socket-check/1','status':'adapter_error'}}
            if not isinstance(value, dict):value={}
            if value.get('verified') is not True or not isinstance(value.get('owners'), list):
                value = {**value, 'verified': False, 'owners':value.get('owners') if isinstance(value.get('owners'),list) else []}
            value.setdefault('checkedAt',time.time())
            self._ownership_cache = value
        return self._ownership_cache

    def account(self, action, payload=None):
        from .account import account_request
        # Account mutations and model tests are only exposed by explicit UI
        # actions. Model conversations cannot send SMS or log accounts in/out.
        # Includes official login/profile/catalog calls and encrypted receipt writes.
        timeout = 125 if action == 'test' else 90 if payload is not None else 25
        return account_request(self.brain_url, action, payload, timeout=timeout)

    def report(self, workflow_id):
        # One read-only WAL snapshot: a concurrent measurement cannot mix old
        # workflow quality with new attempts or events in the same report.
        with read_chat_snapshot(self.store.path) as db:
            wf = self.get(workflow_id, types.SimpleNamespace(db=db))
            if (wf.get('smartRun') or {}).get('schema') == 'q11-full-same-gate/1':
                from scripts.export_report_snapshot import _read_report, attach_smart_children
                stamp, root = now(), self.root / 'data'
                report = _read_report(db, workflow_id, root, stamp)
                attach_smart_children(db, report, root, stamp)
                report['events'] = [{**dict(row), 'payload': json.loads(row['payload'])} for row in db.execute(
                    'SELECT * FROM events WHERE run_id=? ORDER BY seq', (workflow_id,))]
                return report
            nodes = []
            for node in wf['nodes']:
                attempts = [json.loads(row[0]) for row in db.execute(
                    'SELECT payload FROM platform_attempts WHERE workflow_id=? AND node_id=? ORDER BY number', (workflow_id, node['id']))]
                decisions = [json.loads(row[0]) for row in db.execute(
                    'SELECT payload FROM platform_decisions WHERE workflow_id=? AND node_id=? ORDER BY rowid', (workflow_id, node['id']))]
                nodes.append({'node': node, 'attempts': attempts, 'decisions': decisions})
            events = [{**dict(row), 'payload': json.loads(row['payload'])} for row in db.execute(
                'SELECT * FROM events WHERE run_id=? ORDER BY seq', (workflow_id,))]
            from .receipt_presentation import read_receipts, report_view
            return report_view({'schema': 'qcal-report/1', 'generatedAt': now(), 'workflow': wf, 'nodes': nodes,
                    'events': events, 'source': 'recorded_data_only', 'workflowComplete': wf['workflowComplete'],
                    'stoppedReceipts': read_receipts(db, workflow_id)})

    def archive_status(self):
        return self.archive.status()

    def archive_list(self, workflow_id=None, limit=30, cursor=None):
        if workflow_id:
            self.get(workflow_id)
        return self.archive.list(workflow_id, limit, cursor)

    def archive_item(self, archive_id):
        return self.archive.item(archive_id)

    def knowledge(self):
        with self.store.connect() as rt:
            return {'rules': self.catalog.rules(), 'candidates': self.experience.list(rt),
                    'published': self.experience.published_rules(rt),
                    'semantics': '已发布经验仅供新任务引用；当前任务的门槛和规则快照保持冻结'}

    def publish_experience(self, candidate_id, operation_id):
        with self.store.transaction() as rt:
            rule = self.experience.publish(rt, candidate_id, operation_id)
            rt._event(None, 'experience_published', {'ruleId': rule['id'], 'candidateId': candidate_id})
            return rule
