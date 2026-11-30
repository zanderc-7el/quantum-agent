"""Assistant chat: bounded evidence summaries and one model round trip.

Chat never dispatches a measurement. It pins a read-only snapshot, closes
it before waiting on the model, and exposes registered metadata only.
"""
from contextlib import nullcontext
import json
import types

from .chat_acquisition_context import read_chat_snapshot, acquisition_context, bound_chat_observations
from .common import APIError, digest, dumps, ident, number
from .patch_points import now


class ChatSurface:
    @staticmethod
    def _chat_summary_value(value, depth=0):
        if depth > 7:
            return None
        if value is None or isinstance(value, bool) or number(value):
            return value
        if isinstance(value, str):
            return value[:1000]
        if isinstance(value, list):
            return [ChatSurface._chat_summary_value(v, depth + 1) for v in value[:32]]
        if isinstance(value, dict):
            denied = ('secret', 'token', 'password', 'credential', 'authorization', 'cookie', 'apikey', 'privatekey')
            return {k: ChatSurface._chat_summary_value(v, depth + 1) for k, v in list(value.items())[:64]
                    if isinstance(k, str) and len(k) <= 128 and not any(word in k.lower().replace('_', '').replace('-', '') for word in denied)
                    and k not in ('__proto__', 'prototype', 'constructor', 'fileContents', 'rawData', 'rawText')}
        return None

    def _chat_observations(self, workflow, budget, db=None, operation_facts=None):
        """Bounded registered evidence metadata; never open an acquisition file."""
        if not workflow:
            return [], 0
        provenance_keys = {'freshAcquisition', 'operationId', 'parameterVersions', 'runnerSha256',
            'sourceManifest', 'profileHash', 'nativeHalfPolicy', 'shutdownCommandsCompleted',
            'shutdownReadbackVerified', 'adapterId', 'adapterVersion', 'methodId', 'sourceRunId',
            'ruleVersion', 'codeVersion', 'recordedAt'}
        parameter_keys = set(self._bounds()) | {'frequencies_hz', 'amplitudes', 'powers', 'start_hz',
            'stop_hz', 'span_hz', 'rb_lengths', 'rb_sequences', 'rb_master_seed',
            'rb_bootstrap_replicates', 'order_seed'}

        observations, seen, omitted, used = [], set(), 0, 0
        nodes = sorted(workflow['nodes'], key=lambda n: n['id'] != workflow.get('currentNodeId'))
        with (read_chat_snapshot(self.store.path) if db is None else nullcontext(db)) as connection:
            for node in nodes:
                latest = node.get('result') or {}
                for stage, result in (('result', latest), ('selection', latest.get('selectionResult') or {})):
                    for artifact in result.get('artifacts', []):
                        artifact_id = artifact.get('id')
                        if not isinstance(artifact_id, str) or artifact_id in seen:
                            continue
                        seen.add(artifact_id)
                        registered = connection.execute('SELECT sha256,payload FROM platform_artifacts WHERE id=?', (artifact_id,)).fetchone()
                        if not registered or registered['sha256'] != artifact.get('sha256'):
                            omitted += 1
                            continue
                        metadata = json.loads(registered['payload'])
                        summary = {'id': artifact_id, 'workflowId': workflow['id'], 'workflowMode': workflow['mode'],
                            'nodeId': node['id'], 'procedureId': node['procedureId'], 'resourceId': node['resourceId'],
                            'attemptId': node.get('latestAttemptId'), 'evidenceStage': stage,
                            'artifact': {k: metadata[k] for k in ('id', 'name', 'kind', 'sha256', 'url', 'size', 'mimeType') if k in metadata},
                            'dataKind': result.get('dataKind'), 'metrics': result.get('metrics', {}),
                            'quality': {k: result.get('quality', {}).get(k) for k in ('status', 'reasons', 'ruleVersion', 'criteria')},
                            'acquiredAt': result.get('acquiredAt'),
                            'parameters': {k: v for k, v in result.get('parameters', {}).items() if k in parameter_keys},
                            'provenance': {k: v for k, v in result.get('provenance', {}).items() if k in provenance_keys},
                            'summaryOnly': True, 'rawFileRead': False}
                        facts = (operation_facts or {}).get((result.get('provenance') or {}).get('operationId'))
                        if facts:
                            summary['parameterEvidence'] = facts['parameterEvidence']
                            summary['acquiredAtBeijing'] = facts.get('acquiredAtBeijing')
                            summary['displayTimeZone'] = 'Asia/Shanghai (UTC+08:00)'
                        summary = self._chat_summary_value(summary)
                        size = len(dumps(summary))
                        if size > 12000 or used + size > budget or len(observations) >= 128:
                            omitted += 1
                            continue
                        observations.append(summary)
                        used += size
        return observations, omitted

    def chat(self, payload):
        message = payload.get('message')
        if not isinstance(message, str) or not message.strip() or len(message) > 20000:
            raise APIError('INVALID_MESSAGE', '消息不能为空且不能超过 20000 字符')
        selected_node_id = payload.get('nodeId')
        if selected_node_id is not None and (not isinstance(selected_node_id, str) or not selected_node_id or not payload.get('workflowId')):
            raise APIError('INVALID_CHAT_NODE', '所选节点必须属于指定实验任务')
        session_id = payload.get('sessionId') or ident('chat')
        if not isinstance(session_id, str) or not 1 <= len(session_id) <= 256:
            raise APIError('INVALID_SESSION', '对话编号无效')
        scope = {'kind':'workflow','id':payload['workflowId']} if payload.get('workflowId') else {'kind':'workspace'}
        # Pin workflow, operations and artifact registry to one read-only snapshot.
        # Close it before waiting on the model so acquisition writes remain free.
        with read_chat_snapshot(self.store.path) as db:
            wf = self.get(payload['workflowId'], types.SimpleNamespace(db=db)) if payload.get('workflowId') else None
            model_session_id = 'legacy_' + digest({'scope':scope,'sessionId':session_id})[:40]
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='platform_conversations'").fetchone():
                conversation = db.execute('SELECT payload FROM platform_conversations WHERE id=?',(session_id,)).fetchone()
                if conversation:
                    if json.loads(conversation[0])['scope'] != scope:
                        raise APIError('INVALID_SCOPE','该对话属于其他范围',409)
                    model_session_id = session_id
            selected_node = self._node(wf, selected_node_id) if selected_node_id is not None else None
            brief = None
            if wf:
                brief = {k: wf[k] for k in ('id', 'name', 'mode', 'status', 'engineState', 'revision', 'resourceIds', 'workflowComplete')}
                brief['currentNodeId'] = wf.get('currentNodeId')
                brief['nodes'] = [{k: n.get(k) for k in ('id', 'label', 'procedureId', 'engineState', 'attempt', 'latestAttemptId', 'parameters', 'parameterVersions', 'dependsOn')}
                                  | {'result': {k: n.get('result', {}).get(k) for k in ('dataKind', 'methodLabel', 'metrics', 'quality', 'acquiredAt', 'provenance', 'partial', 'verificationPending', 'stale')},
                                     'evidenceIds': [a['id'] for a in n.get('result', {}).get('artifacts', [])]}
                                  for n in wf['nodes']]
                brief = self._chat_summary_value(brief)
            bound = self.with_binding(wf['configurationBinding']) if wf and wf.get('configurationBinding') else self
            context = {'workflow': brief, 'catalog': bound.catalog.describe(bound.adapter.capabilities(), bound._bounds()),
                       'notice': '聊天建议不会直接下发设备；实验动作经过Python控制器校验。inspect_observation 仅核查本任务已登记的证据摘要，不读取原始文件；以 dataKind 和 acquiredAt 区分本轮采集与历史记录。采集状态截至 acquisitionState 的快照；扫描几何仅来自已登记且核对过哈希的 plan 元数据。'}
            if wf:
                context['acquisitionState'] = acquisition_context(db, wf, self.root, now())
            if selected_node is not None:
                context['selectedNode'] = self._chat_summary_value({
                    'workflowId': wf['id'], 'workflowRevision': wf['revision'], 'readOnly': True,
                    **{k: selected_node.get(k) for k in ('id', 'label', 'procedureId', 'engineState', 'attempt',
                        'latestAttemptId', 'parameters', 'parameterVersions', 'dependsOn')},
                    'result': {k: (selected_node.get('result') or {}).get(k) for k in
                        ('dataKind', 'metrics', 'quality', 'acquiredAt', 'partial', 'verificationPending', 'stale')}})
            observation_budget = max(0, min(60000, 170000 - len(dumps(context)) - len(message)))
            operation_facts = {operation['operationId']: operation
                for node in context.get('acquisitionState', {}).get('nodes', []) for operation in node['operations']}
            context['observations'], omitted = self._chat_observations(wf, observation_budget, db, operation_facts)
            context['observationSummary'] = {'provided': len(context['observations']), 'omitted': omitted,
                                             'source': 'registered_workflow_evidence_metadata', 'rawFileRead': False}
            request = bound_chat_observations({'message': message, 'sessionId': model_session_id, 'context': context})
        result = self._brain('/chat', request)
        return {'sessionId': session_id, 'message': result.get('message') or result.get('error') or '模型暂时不可用',
                'status': result.get('status', 'error'), 'model': result.get('model')}
