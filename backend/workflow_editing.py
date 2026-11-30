"""Operator edits to one step or the task policy, at a paused checkpoint.

Both entry points re-check the checkpoint, idempotency key and version before
they touch parameter overrides or budget policy.
"""
from copy import deepcopy

from .common import APIError, digest, dumps
from .manual_steps import awaiting_acceptance, is_manual
from . import workflow_budget as task_budget


class WorkflowEditing:
    def set_parameters(self, workflow_id, node_id, payload):
        scoped = self.for_node(workflow_id, node_id)
        if scoped is not self:
            return scoped.set_parameters(workflow_id, node_id, payload)
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            existing, request_hash = self._command(rt, wf, {**payload, 'nodeId': node_id}, 'parameters')
            if existing:
                return existing
            if wf['mode'] != 'real' or wf['status'] not in ('draft', 'paused', 'attention'):
                raise APIError('INVALID_STATE', '参数只能在真机任务草稿、暂停或待处理状态修改', 409)
            if is_manual(wf) and awaiting_acceptance(wf):
                raise APIError('ACCEPTANCE_REQUIRED', '请先确认当前结果或明确回退后修改参数', 409)
            if self._has_lease(rt, workflow_id) or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone():
                raise APIError('RECONCILIATION_REQUIRED', '存在活动或未知采集，先完成回执核查', 409)
            self._assert_adapter_binding(wf)
            node = self._node(wf, node_id)
            changes = payload.get('parameters')
            clear_drive = payload.get('clearSpectrumDriveOverrides', False)
            if type(clear_drive) is not bool or not isinstance(changes, dict) or (clear_drive and changes) or (not clear_drive and not changes):
                raise APIError('BAD_PARAMETERS', '请提供需要修改的参数')
            parameters, versions = self._parameters(rt, wf, node)
            cleared = {}
            if clear_drive:
                if not self._spectrum_drive_conflicts(rt, wf, node, parameters):
                    raise APIError('NO_SPECTRUM_DRIVE_CONFLICT', '当前步骤没有需要清除的光谱驱动幅度冲突', 409)
                overrides = node.get('parameterOverrides', {})
                cleared = {k: overrides[k] for k in ('drive_amp', 'half_pi_amp') if k in overrides}
                if not cleared:
                    raise APIError('NO_SPECTRUM_DRIVE_OVERRIDE', '当前步骤没有已保存的驱动幅度覆盖', 409)
                node['parameterOverrides'] = {k:v for k,v in overrides.items() if k not in cleared}
                parameters, versions = self._parameters(rt, wf, node)
            schema = self._parameter_schema(node['procedureId'])
            for key, value in changes.items():
                self._validate_parameter(key, value, schema)
            requested_changes = deepcopy(changes)
            changes = {} if clear_drive else self._normalize_changes(node['procedureId'], changes, parameters)
            for key, value in changes.items():
                self._validate_parameter(key, value, schema)
            merged = {**parameters, **changes}
            if getattr(self, '_attempt_execution_authorization', None) and digest(merged) != self._attempt_execution_authorization['selectionParametersSha256']:
                raise APIError('EXECUTION_VERSION_PARAMETERS_CHANGED', '已冻结下一次尝试的参数；请先取消本次执行版本选择后修改', 409)
            marker = self._readout_revalidation(rt, wf, node)
            merged = self._readout_revalidation_parameters(node, merged, marker)
            self._validate_plan(wf, node, merged, versions, payload['operationId'])
            before = {key: parameters.get(key) for key in changes}
            node.setdefault('parameterOverrides', {}).update(changes)
            node['parameters'] = merged
            affected = self._invalidate(wf, node_id, include_target=True)
            if wf['status'] != 'draft':
                wf['status'], wf['engineState'] = 'paused', 'parameters_updated'
            self._record_decision(rt, wf, node_id, {'action': 'parameters_updated', 'reason': '操作员保存参数；未启动采集',
                'evidenceIds': [], 'parameterChanges': {key: {'from': before[key], 'to': value} for key, value in changes.items()},
                **({'clearedParameterOverrides': cleared, 'inheritedParameters': {k: parameters.get(k) for k in cleared}} if cleared else {}),
                **({'requestedParameterChanges': requested_changes, 'normalization': '执行器脉冲策略及采样网格规范化'} if changes != requested_changes else {}),
                'invalidatedNodes': affected}, 'operator')
            self.store.save(rt, wf, 'parameters_updated', {'nodeId': node_id, 'message': '参数已保存，相关结果已标记失效；等待明确启动或继续'})
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], request_hash, dumps(wf)))
        return wf

    def set_policy(self, workflow_id, payload):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            existing, hash_value = self._command(rt, wf, payload, 'policy')
            if existing:
                return existing
            if payload.get('policy') not in ('strict', 'threshold', 'autopilot'):
                raise APIError('INVALID_POLICY', '未知策略')
            if task_budget.only_accounting(wf) and payload['policy'] != wf['policy']:
                raise APIError('INVALID_BUDGET_SCOPE', '仅记账任务保留创建时的运行策略', 409)
            if wf['status'] not in ('draft', 'paused', 'attention'):
                raise APIError('INVALID_STATE', '请在采集检查点暂停后更改运行策略', 409)
            if self._has_lease(rt, wf['id']) or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (wf['id'],)).fetchone():
                raise APIError('RECONCILIATION_REQUIRED', '存在活动或未知采集，先核查设备回执', 409)
            if awaiting_acceptance(wf) and payload['policy'] != wf['policy']:
                raise APIError('ACCEPTANCE_REQUIRED', '当前结果仍待确认，不能通过切换策略绕过验收', 409)
            wf['policy'] = payload['policy']
            self.store.save(rt, wf, 'policy_changed', {'message': '运行策略更新为 ' + wf['policy']})
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], hash_value, dumps(wf)))
        return wf
