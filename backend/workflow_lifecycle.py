"""Start, finish, cancel and re-issue one workflow run.

Completion and cancellation both write timing through the controller;
this module owns the transitions, not the per-step execution loop.
"""
import json

from .common import APIError, digest, dumps, file_hash
from .evidence_paths import evidence_path
from .manual_steps import is_manual
from .ownership_diagnostics import OwnershipRefusal
from . import workflow_budget as task_budget


class WorkflowLifecycle:
    def run_workflow(self, workflow_id):
        scoped = self.for_workflow(workflow_id)
        if scoped is not self:
            return scoped.run_workflow(workflow_id)
        wf = self.get(workflow_id)
        if wf['status'] != 'queued':
            return
        if wf.get('configurationIssue'):
            return self._attention(workflow_id, 'configuration_required', wf['configurationIssue']['message'])
        if self._shared_blocker(wf, self.list()):
            self._pause_shared_queue()
            return
        if self._workspace_service is not None and self.workspace.queue_blocker(wf):
            return
        if wf['mode'] == 'replay':
            return self._replay(workflow_id)
        if is_manual(wf) and wf.get('manualStep', {}).get('state') != 'queued':
            return self._attention(workflow_id, 'manual_ready', '请选择步骤、核对参数并明确运行本步')
        try:
            self._assert_adapter_binding(wf)
        except APIError as exc:
            return self._attention(workflow_id, 'adapter_changed', exc.message, preserve_diagnostic_stop=True)
        if wf['engineState'] == 'decision_queued':
            if not self._decide(workflow_id, wf['currentNodeId']):
                return
            wf = self.get(workflow_id)
        preflight = self.adapter.preflight()
        if not preflight.get('ready'):
            return self._attention(workflow_id, 'preflight_failed', '当前执行器静态预检未通过，未连接设备', preserve_diagnostic_stop=True)
        if not preflight.get('enabled', self.profile.get('enabled', False)) and not wf['hardwareConfirmed']:
            return self._attention(workflow_id, 'waiting_hardware', '当前执行器尚未启用；等待现场接线和设备独占交接', preserve_diagnostic_stop=True)
        if not (wf['hardwareConfirmed'] or self.profile.get('connectionConfirmedAt')):
            return self._attention(workflow_id, 'waiting_hardware', '请确认当前是主机读出/XY/采集卡接线', preserve_diagnostic_stop=True)
        ownership = self.hardware_ownership(refresh=True)
        if not ownership['verified'] or ownership['owners']:
            refusal=OwnershipRefusal(wf, next((n for n in wf['nodes'] if n['id']==wf.get('currentNodeId')), {}), ownership, 'schedule')
            return self._attention(workflow_id, 'waiting_hardware', refusal.message, preserve_diagnostic_stop=True, shared_device_fault=True, ownership_check=refusal.ownershipCheck)
        diagnostic = wf.get('rbDiagnostic') or {}
        if diagnostic.get('state') == 'queued':
            return self._run_rb_diagnostic(workflow_id, diagnostic['id'])
        if diagnostic and wf.get('currentNodeId') == diagnostic.get('targetNodeId'):
            return self._attention(workflow_id, 'diagnostic_closed', '单次RB诊断许可已关闭，未自动重发或推进原流程', preserve_diagnostic_stop=True)
        if is_manual(wf):
            return self._run_manual_step(workflow_id)
        while not self.stop_event.is_set():
            wf = self.get(workflow_id)
            if wf['status'] not in ('queued', 'running'):
                return
            if wf.get('cancelRequested'):
                return self._finish_cancel(workflow_id)
            pending = [n for n in wf['nodes'] if n['engineState'] not in ('verified', 'acknowledged', 'unsupported')]
            ready = [n for n in pending if all(self._node(wf, d)['engineState'] == 'verified' for d in n['dependsOn'])]
            if not pending:
                return self._complete(workflow_id)
            if not ready:
                return self._attention(workflow_id, 'prerequisites_missing', '前置校准未验证或已失效，等待复测')
            node = ready[0]
            if node['capability'] != 'available':
                return self._attention(workflow_id, 'unsupported_method', '当前方法尚未接入：' + node['label'], node_id=node['id'])
            if task_budget.exhausted(wf, 'maxWorkflowAttempts', wf['iterations']) or task_budget.exhausted(wf, 'maxAttemptsPerNode', node['attempt']):
                return self._attention(workflow_id, 'budget_exhausted', '达到本轮测量预算，保留全部候选与结果', node_id=node['id'])
            if not self._execute_node(workflow_id, node['id']):
                return
            if self._yield_to_waiter(workflow_id):
                return

    def _complete(self, workflow_id):
        if self.get(workflow_id).get('smartRun', {}).get('schema') == 'q11-full-same-gate/1':
            from .smart_science import begin
            if begin(self, workflow_id):
                return
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            passed = [n for n in wf['nodes'] if n['engineState'] == 'verified']
            wf['workflowComplete'] = wf['mode'] == 'real' and len(passed) == len(wf['nodes'])
            if wf['mode'] == 'real' and not wf['workflowComplete']:
                wf['status'], wf['engineState'] = 'attention', 'coverage_incomplete'
                wf['progress'] = round(100 * len(passed) / max(1, len(wf['nodes'])))
            else:
                wf['status'], wf['engineState'], wf['progress'] = 'completed', ('verified' if wf['workflowComplete'] else 'replay_completed'), 100
            self._finish_timing(wf)
            wf['resultSummary'] = {'verifiedNodes': len(passed), 'totalNodes': len(wf['nodes']),
                                   'coverage': wf.get('coverage', 'main'),
                                   'recordCount': len(wf['processedRecordIds']), 'workflowComplete': wf['workflowComplete'],
                                   'meaning': '历史记录读取完成，不等同于本轮全部实验通过' if wf['mode'] == 'replay' else ('本轮所选测项全部独立验证完成' if wf['workflowComplete'] else '本轮测项尚未全部完成，详见能力和质量状态')}
            self.store.save(rt, wf, 'completed' if wf['status'] == 'completed' else 'coverage_incomplete', {'message': wf['resultSummary']['meaning']})

    def _finish_cancel(self, workflow_id):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            if self._has_lease(rt, workflow_id):
                wf['status'], wf['engineState'] = 'attention', 'needs_reconciliation'
                self.store.save(rt, wf, 'reconciliation_required', {'message': '停止状态尚未确认，保持设备隔离'})
            else:
                self._finish_cancel_locked(rt, wf)

    @staticmethod
    def _clear_confirmed_hardware_wait(wf):
        node=next((n for n in wf['nodes'] if n['id']==wf.get('currentNodeId')),None)
        if node and node['engineState']=='waiting_hardware':
            node.update(status='pending',engineState='pending',detail='接线已确认，等待明确提交本步测量')
            return True
        return False

    def _command(self, rt, wf, payload, kind, *, stop_intent=False):
        op = payload.get('operationId')
        if not isinstance(op, str) or not 1 <= len(op) <= 256:
            raise APIError('OPERATION_ID_REQUIRED', '写操作必须包含唯一 operationId')
        request_hash = digest({'workflowId': wf['id'], 'kind': kind, 'body': payload})
        previous = rt.db.execute('SELECT * FROM platform_commands WHERE id=?', (op,)).fetchone()
        if previous:
            if previous['request_hash'] != request_hash:
                raise APIError('IDEMPOTENCY_CONFLICT', '同一操作编号不能提交不同请求', 409)
            return json.loads(previous['response']), request_hash
        expected = payload.get('expectedRevision')
        # Progress and a stop click can cross in flight. A workflow-scoped stop
        # still applies to that workflow; parameter edits and execution remain CAS.
        older_stop = (stop_intent and isinstance(expected, int) and not isinstance(expected, bool)
                      and 1 <= expected < wf['revision'])
        invalid_stop = stop_intent and (not isinstance(expected, int) or isinstance(expected, bool) or expected < 1)
        if invalid_stop or (expected != wf['revision'] and not older_stop):
            raise APIError('STALE_REVISION', '任务已更新，请刷新后按当前状态操作', 409)
        # Stops apply to this workflow, even if the displayed attempt or current
        # node has advanced since the click. All other actions retain that CAS.
        if payload.get('nodeId') and not stop_intent:
            node = self._node(wf, payload['nodeId'])
            if payload.get('attemptId') and payload['attemptId'] != node.get('latestAttemptId'):
                raise APIError('STALE_ATTEMPT', '该操作对应的尝试已不是当前尝试', 409)
        return None, request_hash

    def _legacy_decision_error(self, rt, workflow, node_id):
        """Recognize only the old post-acquisition BAD_EVIDENCE classification.

        No instrument/transport failure or partially acquired result is eligible.
        This does not rewrite the historical attempt; the operator may only ask
        the model for a new decision based on the retained completed evidence.
        """
        if (workflow.get('status') != 'attention' or workflow.get('engineState') != 'execution_failed'
                or not node_id or node_id != workflow.get('currentNodeId')):
            return False
        node = self._node(workflow, node_id)
        result = node.get('result') or {}
        messages = {'证据引用必须为编号列表', '决策引用了当前节点之外的证据'}
        if (node.get('detail') not in messages or result.get('dataKind') != 'real'
                or result.get('partial') or result.get('stale')
                or result.get('quality', {}).get('status') not in ('failed', 'unverified')):
            return False
        row = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=? AND workflow_id=? AND node_id=?',
                            (node.get('latestAttemptId'), workflow['id'], node_id)).fetchone()
        if not row:
            return False
        attempt = json.loads(row['payload'])
        if attempt.get('state') != 'execution_failed' or attempt.get('error') != node['detail'] or attempt.get('result') != result:
            return False
        effects = list(rt.db.execute('SELECT state FROM platform_effects WHERE workflow_id=? AND attempt_id=?',
                                    (workflow['id'], attempt['id'])))
        return bool(effects) and all(row['state'] == 'completed' for row in effects)

    def _artifact(self, rt, artifact, verify=True):
        path_value = artifact.get('localPath') or artifact.get('sourcePath')
        # An imported replay result may still carry its original laboratory filename.
        # Reuse its registered content-addressed copy when only provenance was serialized.
        if not artifact.get('localPath') and str(artifact.get('id', '')).startswith('history-'):
            saved = rt.db.execute('SELECT path,sha256 FROM platform_artifacts WHERE id=?', (artifact['id'],)).fetchone()
            if saved and saved['sha256'] == artifact.get('sha256'):
                path_value = saved['path']
        if not path_value:
            registered = rt.db.execute('SELECT path,sha256 FROM platform_artifacts WHERE id=?', (artifact.get('id'),)).fetchone()
            if not registered or registered['sha256'] != artifact.get('sha256'):
                raise APIError('MISSING_ARTIFACT', '产物未提供实际文件路径且尚未登记')
            path_value = registered['path']
        path = evidence_path(self.root, path_value)
        if not path.is_file():
            raise APIError('MISSING_ARTIFACT', f'产物不存在：{path.name}')
        expected = artifact.get('sha256')
        if not expected or (verify and file_hash(path) != expected):
            raise APIError('ARTIFACT_HASH_MISMATCH', '产物哈希不一致')
        old = rt.db.execute('SELECT sha256 FROM platform_artifacts WHERE id=?', (artifact['id'],)).fetchone()
        if old and old[0] != expected:
            raise APIError('ARTIFACT_ID_CONFLICT', '产物编号对应不同内容')
        clean = {k: v for k, v in artifact.items() if k != 'localPath'}
        clean['url'] = '/api/artifacts/' + artifact['id']
        rt.db.execute('INSERT OR REPLACE INTO platform_artifacts VALUES(?,?,?,?)',
                      (artifact['id'], str(path), expected, dumps(clean)))
        return clean
