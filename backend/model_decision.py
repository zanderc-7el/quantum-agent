"""Ask the local model service for the next decision and validate it.

The reply is treated as a proposal: _decide re-checks evidence ids,
budget and plan before anything is queued.
"""
from copy import deepcopy
import json
import urllib.error
import urllib.parse
import urllib.request

from .accepted_upstream_context import attach_accepted_upstream, resolve_accepted_upstream
from .backtrack_admission import admit_backtrack, eligible_backtracks
from .capture_diagnostics import (PROCEDURES as CAPTURE_DIAGNOSTIC_PROCEDURES,
                                  attach_diagnostics, calculate_diagnostics, resolve_sources)
from .common import APIError, dumps, ident
from .curve_context import attach_curve_summary
from .decision_context import build_decision_context
from .model_input_projection import MAX_INPUT_UNITS as MODEL_INPUT_MAX_UNITS, project_model_input
from .model_parameter_semantics import build_model_parameter_contract
from .patch_points import calculate_diagnostics, now, resolve_sources
from .prior_failure_context import attach_prior_context, javascript_json_units_upper_bound
from .quality import validate_proposal
from . import model_recovery, workflow_budget as task_budget


class ModelDecision:
    def _brain(self, path, body=None, timeout=180):
        if path == '/decide' and javascript_json_units_upper_bound(body) > MODEL_INPUT_MAX_UNITS:
            return {'status': 'waiting_model', 'error': {'code': 'context_budget_exceeded', 'source': 'controller_preflight'},
                    'message': '模型上下文仍超出输入预算；已保留完整采集记录，未发送模型请求。'}
        data = None if body is None else dumps(body).encode()
        request = urllib.request.Request(self.brain_url + path, data=data, headers={'Content-Type': 'application/json'})
        # Local services bypass ambient HTTP proxies.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            # Only recognize this local service's bounded, known validation
            # codes. Never echo arbitrary upstream bodies or account details.
            if path == '/decide' and exc.code == 400:
                try:
                    error = json.loads(exc.read(4097)).get('error', {})
                    reason = error.get('message')
                    if error.get('code') == 'invalid_request' and reason in ('input_too_large', 'input_too_deep'):
                        return {'status': 'waiting_model', 'error': {'code': reason, 'source': 'agent_input_validation'},
                            'message': '模型请求未通过本地输入校验：' + reason + '；尚未调用会员模型。'}
                except (ValueError, TypeError, AttributeError):
                    pass
            return {'status': 'waiting_model', 'message': '模型服务当前不可用：' + str(exc), 'configured': False}
        except (OSError, ValueError) as exc:
            return {'status': 'waiting_model', 'message': '模型服务当前不可用：' + str(exc), 'configured': False}

    def _decide(self, workflow_id, node_id, *, _smart_parent=None):
        if getattr(self, '_attempt_execution_authorization', {}).get('executionVersion') == 'smart-rabi16-v1':
            # Replanning belongs to the unchanged parent controller; the
            # completed attempt's adapter is only its immutable evidence reader.
            return self._execution_base._decide(workflow_id, node_id, _smart_parent=_smart_parent)
        wf = self.get(workflow_id)
        node = self._node(wf, node_id)
        if _smart_parent is not None:
            from .smart_science import assert_authorized
            assert_authorized(self, wf, _smart_parent)
        if wf['policy'] != 'autopilot' and _smart_parent is None:
            self._attention(workflow_id, 'quality_attention', '本轮结果待处理；可查看质量依据后复测或选择自主策略')
            return False
        try:
            self._assert_adapter_binding(wf)
        except APIError as exc:
            self._attention(workflow_id, 'adapter_changed', exc.message, node_id=node_id)
            return False
        from .smart_main_checkpoint import is_smart_main
        decision_revision = wf['revision'] if is_smart_main(wf) else None
        if self._attention(workflow_id, 'deciding', '智能体正在根据实测证据选择下一步',
                           decision_revision=decision_revision) is False:
            return False
        wf = self.get(workflow_id)
        node = self._node(wf, node_id)
        with self.store.connect() as rt:
            effective_parameters, _ = self._parameters(rt, wf, node)
            rescan_context = self._model_readout_rescan_context(rt, wf, node, effective_parameters)
            prior_failure_context = self._prior_failure_context(rt, wf, node)
        attempts, history = self.store.detail(workflow_id, node_id)
        backtrack_admission = eligible_backtracks(wf, self._ancestors(wf, node))
        payload = {'runId': workflow_id, 'nodeId': node_id, 'revision': wf['revision'], 'mode': 'real',
                   'goal': wf['name'], 'observations': {'result': node.get('result'), 'parameters': effective_parameters,
                   'attempt': node['attempt'], 'remainingAttempts': task_budget.remaining(wf, 'maxAttemptsPerNode', node['attempt'])},
                   'allowedActions': ['retry', 'backtrack', 'wait', 'stop'], 'allowedBacktrackTargets': backtrack_admission['allowed'],
                   'backtrackAdmission': backtrack_admission,
                   'parameterBounds': self._parameter_schema(node['procedureId']), 'rules': node['rules'], 'history': history[-8:]}
        physical_parameter_bounds = deepcopy(payload['parameterBounds'])
        marker = wf.get('readoutRevalidations', {}).get(node['resourceId'])
        if marker:
            payload['observations']['readoutRevalidation'] = {**deepcopy(marker),
                'retrySemantics': '仅改 shots 等采集参数保持固定读出候选。当前优化节点固定点验证失败后，retry 同时指定 amp_start/amp_stop 才申请重新全扫；预算不增加。'}
            if marker['state'] in ('active', 'fixed_failed') and node_id in marker.get('lockedNodeIds', [marker['optimizerNodeId']]):
                for key, value in marker['values'].items():
                    payload['parameterBounds'][key] = {'min': value, 'max': value}
        payload = build_decision_context(payload, procedure_id=node['procedureId'])
        if model_recovery.enabled(wf):
            from .smart_evidence_projection import compact_block_evidence
            payload = compact_block_evidence(payload)
        # Separate from observations/history: historical IDs can never become
        # the current attempt's evidence allowlist, including in legacy agents.
        if node['procedureId'] == 'ro_power_shift':
            allowed = {'shots', 'capture_repeats', 'acquisitions_per_point', 'points', 'span_hz'}
            payload['parameterBounds'] = {k: v for k, v in payload['parameterBounds'].items() if k in allowed}
        adapter_type = type(self.adapter)
        semantics = build_model_parameter_contract(
            implementation_id=adapter_type.__module__ + '.' + adapter_type.__qualname__,
            profile_id=self.profile.get('id'), procedure_id=node['procedureId'],
            parameter_bounds=physical_parameter_bounds, effective_parameters=effective_parameters,
            fixed_readout_state=rescan_context['state'], fixed_rescan_eligible=rescan_context['eligible'])
        if semantics['applied']:
            payload['parameterBounds'] = deepcopy(semantics['parameterBounds'])
            payload['modelParameterSemantics'] = semantics
            if rescan_context['state'] is not None:
                payload['modelParameterSemantics']['fixedReadoutContext'] = rescan_context
        if _smart_parent is not None:
            from .smart_science import decision_bounds as science_decision_bounds
            payload['parameterBounds'] = science_decision_bounds(wf, payload['parameterBounds'])
            payload['allowedActions'] = ['retry', 'wait', 'stop']
            payload['allowedBacktrackTargets'] = []
            payload['smartScienceScope'] = {'parentWorkflowId': _smart_parent,
                'meaning': '仅可调整给出的扫描和采集参数；门与读出来源保持冻结，失败结果不能批准'}
        from . import smart_sampling
        payload['parameterBounds'] = smart_sampling.model_bounds(self, wf, node, payload['parameterBounds'])
        from . import smart_rabi_window
        payload['parameterBounds'], window_scope = smart_rabi_window.model_scope(self, wf, node, payload['parameterBounds'])
        if window_scope is not None:
            payload['smartRabiWindowScope'] = window_scope
            # This is an evidence-bound addition to the ordinary method
            # semantics, not a change to the general method allowlist.
            scoped_semantics = payload.get('modelParameterSemantics')
            if scoped_semantics is not None:
                scoped_semantics['parameterBounds'] = deepcopy(payload['parameterBounds'])
                scoped_semantics['excludedParameters'] = [key for key in scoped_semantics['excludedParameters'] if key != 'drive_length_s']
                scoped_semantics['notes'].append(window_scope['meaning'])
        if (payload['parameterBounds'].get('acquisitions_per_point', {}).get('max') == 16
                and smart_sampling.eligible(wf, node)):
            payload['smartSamplingScope'] = {'policy': 'q11-smart-rabi-independent-blocks16/1',
                'meaning': '已核对当前完整弱响应；可申请16个独立2000-shot块，保持驱动/门长/读出工作点。9至15块不属于此版本。首复测独立且正常计量。'}
        decision_bounds = deepcopy(payload['parameterBounds'])
        semantic_conditions = deepcopy(semantics['conditions']) if semantics['applied'] else []
        payload['executionConstraints'] = self._decision_execution_constraints(wf, node, payload)
        payload = attach_prior_context(payload, prior_failure_context)
        payload = attach_curve_summary(payload, procedure_id=node['procedureId'])
        payload = project_model_input(payload)
        if node['procedureId'] in CAPTURE_DIAGNOSTIC_PROCEDURES:
            sources = resolve_sources(self.root, self.store.path, wf, node,
                implementation_id=adapter_type.__module__ + '.' + adapter_type.__qualname__)
            payload = attach_diagnostics(payload, calculate_diagnostics(sources))
        upstream_context = resolve_accepted_upstream(self.root, self.store.path, wf, node,
            implementation_id=adapter_type.__module__ + '.' + adapter_type.__qualname__)
        payload = attach_accepted_upstream(payload, upstream_context)
        from .smart_q11_launch import attach_rabi_history
        payload = attach_rabi_history(payload, wf, node['procedureId'])
        payload = model_recovery.attach_feedback(payload, wf)
        payload = model_recovery.prepare_call(self, payload)
        if payload is None:
            return False
        from .historical_measurements import capability as historical_search_capability
        history_capability = historical_search_capability({**wf, 'revision': payload['revision']}, node)
        if history_capability:
            payload['historicalEvidenceSearch'] = history_capability
        if model_recovery.enabled(wf):
            from .smart_evidence_projection import fit_final_input
            payload = fit_final_input(payload)
        if javascript_json_units_upper_bound(payload) > MODEL_INPUT_MAX_UNITS:
            payload.pop('historicalEvidenceSearch', None)  # Optional reference tool cannot crowd out current evidence.
        response = model_recovery.call_model(self, payload)
        with self.store.transaction() as rt:
            current = self.get(workflow_id, rt)
            if current['revision'] != payload['revision']:
                return False  # A user action superseded this model call.
            if _smart_parent is not None:
                try:
                    assert_authorized(self, current, _smart_parent, rt)
                except APIError:
                    return False
            current_node = self._node(current, node_id)
            if not isinstance(response, dict) or response.get('status') != 'ok':
                message = str(response.get('message') or response.get('error') or '模型尚未返回有效决策') if isinstance(response, dict) else '模型尚未返回有效决策'
                current['status'], current['engineState'] = 'attention', 'waiting_model'
                current_node.update(status='attention', engineState='waiting_model', detail=message)
                error = response.get('error', {}) if isinstance(response, dict) else {}
                code = error.get('code', 'MODEL_UNAVAILABLE') if isinstance(error, dict) else 'MODEL_UNAVAILABLE'
                model_recovery.record_failure(self, rt, current, current_node, payload,
                    code=code, message=message, transient=True)
                self.store.save(rt, current, 'attention', {'message': message})
                return False
            try:
                binding = response.get('binding')
                if binding and binding != {k: payload[k] for k in ('runId', 'nodeId', 'revision')}:
                    raise APIError('STALE_MODEL_DECISION', '模型响应绑定了不同运行版本')
                if _smart_parent is not None:
                    from .smart_science import validate_decision
                    decision = validate_decision(self, current, current_node, response.get('decision'), decision_bounds)
                else:
                    decision = validate_proposal(response.get('decision'), current, current_node, decision_bounds)
                if payload.get('modelEvidenceCatalog'):
                    from .smart_evidence_projection import check_shown_evidence
                    check_shown_evidence(payload, decision)
                if _smart_parent is not None and decision['action'] not in ('retry','wait','stop'):
                    raise APIError('SMART_SCIENCE_DECISION', '科学子项仅能调整当前扫描，不能跳过或更换门来源', 409)
                model_recovery.guard_proposal(current, decision, controller=self, rt=rt, node=current_node,
                                              bounds=decision_bounds, targets=payload['allowedBacktrackTargets'])
                release_readout = None
                window_authorization = None
                sampling_plan_controller = self
                if decision['action'] == 'retry':
                    requested_changes = {k: v.get('to') if isinstance(v, dict) else v for k, v in decision.get('parameterChanges', {}).items()}
                    parameters, versions = self._parameters(rt, current, current_node)
                    changes = self._normalize_changes(current_node['procedureId'], requested_changes, parameters)
                    for condition in semantic_conditions:
                        if (condition.get('requiresCallerSemanticCheck') and set(condition['parameters']).intersection(changes)
                                and not set(condition.get('requires', [])).issubset(changes)):
                            raise APIError('INEFFECTIVE_PARAMETER_CHANGE', '固定读出点的 points 只有与 amp_start、amp_stop 成对重扫请求同时提供才生效')
                    trial, release_readout = self._readout_retry_parameters(rt, current, current_node, parameters, versions, changes)
                    model_recovery.guard_retry(self, rt, current, current_node, trial)
                    if smart_sampling.eligible(current, current_node):
                        window_authorization = smart_rabi_window.prepare_retry(self, rt, current, current_node, trial, versions, decision)
                    sampling_plan_controller = smart_sampling.authorize_retry(self, rt, current, current_node, trial, versions, decision)
                    for key, value in changes.items():
                        sampling_plan_controller._validate_parameter(key, value, sampling_plan_controller._parameter_schema(current_node['procedureId']))
                    lookahead = sampling_plan_controller._validate_plan(current, current_node, trial, versions, ident('model-plan'),
                                                                        joint_budget=True, rt=rt)
                    if lookahead is not None:
                        decision['budgetLookahead'] = lookahead
                    decision['parameterChanges'] = changes
                    if release_readout:
                        decision['readoutRevalidation'] = {'id': release_readout['id'], 'mode': 'full_scan',
                            'failedFixedAttemptId': release_readout['lastFixedAttemptId'],
                            'validatedRange': {k: changes[k] for k in ('amp_start', 'amp_stop')}}
                    if changes != requested_changes:
                        decision['requestedParameterChanges'] = requested_changes
                        decision['normalization'] = '执行器脉冲策略及采样网格规范化'
                elif decision['action'] == 'backtrack':
                    target = self._node(current, decision['targetNodeId'])
                    decision['attemptAdmission'] = admit_backtrack(current, target)
                    if self._physical_adapter:
                        parameters, versions = self._parameters(rt, current, target)
                        trial, _ = self._readout_retry_parameters(rt, current, target, parameters, versions, {})
                        decision['budgetLookahead'] = self._validate_plan(current, target, trial, versions,
                            ident('model-backtrack-plan'), joint_budget=True, rt=rt)
            except APIError as exc:
                # Proposal validation happens after the acquisition has already
                # been recorded. It must never relabel that acquisition as an
                # execution failure or replace its quality/evidence.
                rejection = {'action': 'reject', 'reason': exc.message, 'errorCode': exc.code,
                             'evidenceIds': [], 'rejectedProposal': self._chat_summary_value(response.get('decision'))}
                self._record_decision(rt, current, node_id, rejection, 'controller')
                current['status'], current['engineState'] = 'attention', 'waiting_model'
                current_node.update(status='attention', engineState='waiting_model',
                                    detail='模型决策未执行：' + exc.message,
                                    lastDecisionError={'code': exc.code, 'message': exc.message, 'at': now()})
                model_recovery.record_failure(self, rt, current, current_node, payload,
                    code=exc.code, message=current_node['detail'], proposal=response.get('decision'))
                self.store.save(rt, current, 'model_decision_rejected', {
                    'nodeId': node_id, 'attemptId': current_node.get('latestAttemptId'),
                    'errorCode': exc.code, 'message': current_node['detail']})
                return False
            model_recovery.record_resolution(current, decision)
            self._record_decision(rt, current, node_id, decision, 'model')
            action = decision['action']
            if action == 'retry':
                if task_budget.exhausted(current, 'maxAttemptsPerNode', current_node['attempt']):
                    current['status'], current['engineState'] = 'attention', 'budget_exhausted'
                    current_node.update(status='attention', engineState='budget_exhausted',
                                        detail='当前步骤尝试次数已达上限；' + decision['reason'])
                else:
                    changes = {k: v.get('to') if isinstance(v, dict) else v for k, v in decision.get('parameterChanges', {}).items()}
                    if release_readout:
                        release_readout.update(state='released', endedAt=now(), reason=decision['reason'],
                            rescanRequest=deepcopy(decision['readoutRevalidation']))
                        current_node.get('parameterOverrides', {}).pop('amplitudes', None)
                        current_node['parameters'].pop('amplitudes', None)
                    current_node.setdefault('parameterOverrides', {}).update(changes)
                    current_node['parameters'].update(changes)
                    smart_sampling.commit_retry(current, current_node, sampling_plan_controller)
                    smart_rabi_window.commit_retry(current_node, window_authorization)
                    current_node['engineState'], current_node['status'] = 'retry_queued', 'pending'
                    current_node['detail'] = decision['reason']
                    current['status'], current['engineState'] = 'queued', 'queued'
            elif action == 'backtrack':
                affected = self._invalidate(current, decision['targetNodeId'], include_target=True)
                current['currentNodeId'] = decision['targetNodeId']
                current['status'], current['engineState'] = 'queued', 'backtrack_queued'
            elif action == 'stop':
                current['status'], current['engineState'] = 'failed', 'budget_or_evidence_stop'
                current_node.update(status='attention', engineState='budget_or_evidence_stop', detail=decision['reason'])
            else:
                current['status'], current['engineState'] = 'attention', 'waiting_operator'
                current_node.update(status='attention', engineState='waiting_operator', detail=decision['reason'])
            self._finish_timing(current)
            self.store.save(rt, current, 'model_decision', {'message': decision['reason'], 'action': action})
        return current['status'] == 'queued'

    @staticmethod
    def _ancestors(workflow, node):
        ancestors = set(node['dependsOn'])
        while True:
            expanded = ancestors | {d for n in workflow['nodes'] if n['id'] in ancestors for d in n['dependsOn']}
            if expanded == ancestors:
                return sorted(ancestors)
            ancestors = expanded
