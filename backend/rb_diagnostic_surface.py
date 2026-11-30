"""Single-shot RB diagnostic permit: inspect, queue, dispatch guard and finish.

The permit never touches the run loop; the controller queues the workflow
and _execute_node consumes the marker through _assert_rb_diagnostic_dispatch.
"""
import json
import types

from .backtrack_admission import admit_backtrack
from .chat_acquisition_context import read_chat_snapshot
from .common import APIError, checked_path, ident
from .patch_points import now
from .rb_diagnostic import build_proof as rb_diagnostic_proof, VERSION as RB_DIAGNOSTIC_VERSION, require as rb_require
from .workspace import device_key
from copy import deepcopy


class RbDiagnosticSurface:
    def _rb_diagnostic_proof(self, rt, wf):
        self._assert_adapter_binding(wf)
        self._assert_supplemental_snapshot(wf)
        target = next((n for n in wf['nodes'] if n['procedureId'] == 'sq_rb'), None)
        rb_require(target is not None, 'RB_DIAGNOSTIC_SCOPE', '任务没有原登记RB节点')
        parameters, versions = self._parameters(rt, wf, target)
        kind = type(self.adapter)
        proof = rb_diagnostic_proof(checked_path(self.adapter.root), rt.db, wf, parameters, versions,
            implementation_id=kind.__module__ + '.' + kind.__qualname__)
        return proof, target, parameters, versions

    def _rb_diagnostic_admission(self, rt, wf):
        rb_require(wf['status'] in ('paused', 'attention') and wf.get('engineState') not in ('deciding', 'decision_queued')
                   and not wf.get('cancelRequested'), 'RB_DIAGNOSTIC_CHECKPOINT', '请在无活动采集和决策的检查点准备RB诊断')
        group = device_key(self.profile)
        rb_require(not rt.db.execute('SELECT 1 FROM platform_leases WHERE workflow_id=? OR resource=?', (wf['id'], group)).fetchone()
                   and not rt.db.execute("SELECT 1 FROM platform_effects WHERE state IN ('pending','unknown')").fetchone(),
                   'RECONCILIATION_REQUIRED', '采集占用或未知回执尚未清空')
        old = wf.get('rbDiagnostic') or {}
        rb_require(old.get('state') not in ('queued', 'running'), 'RB_DIAGNOSTIC_ACTIVE', '已有单次RB诊断许可')
        proof, target, parameters, versions = self._rb_diagnostic_proof(rt, wf)
        rb_require(target.get('engineState') != 'verified', 'RB_DIAGNOSTIC_ALREADY_VERIFIED', '当前RB已经独立验证，不重复创建诊断许可')
        admit_backtrack(wf, target)
        budget = self._validate_plan(wf, target, parameters, versions, 'rb-diagnostic-inspection', joint_budget=True, rt=rt)
        return proof, budget

    def inspect_rb_diagnostic(self, workflow_id):
        scoped = self.for_workflow(workflow_id)
        if scoped is not self:
            return scoped.inspect_rb_diagnostic(workflow_id)
        with read_chat_snapshot(self.store.path) as db:
            rt = types.SimpleNamespace(db=db, get_parameters=lambda: {
                r['name']: {'value': json.loads(r['value']), 'revision': r['revision']}
                for r in db.execute('SELECT * FROM parameters')})
            wf = self.get(workflow_id, rt)
            output = {'schema': 'qcal-rb-diagnostic-inspection/1', 'workflowId': workflow_id,
                      'revision': wf['revision'], 'policyVersion': RB_DIAGNOSTIC_VERSION,
                      'eligible': False, 'reasons': [], 'marker': deepcopy(wf.get('rbDiagnostic'))}
            try:
                proof, budget = self._rb_diagnostic_admission(rt, wf)
                output.update(eligible=True, budgetLookahead=budget, **{k: proof[k] for k in
                    ('sourceNodeId', 'sourceAttemptId', 'targetNodeId', 'sourceProofSha256', 'physicalParameterVersions')})
            except APIError as exc:
                output['reasons'] = [{'code': exc.code, 'message': exc.message}]
            return output

    def _queue_rb_diagnostic(self, rt, wf, payload):
        rb_require(set(payload) == {'action', 'operationId', 'expectedRevision', 'nodeId', 'attemptId', 'policyVersion', 'sourceProofSha256'}
                   and payload.get('policyVersion') == RB_DIAGNOSTIC_VERSION,
                   'RB_DIAGNOSTIC_CONTRACT', 'RB诊断请求须使用固定版本及完整来源字段')
        proof, budget = self._rb_diagnostic_admission(rt, wf)
        rb_require(payload.get('nodeId') == proof['sourceNodeId'] and payload.get('attemptId') == proof['sourceAttemptId']
                   and payload.get('sourceProofSha256') == proof['sourceProofSha256'],
                   'RB_DIAGNOSTIC_SOURCE_CHANGED', '来源或参数已变化，请重新检查诊断条件')
        if wf.get('rbDiagnostic'):
            wf.setdefault('rbDiagnosticHistory', []).append(deepcopy(wf['rbDiagnostic']))
        target = self._node(wf, proof['targetNodeId'])
        wf['rbDiagnostic'] = {**proof, 'id': ident('rb-diagnostic'), 'commandOperationId': payload['operationId'],
            'state': 'queued', 'attemptId': None, 'targetAttemptBefore': target['attempt'],
            'requestedAt': now(), 'budgetLookahead': budget, 'publication': 'disabled_diagnostic_only'}
        wf.update(status='queued', engineState='diagnostic_queued', currentNodeId=target['id'], workflowComplete=False)
        self._record_decision(rt, wf, proof['sourceNodeId'], {'action': 'queue_rb_diagnostic',
            'reason': '保留CPMG未通过与原图依赖，仅授权一套RB首测及独立复测；不发布完整校准',
            'evidenceIds': [], 'ruleId': RB_DIAGNOSTIC_VERSION, 'diagnosticId': wf['rbDiagnostic']['id'],
            'sourceAttemptId': proof['sourceAttemptId'], 'sourceProofSha256': proof['sourceProofSha256'],
            'budgetLookahead': budget}, 'operator')

    def _assert_rb_diagnostic_dispatch(self, rt, wf, node, branch_id, *, attempt_id=None, allow_cancel=False):
        marker = wf.get('rbDiagnostic') or {}
        rb_require(marker.get('id') == branch_id and marker.get('policyVersion') == RB_DIAGNOSTIC_VERSION
                   and marker.get('targetNodeId') == node['id'] and (allow_cancel or not wf.get('cancelRequested')),
                   'RB_DIAGNOSTIC_SCOPE', '单次诊断许可身份或状态不一致')
        if attempt_id is None:
            rb_require(marker.get('state') == 'queued' and marker.get('attemptId') is None
                       and node['attempt'] == marker.get('targetAttemptBefore'),
                       'RB_DIAGNOSTIC_CONSUMED', '本次诊断许可已消费或被改变')
            admit_backtrack(wf, node)
        else:
            rb_require(marker.get('state') == 'running' and marker.get('attemptId') == attempt_id
                       and node.get('latestAttemptId') == attempt_id,
                       'RB_DIAGNOSTIC_CONSUMED', '复测不属于本次单次诊断许可')
        proof, _, _, _ = self._rb_diagnostic_proof(rt, wf)
        rb_require(proof['sourceProofSha256'] == marker.get('sourceProofSha256'),
                   'RB_DIAGNOSTIC_SOURCE_CHANGED', '参数、图、源码或来源已改变，单次诊断许可失效')
        return marker

    def _run_rb_diagnostic(self, workflow_id, branch_id):
        try:
            wf = self.get(workflow_id)
            marker = wf['rbDiagnostic']
            self._execute_node(workflow_id, marker['targetNodeId'], diagnostic_branch_id=branch_id)
        except APIError as exc:
            with self.store.transaction() as rt:
                current = self.get(workflow_id, rt)
                marker = current.get('rbDiagnostic') or {}
                if marker.get('id') == branch_id:
                    stopping = (current['status'] in ('paused', 'aborted') or current.get('cancelRequested')
                                or current.get('engineState') == 'needs_reconciliation')
                    marker.update(state='interrupted' if stopping else 'invalidated', errorCode=exc.code)
                    if not stopping:
                        current.update(status='attention', engineState='diagnostic_invalidated')
                    self.store.save(rt, current, 'rb_diagnostic_interrupted' if stopping else 'rb_diagnostic_invalidated',
                                    {'message': exc.message, 'errorCode': exc.code})
        finally:
            with self.store.transaction() as rt:
                current = self.get(workflow_id, rt)
                marker = current.get('rbDiagnostic') or {}
                if marker.get('id') != branch_id:
                    return
                node = self._node(current, marker['targetNodeId'])
                uncertain = self._has_lease(rt, workflow_id) or rt.db.execute(
                    "SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone()
                passed = (node.get('latestAttemptId') == marker.get('attemptId') and node.get('engineState') == 'verified'
                          and node.get('result', {}).get('quality', {}).get('status') == 'passed')
                interrupted = (current['status'] in ('paused', 'aborted') or uncertain or current.get('cancelRequested')
                               or current.get('engineState') == 'needs_reconciliation')
                invalidated = marker.get('state') == 'invalidated'
                marker.update(state='interrupted' if interrupted else 'invalidated' if invalidated else 'completed' if passed else 'failed', finishedAt=now(),
                              resultStatus='passed' if passed else node.get('result', {}).get('quality', {}).get('status', 'unverified'))
                current['workflowComplete'] = False
                if not interrupted:
                    current.update(status='attention', engineState='diagnostic_invalidated' if invalidated else 'diagnostic_complete' if passed else 'diagnostic_failed')
                current['resultSummary'] = {'verifiedNodes': sum(n['engineState'] == 'verified' for n in current['nodes']),
                    'totalNodes': len(current['nodes']), 'coverage': current['coverage'], 'workflowComplete': False,
                    'meaning': 'RB诊断已结束；CPMG原结果与原流程依赖保留，原10项流程尚未全部通过'}
                self._finish_timing(current)
                self.store.save(rt, current, 'rb_diagnostic_finished', {'message': current['resultSummary']['meaning'],
                    'diagnosticId': branch_id, 'attemptId': marker.get('attemptId'), 'state': marker['state']})

    @staticmethod
    def _rb_diagnostic_candidate_contract(result, stage):
        if result.get('candidateParameters', {}) != {}:
            result['quality']['status'] = 'failed'
            result['quality']['reasons'].append('RB诊断回执必须没有待提交校准参数；已保留采集但拒绝该候选')
            result['diagnosticContract'] = {'accepted': False, 'code': 'RB_DIAGNOSTIC_CANDIDATE_NOT_EMPTY',
                'stage': stage, 'rawCandidateParameters': deepcopy(result.get('candidateParameters'))}
