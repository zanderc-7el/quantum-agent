"""One bounded spectral retry inside a running stability schedule round.
"""
from copy import deepcopy
import json

from .common import APIError, digest, dumps
from .workspace import device_key
from . import workflow_budget as task_budget


class StabilityRecovery:
    def _stability_retry_frequency(self, rt, wf, node, *, operation_id, changes, reason):
        """Queue one bounded spectral retry inside the schedule transaction."""
        from .stability import RECOVERY_POLICY, _frequency_problem
        request_hash = digest({'kind': 'stability_frequency_retry', 'workflowId': wf['id'],
                               'nodeId': node['id'], 'changes': changes, 'reason': reason})
        if not isinstance(operation_id, str) or not 1 <= len(operation_id) <= 240:
            raise APIError('OPERATION_ID_REQUIRED', '频窗复核缺少有效操作编号')
        prior = rt.db.execute('SELECT request_hash,response FROM platform_commands WHERE id=?', (operation_id,)).fetchone()
        if prior:
            if prior[0] != request_hash:
                raise APIError('IDEMPOTENCY_CONFLICT', '同一频窗复核编号对应不同请求', 409)
            return json.loads(prior[1])
        current = self.get(wf['id'], rt)
        if current['revision'] != wf['revision']:
            raise APIError('STALE_REVISION', '周期子任务已更新', 409)
        wf = deepcopy(current)
        node = self._node(wf, node['id'])
        binding = wf.get('stabilityBinding') or {}
        policy = binding.get('frequencyRecovery') or {}
        schedule_row = rt.db.execute('SELECT payload FROM platform_stability WHERE id=?', (binding.get('scheduleId'),)).fetchone()
        schedule = json.loads(schedule_row[0]) if schedule_row else {}
        round_ = next((r for r in schedule.get('rounds', []) if r.get('workflowId') == wf['id'] and r.get('number') == binding.get('round')), None)
        if (policy.get('policy') != RECOVERY_POLICY or schedule.get('state') != 'running'
                or schedule.get('frequencyRecovery') != policy or round_ is None
                or binding.get('calibrationHash') != schedule.get('calibrationHash')
                or binding.get('frequencyNodeId') != node['id'] or node['procedureId'] != 'sq_spectroscopy'
                or node['resourceId'] != schedule.get('resourceId')
                or wf.get('mode') != 'real' or wf['status'] not in ('attention', 'failed')
                or wf.get('cancelRequested') or wf.get('sharedDeviceFault') or wf.get('engineState') == 'needs_reconciliation'):
            raise APIError('STABILITY_RECOVERY_BINDING', '当前任务没有有效的本轮频窗复核许可', 409)
        t1 = self._node(wf, binding.get('t1NodeId'))
        if t1['procedureId'] != 'sq_t1' or t1['resourceId'] != node['resourceId'] or t1.get('attempt', 0):
            raise APIError('STABILITY_RECOVERY_BINDING', '频窗复核须在本轮 T1 开始之前', 409)
        if (len(round_.get('recoveryEvents', [])) >= policy['maxExpansions']
                or node['attempt'] >= policy['maximumFrequencyAttempts']
                or task_budget.exhausted(wf, 'maxAttemptsPerNode', node['attempt'])):
            raise APIError('ATTEMPT_BUDGET', '本轮频窗复核已达到尝试预算', 409)
        if (rt.db.execute('SELECT 1 FROM platform_leases WHERE workflow_id=? OR resource=?', (wf['id'], device_key(self.profile))).fetchone()
                or rt.db.execute("SELECT 1 FROM platform_effects WHERE state IN ('pending','unknown')").fetchone()):
            raise APIError('RECONCILIATION_REQUIRED', '存在设备占用或未知采集，未创建频窗复核', 409)
        problem = _frequency_problem(node, binding)
        if (not problem or problem.get('code') not in ('frequency_peak_missing', 'frequency_peak_at_edge')
                or reason != problem or operation_id != f"{schedule['id']}/round/{round_['number']}/expand/{node['latestAttemptId']}"):
            raise APIError('CURRENT_EVIDENCE_REQUIRED', '频窗复核须对应本轮当前实测结果', 409)
        self._assert_adapter_binding(wf)
        schema = self._parameter_schema(node['procedureId'])
        if not isinstance(changes, dict) or set(changes) != {'span_hz', 'start_hz', 'stop_hz'}:
            raise APIError('BAD_PARAMETERS', '频窗复核只允许修改频率窗口')
        for key, value in changes.items():
            self._validate_parameter(key, value, schema)
        window = problem['window']
        expected_span = min(window['spanHz'] * policy['factor'], policy['maxSpanHz'], schema['span_hz']['max'])
        center = (window['startHz'] + window['stopHz']) / 2
        if (expected_span <= window['spanHz'] or changes != {'span_hz': expected_span,
                'start_hz': center - expected_span / 2, 'stop_hz': center + expected_span / 2}):
            raise APIError('FREQUENCY_WINDOW_LIMIT', '频窗复核必须保持中心并遵守冻结扩窗上限', 409)
        parameters, versions = self._parameters(rt, wf, node)
        if parameters.get('frequencies_hz'):
            raise APIError('FREQUENCY_WINDOW_FIXED_AXIS', '存在显式频率数组，不能自动替换扫描轴', 409)
        normalized = self._normalize_changes(node['procedureId'], changes, parameters)
        if normalized != changes:
            raise APIError('FREQUENCY_WINDOW_LIMIT', '执行器不能保持冻结频窗')
        merged = {**parameters, **changes}
        budget = self._validate_plan(wf, node, merged, versions, operation_id, joint_budget=True, rt=rt)
        rt.db.execute('SAVEPOINT stability_frequency_retry')
        try:
            node.setdefault('parameterOverrides', {}).update(changes)
            node['parameters'] = merged
            affected = self._invalidate(wf, node['id'], include_target=True)
            wf.update(currentNodeId=node['id'], status='attention', engineState='stability_frequency_retry')
            self._record_decision(rt, wf, node['id'], {'action': 'stability_frequency_retry', 'reason': deepcopy(reason),
                'evidenceIds': [], 'parameterChanges': {k: {'from': parameters.get(k), 'to': v} for k, v in changes.items()},
                'invalidatedNodes': affected, 'budgetLookahead': budget}, 'stability_policy')
            self.store.save(rt, wf, 'stability_frequency_retry', {'nodeId': node['id'], 'message': reason['message']})
            updated = self.action(wf['id'], {'action': 'retry', 'operationId': operation_id + '/queue',
                'expectedRevision': wf['revision'], 'nodeId': node['id'], 'attemptId': node['latestAttemptId']}, _rt=rt)
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (operation_id, request_hash, dumps(updated)))
            rt.db.execute('RELEASE SAVEPOINT stability_frequency_retry')
            return updated
        except Exception:
            rt.db.execute('ROLLBACK TO SAVEPOINT stability_frequency_retry')
            rt.db.execute('RELEASE SAVEPOINT stability_frequency_retry')
            raise
