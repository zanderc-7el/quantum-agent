"""Create a run and issue explicit operator commands against it.

Each command is idempotent on its operationId, checked against the
expected revision, and persisted before it returns.
"""
from contextlib import nullcontext
from copy import deepcopy
import json

from .backtrack_admission import admit_backtrack
from .catalog import (VERSION, PARAMETERS, SCIENCE_METHODS, WORKING_POINT_VERSION,
                       WORKING_POINT_OMITTED)
from .common import APIError, digest, dumps, ident
from .manual_steps import awaiting_acceptance, is_manual
from .ownership_diagnostics import OwnershipRefusal
from .parameter_names import PARAMETER_ALIASES
from .patch_points import detached_science_profile, now
from .quality import GATES, science_rules
from .readout_withdrawal import READOUT_KEYS, VERSION as READOUT_WITHDRAWAL_VERSION, restoration_source
from .result_archive import record_effect
from .store import AccountingBudget, Budget, StepSpec
from .workspace import device_key
from .working_point import build_working_point_seed
from . import shot_accounting, workflow_budget as task_budget

TERMINAL = {'completed', 'failed', 'aborted'}

class WorkflowCommands:
    def create(self, data, *, _rt=None, _binding=None, _campaign_id=None, _stability=None, _budget_parent=None):
        if '_budget_parent' in data or 'accountingParent' in data:
            raise APIError('INVALID_BUDGET_SCOPE', '子任务计量授权由控制器从父任务绑定', 409)
        if _budget_parent is not None and (_rt is None or not _rt.db.in_transaction):
            raise APIError('INVALID_BUDGET_SCOPE', '子任务计量授权缺少原事务', 409)
        # Replaying an already-created draft must not depend on later source
        # freshness. No new execution is authorized by this idempotent response.
        if _rt is None and 'operationId' in data:
            operation = data['operationId']
            if not isinstance(operation,str) or not 1 <= len(operation) <= 256:
                raise APIError('OPERATION_ID_REQUIRED', '创建操作编号无效')
            try:
                request_hash = digest({'kind':'create_workflow','body':data})
            except (ValueError,TypeError):
                raise APIError('INVALID_PARAMETERS', '参数必须是有限数值或有效文本') from None
            with self.store.connect() as reader:
                previous = reader.db.execute('SELECT request_hash,response FROM platform_commands WHERE id=?',(operation,)).fetchone()
            if previous:
                if previous['request_hash'] != request_hash:
                    raise APIError('IDEMPOTENCY_CONFLICT', '同一操作编号不能提交不同请求', 409)
                return json.loads(previous['response'])
        if data.get('executionProfile') not in (None, 'science-v3', 'science-v3-irb', 'science-flux','science-shape-repeat5'):
            raise APIError('UNKNOWN_ADAPTER', '未知新任务执行配置')
        if data.get('biasDeploymentVersionId') and (data.get('executionProfile')!='science-flux' or not data.get('sourceWorkflowId')):
            raise APIError('BIAS_DEPLOYMENT_SCOPE','独立偏置接线仅用于实测资源的偏置任务',409)
        if data.get('sourceWorkflowId'):
            if data.get('executionProfile') not in ('science-v3','science-v3-irb','science-flux','science-shape-repeat5') or data.get('chipVersionId') or data.get('deploymentVersionId'):
                raise APIError('SCIENCE_CONFIGURATION_AMBIGUOUS', '实测来源只用于独立科学配置，不能混选已发布版本', 409)
            if _binding is None:
                ids = data.get('resourceIds')
                if not isinstance(ids,list) or len(ids) != 1:
                    raise APIError('SCIENCE_SOURCE_SCOPE', '实测来源绑定只能选择一个资源', 409)
                binding = self._observed_science_binding(data['sourceWorkflowId'],ids[0],rt=_rt)
                if data.get('biasDeploymentVersionId'):
                    from .flux_binding import published_bias_binding
                    binding=published_bias_binding(self.workspace.chips,binding,data['biasDeploymentVersionId'],ids[0])
                if data.get('executionProfile')=='science-flux':
                    from .flux_binding import scope_flux_binding
                    binding=scope_flux_binding(binding,ids[0])
                return self.with_binding(binding).create(data,_rt=_rt,_binding=binding,
                    _campaign_id=_campaign_id,_stability=_stability, _budget_parent=_budget_parent)
        if _binding is None and (data.get('chipVersionId') or data.get('deploymentVersionId')):
            _binding = self.workspace.chips.resolve_binding(data.get('chipVersionId'), data.get('deploymentVersionId'), data.get('resourceIds'))
            return self.with_binding(_binding).create(data, _rt=_rt, _binding=_binding, _campaign_id=_campaign_id, _stability=_stability, _budget_parent=_budget_parent)
        current_profile='science-shape-repeat5' if self.profile.get('scienceRepeat5Policy') else 'science-flux' if self.profile.get('scienceFluxPolicy') else 'science-v3-irb' if self.profile.get('scienceIRBPolicy') else 'science-v3' if self.profile.get('sciencePolicy') else None
        if data.get('executionProfile') in ('science-v3','science-v3-irb','science-flux','science-shape-repeat5') and data['executionProfile']!=current_profile:
            if not _binding:
                raise APIError('SCIENCE_CONFIGURATION_REQUIRED', '科学实验须选择已发布的芯片和接线版本', 409)
            detached = deepcopy(_binding)
            detached['profile']=detached_science_profile(self.root,detached['profile'],data['executionProfile'])
            detached['digest'] = digest({key: value for key, value in detached.items() if key != 'digest'})
            return self.with_binding(detached).create(data, _rt=_rt, _binding=detached,
                _campaign_id=_campaign_id, _stability=_stability, _budget_parent=_budget_parent)
        if _rt is None and 'operationId' in data:
            operation = data['operationId']
            if not isinstance(operation, str) or not 1 <= len(operation) <= 256:
                raise APIError('OPERATION_ID_REQUIRED', '创建操作编号无效')
            try:
                request_hash = digest({'kind': 'create_workflow', 'body': data})
            except (ValueError, TypeError):
                raise APIError('INVALID_PARAMETERS', '参数必须是有限数值或有效文本') from None
            with self.store.transaction() as rt:
                prior = rt.db.execute('SELECT request_hash,response FROM platform_commands WHERE id=?', (operation,)).fetchone()
                if prior:
                    if prior['request_hash'] != request_hash:
                        raise APIError('IDEMPOTENCY_CONFLICT', '同一操作编号不能提交不同请求', 409)
                    return json.loads(prior['response'])
                result = self.create(data, _rt=rt, _binding=_binding, _campaign_id=_campaign_id, _stability=_stability, _budget_parent=_budget_parent)
                rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (operation, request_hash, dumps(result)))
                return result
        mode = data.get('mode', 'replay')
        if mode not in ('replay', 'real'):
            raise APIError('INVALID_MODE', '请选择历史回放或真机测量')
        name = str(data.get('name', '')).strip()
        if not 1 <= len(name) <= 200:
            raise APIError('INVALID_NAME', '任务名称长度须为 1–200')
        resources = {r['id']: r for r in self.history['resources']}
        selected = data.get('resourceIds')
        if not selected:
            target = str(data.get('target', '')).strip()
            selected = [target] if target in resources else []
        if not isinstance(selected, list) or not selected or len(set(selected)) != len(selected) or any(r not in resources for r in selected):
            raise APIError('UNKNOWN_RESOURCE', '请选择当前芯片版本中的比特')
        supported_resources = self.adapter.capabilities().get('resources')
        if mode == 'real' and self._physical_adapter and isinstance(supported_resources, list) and any(r not in supported_resources for r in selected):
            raise APIError('UNSUPPORTED_RESOURCE', '当前执行器尚未绑定所选对象的真机映射；请选择已支持资源')
        experiment = data.get('experiment', 'single')
        if experiment not in ('single', 'two'):
            raise APIError('INVALID_EXPERIMENT', '未知实验类型')
        policy = data.get('policy', 'threshold')
        if policy not in ('strict', 'threshold', 'autopilot'):
            raise APIError('INVALID_POLICY', '未知运行策略')
        science = bool(self.profile.get('sciencePolicy') or self.profile.get('scienceFluxPolicy'))
        if self.profile.get('scienceFluxPolicy') and data.get('executionProfile')!='science-flux':
            raise APIError('SCIENCE_PROFILE_REQUIRED','偏置扫描与点位调用必须显式选择独立执行配置',409)
        if self.profile.get('scienceRepeat5Policy') and data.get('executionProfile')!='science-shape-repeat5':
            raise APIError('SCIENCE_PROFILE_REQUIRED','五门 Rabi 来源链必须显式选择独立执行配置',409)
        if self.profile.get('scienceIRBPolicy') and not self.profile.get('scienceRepeat5Policy') and data.get('executionProfile')!='science-v3-irb':
            raise APIError('SCIENCE_PROFILE_REQUIRED','X/2 DRAG 与 IRB 必须显式选择独立执行配置',409)
        gates_version,science_gates=science_rules(self.profile)
        if science and (mode != 'real' or policy != 'strict' or len(selected) != 1
                        or data.get('manualProcedureId') not in SCIENCE_METHODS or _stability is not None):
            raise APIError('SCIENCE_MANUAL_REQUIRED', '科学执行仅允许单比特人工逐步实验，并须明确选择测项', 409)
        coverage = data.get('coverage', 'full' if mode == 'real' else 'main')
        if coverage not in ('main', 'full', 'working_point'):
            raise APIError('INVALID_COVERAGE', '测量范围必须是 main、full 或 working_point')
        from .arclight_versions import fresh_lineage
        analysis_lineage = fresh_lineage(self, data, mode, policy, coverage, selected, _rt)
        seed = None
        if coverage == 'working_point':
            if mode != 'real' or experiment != 'single' or selected != ['Q11']:
                raise APIError('WORKING_POINT_SCOPE', '复刻工作点仅支持新建 Q11 真机单比特任务', 409)
            seed = build_working_point_seed(self.adapter)
        nodes, edges = self.catalog.nodes([resources[r] for r in selected], mode, self.adapter.capabilities(), experiment, coverage)
        if _stability is not None:
            nodes = [node for node in nodes if node['procedureId'] in ('sq_spectroscopy', 'sq_t1')]
            if len(nodes) != 2 or any(node['capability'] != 'available' for node in nodes):
                raise APIError('UNSUPPORTED_METHOD', '周期任务需要定频和 T1 执行能力', 409)
            nodes.sort(key=lambda node: node['procedureId'] != 'sq_spectroscopy')
            nodes[0]['dependsOn'] = []
            nodes[0]['parameterOverrides'] = {'span_hz': _stability['spanHz'], 'points': _stability['points']}
            nodes[1]['dependsOn'] = [nodes[0]['id']]
            edges = [{'from': nodes[0]['id'], 'to': nodes[1]['id']}]
        if seed:
            for node in nodes:
                node['parameters'] = deepcopy(seed['parameters'])
                node['parameterVersions'] = {key: 0 for key in seed['parameters']}
        from .experiment_setup import manual_selection
        manual_experiment = manual_selection(self, data, nodes, selected)
        if science:
            nodes = [node for node in nodes if node['id'] == manual_experiment['nodeId']]
            edges = []
        shot_budget = (30000000 if mode == 'real' and coverage in ('full', 'working_point') else 8000000) * len(selected)
        initial_budget = data.get('budget', {})
        ceilings = task_budget.CEILINGS
        accounting_parent = None
        accounting_only = initial_budget == {'mode':task_budget.MODE}
        if _budget_parent is not None:
            if _stability is not None or initial_budget not in ({},{'mode':task_budget.MODE}):
                raise APIError('INVALID_BUDGET_SCOPE', '子任务计量许可与请求预算不一致', 409)
            accounting_parent = task_budget.inherit_smart_budget(self, _rt, _budget_parent, data, _binding)
            accounting_only = True
            initial_budget = dict.fromkeys(ceilings)
        elif accounting_only:
            initial_budget = task_budget.limits_for_accounting(mode,selected,experiment,policy,_stability is not None,self.adapter_id)
        elif not isinstance(initial_budget,dict) or set(initial_budget)-set(ceilings) or any(type(v) is not int or not 1 <= v <= ceilings[k] for k,v in initial_budget.items()):
            raise APIError('INVALID_BUDGET','初始预算必须为范围内的正整数')
        shot_budget = initial_budget.get('maxTotalShots',shot_budget)
        node_attempts = initial_budget.get('maxAttemptsPerNode',3)
        workflow_attempts = initial_budget.get('maxWorkflowAttempts',40)
        wf = {'id': ident('wf'), 'revision': 0, 'mode': mode, 'name': name, 'machine': '八号机',
              'target': '、'.join(selected), 'resourceIds': selected, 'qubits': len(selected),
              'experiment': experiment, 'coverage': coverage, 'type': data.get('type', 'adaptive'), 'policy': policy,
              'scenario': 'normal', 'status': 'draft', 'engineState': 'draft', 'progress': 0,
              'owner': '现场操作员', 'ownerId': 'local-operator', 'createdAt': now(),
              'elapsed': 0, 'firstAcquisitionAt': None, 'finishedAt': None,
              'iterations': 0, 'approved': False, 'events': [], 'nodes': nodes, 'edges': edges,
              'blueprintVersion': 'science-manual/3' if science else WORKING_POINT_VERSION if seed else VERSION,
              'gates': deepcopy(science_gates if science else GATES),
              'gatesVersion': gates_version if science else 'diagnostic-gates/1',
              'adapterId': self.adapter_id, 'adapterProfileHash': self.adapter_profile_hash,
              'maxAttemptsPerNode': node_attempts, 'maxWorkflowAttempts': workflow_attempts, 'hardwareConfirmed': False,
              'maxTotalShots': shot_budget, 'reservedShots': 0,
              'budget': {'maxTotalShots': shot_budget, 'maxAttemptsPerNode': node_attempts, 'maxWorkflowAttempts': workflow_attempts,
                         'resourceCount': len(selected), 'basis': 'working-point-pulse-30M-per-resource' if seed else 'full-single-qubit-30M-per-resource' if coverage == 'full' else 'main-8M-per-resource'},
              'cancelRequested': None, 'processedRecordIds': [], 'workflowComplete': False}
        if accounting_only:
            wf['budget'].update(mode=task_budget.MODE, basis='operator_selected_accounting')
            if accounting_parent:
                wf['budget'].update(basis='smart_parent_accounting', parent=accounting_parent)
        if analysis_lineage:
            wf['analysisLineage'] = analysis_lineage
        if manual_experiment:
            wf.update(manualExperiment=manual_experiment, currentNodeId=manual_experiment['nodeId'])
        if science:
            wf.update(executionProfile='science-shape-repeat5' if self.profile.get('scienceRepeat5Policy') else 'science-flux' if self.profile.get('scienceFluxPolicy') else 'science-v3-irb' if self.profile.get('scienceIRBPolicy') else 'science-v3', gatesSha256=digest(wf['gates']),
                      completionScope={'selectedNodeCount': 1, 'meaning': '仅指所选科学测项首测、独立复测并经人工确认'})
        if _stability is not None:
            wf.update(stabilityBinding=deepcopy(_stability), initialParameters=deepcopy(_stability['parameters']),
                      completionScope={'selectedNodeCount': 2, 'full13Fresh': False,
                          'omittedProcedures': [], 'meaning': '本轮定频与 T1；门与读出使用所关联的既有标定'})
        if seed:
            wf['seedReference'] = seed
            wf['completionScope'] = {'selectedNodeCount': len(nodes), 'omittedProcedures': list(WORKING_POINT_OMITTED),
                'full13Fresh': False, 'meaning': '仅指所选10项脉冲测量完成本轮独立验收；不代表原13项全流程均已新测。'}
        if _binding:
            wf.update(configurationBinding=deepcopy(_binding), campaignId=_campaign_id,
                      initializationSource=deepcopy(_binding.get('source', {})))
            wf.update({key:_binding[key] for key in ('chipVersionId','deploymentVersionId') if _binding.get(key)})
            if _binding.get('biasDeploymentVersionId'):wf['biasDeploymentVersionId']=_binding['biasDeploymentVersionId']
            if _binding.get('observedResourceBinding'):
                wf['observedResourceBinding'] = deepcopy(_binding['observedResourceBinding'])
            wf['machine'] = self.profile.get('machine', '八号机')
        with (nullcontext(_rt) if _rt is not None else self.store.transaction()) as rt:
            for rule in self.experience.published_rules(rt):
                scope = rule['scope']
                if _binding and scope.get('chipVersionId') != _binding['chipVersionId']:
                    continue
                for node in nodes:
                    if scope.get('resourceId') == node['resourceId'] and scope.get('ownerId') == node['ownerId'] and scope.get('procedureId', node['procedureId']) == node['procedureId']:
                        node['rules'].append(deepcopy(rule))
            if accounting_only:
                registered_budget = AccountingBudget(shots=500, timeout_s=3600)
                parent_id = (wf['budget'].get('parent') or {}).get('parentWorkflowId')
                rt.db.execute('INSERT INTO platform_accounting_workflows VALUES(?,?)', (wf['id'], parent_id))
            else:
                registered_budget = Budget(shots=500, max_attempts=node_attempts, timeout_s=3600, max_total_shots=shot_budget)
            for node in nodes:
                reads, writes = PARAMETERS.get(node['procedureId'], ([], []))
                prefix = wf['id'] + ':' + node['resourceId'] + ':'
                norm = lambda k: prefix + PARAMETER_ALIASES.get(k, k)
                rt.register(StepSpec(wf['id'] + '/' + node['id'],
                                     depends_on=tuple(wf['id'] + '/' + n for n in node['dependsOn']),
                                     reads=tuple(norm(k) for k in reads), writes=tuple(norm(k) for k in writes),
                                     resources=(device_key(self.profile),), budget=registered_budget,
                                     criteria=deepcopy(wf['gates'].get(node['procedureId'], {}))))
            self.store.save(rt, wf, 'created', {'message': ('历史回放' if mode == 'replay' else '真机测量') + '任务已创建'})
        return wf

    def action(self, workflow_id, payload, *, _rt=None):
        scoped = self.for_workflow(workflow_id, _rt)
        if scoped is not self:
            return scoped.action(workflow_id, payload, _rt=_rt)
        with (nullcontext(_rt) if _rt is not None else self.store.transaction()) as rt:
            wf = self.get(workflow_id, rt)
            action = payload.get('action')
            existing, hash_value = self._command(rt, wf, payload, 'action', stop_intent=action in ('pause', 'abort'))
            if existing:
                return existing
            if wf.get('configurationIssue') and action not in ('pause', 'abort'):
                raise APIError('CONFIGURATION_REQUIRED', '请补齐并发布配置后，为此比特建立新任务', 409)
            if wf['status'] in TERMINAL and action not in ('pause', 'abort'):
                raise APIError('TERMINAL_RUN', '已结束任务不能再次下发；请创建新任务', 409)
            if is_manual(wf) and action in ('start', 'resume', 'retry', 'queue_rb_diagnostic'):
                raise APIError('MANUAL_STEP_REQUIRED', '人工逐步任务须明确选择步骤并运行本步', 409)
            diagnostic = wf.get('rbDiagnostic') or {}
            if diagnostic.get('state') in ('queued', 'running') and action not in ('pause', 'abort', 'reconcile'):
                raise APIError('RB_DIAGNOSTIC_ACTIVE', '单次RB诊断期间仅允许暂停、终止或回执核查', 409)
            if (diagnostic and wf.get('currentNodeId') == diagnostic.get('targetNodeId')
                    and action in ('resume', 'retry', 'approve', 'decide', 'confirm_hardware')):
                raise APIError('RB_DIAGNOSTIC_CLOSED', 'RB诊断不通过普通继续操作推进；请显式重新检查诊断条件或回退原前置步骤', 409)
            if action in ('retry', 'backtrack'):
                target_id = payload.get('targetNodeId') if action == 'backtrack' else payload.get('nodeId')
                target = self._node(wf, target_id)
                if target['procedureId'] == 'sq_rb' and any(self._node(wf, d)['engineState'] != 'verified' for d in target['dependsOn']):
                    raise APIError('PREREQUISITES_MISSING', '普通RB操作必须满足原图全部依赖；诊断须使用独立版本化命令', 409)
            if action == 'run_step':
                self._queue_manual_step(rt, wf, payload)
            elif action == 'start':
                if wf['status'] != 'draft':
                    raise APIError('INVALID_STATE', '仅草稿可开始', 409)
                wf['status'], wf['engineState'] = 'queued', 'queued'
                if wf.get('configurationBinding'):
                    wf.update(hardwareConfirmed=True, hardwareConfirmedAt=now())
            elif action == 'queue_rb_diagnostic':
                self._queue_rb_diagnostic(rt, wf, payload)
            elif action in ('pause', 'abort'):
                if action == 'pause':
                    from .smart_main_checkpoint import remember_planning
                    remember_planning(self, rt, wf)
                before_stop = (wf['status'], wf['engineState'], wf.get('cancelRequested'))
                pending_effect = rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (wf['id'],)).fetchone()
                unknown_effect = rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state='unknown'", (wf['id'],)).fetchone()
                quarantined = rt.db.execute("SELECT 1 FROM platform_leases WHERE workflow_id=? AND state='quarantined'", (wf['id'],)).fetchone()
                # An abort is stronger than pause and must survive a second click.
                stop = 'abort' if action == 'abort' or wf.get('cancelRequested') == 'abort' else 'pause'
                if (wf['engineState'] == 'needs_reconciliation' or unknown_effect or quarantined
                        or (wf['status'] != 'running' and (self._has_lease(rt, wf['id']) or pending_effect))):
                    wf.update(status='attention', engineState='needs_reconciliation', cancelRequested=stop)
                elif wf['status'] == 'running':
                    wf.update(cancelRequested=stop, engineState='stopping_at_checkpoint' if stop == 'abort' else 'pausing_at_checkpoint')
                elif wf['status'] not in TERMINAL and not (action == 'pause' and wf['status'] in ('draft', 'paused')):
                    wf.update(status='aborted' if stop == 'abort' else 'paused',
                              engineState='aborted' if stop == 'abort' else 'paused', cancelRequested=None)
                if before_stop == (wf['status'], wf['engineState'], wf.get('cancelRequested')):
                    # A fresh stop operation against a stopped task is also a
                    # receipt, not a new experiment or an artificial revision.
                    rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], hash_value, dumps(wf)))
                    return wf
            elif action in ('resume', 'retry'):
                if wf['status'] not in ('paused', 'attention', 'failed'):
                    raise APIError('INVALID_STATE', '当前状态不能继续或重试', 409)
                if self._has_lease(rt, wf['id']):
                    raise APIError('RECONCILIATION_REQUIRED', '上次设备操作状态未知，先核查回执', 409)
                if action == 'retry':
                    node = self._node(wf, payload.get('nodeId'))
                    admission_node = next((n for n in wf['nodes'] if n['id'] == wf.get('currentNodeId')
                                           and n['engineState'] == wf['engineState'] and n.get('lastAdmissionError')), None)
                    if (wf['engineState'] in ('plan_rejected', 'budget_exhausted') and admission_node
                            and node['id'] != admission_node['id']):
                        raise APIError('ADMISSION_NODE_CHANGED', '请重试本次参数预检未通过的节点', 409)
                    if task_budget.exhausted(wf, 'maxAttemptsPerNode', node['attempt']):
                        raise APIError('ATTEMPT_BUDGET', '该节点已达到本轮重试预算', 409)
                    node['status'], node['engineState'] = 'pending', 'retry_queued'
                from .smart_main_checkpoint import resume_planning
                planning = action == 'resume' and resume_planning(self, rt, wf)
                if action == 'retry' and wf.get('smartRun'):
                    wf['smartRun'].pop('pausedPlanning', None)
                wf['status'], wf['engineState'], wf['cancelRequested'] = 'queued', 'decision_queued' if planning else 'queued', None
            elif action == 'decide':
                legacy_decision_error = self._legacy_decision_error(rt, wf, payload.get('nodeId'))
                if wf['mode'] != 'real' or wf['policy'] != 'autopilot' or (wf['engineState'] not in ('quality_attention', 'waiting_model', 'budget_updated') and not legacy_decision_error):
                    raise APIError('INVALID_STATE', '仅自主策略下待处理的质量结果或模型等待状态可重新请求决策', 409)
                if self._has_lease(rt, wf['id']) or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (wf['id'],)).fetchone():
                    raise APIError('RECONCILIATION_REQUIRED', '采集状态尚待核查，不能请求新决策', 409)
                node = self._node(wf, payload.get('nodeId'))
                if not node.get('result') or node['result'].get('stale'):
                    raise APIError('CURRENT_EVIDENCE_REQUIRED', '需要当前未失效的采集结果才能重新决策', 409)
                if wf['engineState'] == 'budget_updated' and (node['id'] != wf.get('currentNodeId')
                        or node['result'].get('quality', {}).get('status') not in ('failed', 'unverified')):
                    raise APIError('CURRENT_EVIDENCE_REQUIRED', '预算调整后仅可基于当前步骤未通过或待验证的结果重新决策', 409)
                wf['currentNodeId'] = node['id']
                wf['status'], wf['engineState'] = 'queued', 'decision_queued'
                node.update(status='attention', engineState='decision_queued', detail='等待基于当前实测结果重新请求模型决策')
                if legacy_decision_error:
                    self.store.save(rt, wf, 'legacy_model_decision_recovery', {
                        'message': '旧版本模型证据引用错误已进入重新决策；原始采集与尝试历史保持不变',
                        'nodeId': node['id'], 'attemptId': node.get('latestAttemptId'), 'errorCode': 'BAD_EVIDENCE'})
            elif action == 'approve':
                if is_manual(wf):
                    self._approve_manual_step(rt, wf, payload)
                else:
                    node = self._node(wf, payload.get('nodeId'))
                    if node.get('result', {}).get('quality', {}).get('status') != 'passed' or node.get('result', {}).get('stale'):
                        raise APIError('GATE_NOT_PASSED', '确认操作不能将未通过或未验证的指标变为合格', 409)
                    node['status'], node['engineState'] = 'success', 'verified'
                    wf['status'], wf['engineState'], wf['approved'] = 'queued', 'queued', True
            elif action == 'backtrack':
                if is_manual(wf):
                    self._manual_idle(rt, wf)
                if wf['status'] == 'running' or self._has_lease(rt, wf['id']):
                    raise APIError('RESOURCE_BUSY', '等待当前采集结束后再回退', 409)
                target = payload.get('targetNodeId')
                target_node = self._node(wf, target)
                if (is_manual(wf) and awaiting_acceptance(wf) and target != wf.get('currentNodeId')
                        and target not in self._ancestors(wf, self._node(wf))):
                    raise APIError('ACCEPTANCE_REQUIRED', '请确认当前结果，或明确回退当前步骤及其上游', 409)
                admit_backtrack(wf, target_node)
                if self._physical_adapter:
                    self._assert_adapter_binding(wf)
                    parameters, versions = self._parameters(rt, wf, target_node)
                    trial, _ = self._readout_retry_parameters(rt, wf, target_node, parameters, versions, {})
                    self._validate_plan(wf, target_node, trial, versions,
                        ident('operator-backtrack-plan'), joint_budget=True, rt=rt)
                origin = payload.get('nodeId') or wf.get('currentNodeId') or target
                affected = self._invalidate(wf, target, include_target=True)
                wf['currentNodeId'], wf['status'], wf['engineState'] = target, 'queued', 'backtrack_queued'
                if is_manual(wf):
                    wf.update(status='paused', engineState='manual_ready', approved=False, workflowComplete=False)
                self._record_decision(rt, wf, origin, {'action': 'backtrack', 'reason': '操作员请求回到前置步骤', 'evidenceIds': [],
                                                     'targetNodeId': target, 'invalidatedNodes': affected}, 'operator')
            elif action == 'confirm_hardware':
                if wf['mode'] != 'real' or wf['engineState'] != 'waiting_hardware':
                    raise APIError('INVALID_STATE', '当前任务没有等待硬件交接', 409)
                ownership = self.hardware_ownership(refresh=True)
                if not ownership['verified'] or ownership['owners']:
                    raise OwnershipRefusal(wf, next((n for n in wf['nodes'] if n['id']==wf.get('currentNodeId')), {}), ownership, 'confirmation')
                wf['hardwareConfirmed'], wf['hardwareConfirmedAt'] = True, now()
                wf.pop('sharedDeviceFault', None)
                wf['status'], wf['engineState'] = 'queued', 'queued'
                if is_manual(wf):
                    wf.update(status='paused', engineState='manual_ready')
                    self._clear_confirmed_hardware_wait(wf)
                    if wf.get('manualStep'):
                        wf['manualStep'].update(state='interrupted', finishedAt=now())
            elif action == 'reconcile':
                if wf['engineState'] != 'needs_reconciliation':
                    raise APIError('INVALID_STATE', '当前任务不需要执行回执核查', 409)
                unknown = list(rt.db.execute("SELECT * FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)))
                remaining = []
                for effect in unknown:
                    source = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=? AND workflow_id=?',
                        (effect['attempt_id'],workflow_id)).fetchone()
                    execution = self.for_attempt(workflow_id,json.loads(source[0]),rt) if source else self
                    if json.loads(effect['request']).get('executionBinding'):
                        from .attempt_execution import validate_request
                        execution=validate_request(self,rt,json.loads(effect['request']))
                    receipt = execution.adapter.reconcile(effect['operation_id'])
                    if receipt.get('status') == 'completed' and isinstance(receipt.get('result'), dict):
                        recovered = deepcopy(receipt['result'])
                        recovered['receiptQuality'] = recovered.get('quality')
                        recovered['quality'] = {'status': 'unverified', 'reasons': ['已找回采集回执，尚未重新完成本轮独立复测和冻结规则验收']}
                        recovered['artifacts'] = [self._artifact(rt, a) for a in recovered.get('artifacts', [])]
                        rt.db.execute("UPDATE platform_effects SET state='completed',result=? WHERE operation_id=?", (dumps(recovered), effect['operation_id']))
                        record_effect(rt.db, effect['operation_id'], self.root)
                        row = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=?', (effect['attempt_id'],)).fetchone()
                        if row:
                            attempt = json.loads(row[0])
                            selection = self._completed_selection_for_reconciliation(rt, workflow_id, attempt, effect)
                            if selection is not None:
                                recovered['selectionResult'] = selection
                            attempt.update(result=recovered, state='reconciled_unverified', endedAt=now())
                            self.store.attempt(rt, workflow_id, attempt)
                            node = self._node(wf, attempt['nodeId'])
                            node.update(result=recovered, status='attention', engineState='reconciled_unverified',
                                        detail='已找回完成回执；尚未重新满足本轮独立验收')
                    elif receipt.get('status') == 'not_started':
                        rt.db.execute("UPDATE platform_effects SET state='not_started',result=? WHERE operation_id=?", (dumps(receipt), effect['operation_id']))
                    elif receipt.get('status') in ('cancelled', 'failed_after_shutdown') and receipt.get('shutdownConfirmed') is True:
                        receipt['partialArtifacts'] = [self._artifact(rt, artifact) for artifact in receipt.get('partialArtifacts', [])]
                        rt.db.execute('UPDATE platform_effects SET state=?,result=? WHERE operation_id=?', (receipt['status'], dumps(receipt), effect['operation_id']))
                        record_effect(rt.db, effect['operation_id'], self.root)
                        row = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=?', (effect['attempt_id'],)).fetchone()
                        if row:
                            attempt = json.loads(row[0])
                            selection = self._completed_selection_for_reconciliation(rt, workflow_id, attempt, effect)
                            partial_result = self._partial_result(receipt['partialArtifacts'], [receipt], selection_retained=selection is not None)
                            if selection is not None:
                                partial_result['selectionResult'] = selection
                            attempt.update(state=receipt['status'], endedAt=now(), result=partial_result)
                            self.store.attempt(rt, workflow_id, attempt)
                            self._node(wf, attempt['nodeId']).update(result=attempt['result'], status='attention', engineState=receipt['status'], detail=partial_result['executionSummary']['message'])
                    else:
                        remaining.append(effect['operation_id'])
                if remaining:
                    wf['status'], wf['engineState'] = 'attention', 'needs_reconciliation'
                else:
                    rt.db.execute('DELETE FROM platform_leases WHERE workflow_id=?', (workflow_id,))
                    if wf.get('cancelRequested'):
                        self._finish_cancel_locked(rt, wf)
                    else:
                        wf['status'], wf['engineState'] = 'paused', 'reconciled'
            else:
                raise APIError('INVALID_ACTION', '未知操作')
            if diagnostic.get('state') in ('queued', 'running') and wf['status'] in ('paused', 'aborted'):
                diagnostic.update(state='interrupted', finishedAt=now(), resultStatus='unverified')
            if action in ('pause', 'abort') and wf['status'] in ('paused', 'aborted') and wf.get('manualStep', {}).get('state') == 'queued':
                wf['manualStep'].update(state='interrupted', finishedAt=now())
            if action == 'pause' and is_manual(wf) and awaiting_acceptance(wf):
                wf['engineState'] = 'awaiting_acceptance'
            self._finish_timing(wf)
            stop_message = None
            if action in ('pause', 'abort'):
                if wf.get('cancelRequested'):
                    stop_message = '已收到' + ('终止' if wf['cancelRequested'] == 'abort' else '暂停') + '请求'
                    stop_message += '，设备停止回执尚待核查' if wf['engineState'] == 'needs_reconciliation' else '，等待采集停止检查点'
                else:
                    stop_message = '任务已终止' if wf['status'] == 'aborted' else '任务已暂停'
            action_event = {'message': stop_message or '操作：' + action}
            if wf['status'] == 'queued':
                # Queue order follows this authorization, not the age of its task.
                wf['queueEnteredAt'] = now()
            if wf.get('sharedDeviceFault') and wf['status'] == 'queued' and action in ('resume', 'retry', 'run_step'):
                # This is a new explicit retry permit, not a claim that the
                # hardware is healthy. Original fault events/receipts remain.
                wf.pop('sharedDeviceFault', None)
                action_event.update(sharedDeviceFaultRetryAuthorized=True, operationId=payload['operationId'],
                    message='已授权重试共享设备故障任务；执行前仍须通过设备预检和独占检查')
            self.store.save(rt, wf, action, action_event)
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], hash_value, dumps(wf)))
        self.wake.set()
        return wf

    def withdraw_readout_candidate(self, workflow_id, payload):
        """Explicit operator restoration, never an experimental calibration commit."""
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            existing, request_hash = self._command(rt, wf, payload, 'readout_withdrawal')
            if existing:
                return existing
            if set(payload) != {'operationId', 'expectedRevision', 'revalidationId', 'sourceAttemptId', 'reason'}:
                raise APIError('INVALID_READOUT_WITHDRAWAL', '撤回请求只接受操作编号、版本、重建编号、来源尝试及原因')
            reason = payload.get('reason')
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
                raise APIError('INVALID_READOUT_WITHDRAWAL', '请填写 1–2000 字的撤回原因')
            if wf['mode'] != 'real' or wf['status'] not in ('paused', 'attention') or wf.get('cancelRequested'):
                raise APIError('INVALID_STATE', '只能在真机任务已暂停或待处理的检查点撤回候选', 409)
            if (self._has_lease(rt, workflow_id) or rt.db.execute(
                    "SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone()):
                raise APIError('RECONCILIATION_REQUIRED', '采集租约或未知回执尚未释放，不能撤回读出候选', 409)
            self._assert_adapter_binding(wf)
            markers = [m for m in wf.get('readoutRevalidations', {}).values()
                       if m.get('id') == payload['revalidationId']]
            if (len(markers) != 1 or markers[0].get('state') not in ('active', 'fixed_failed')
                    or markers[0].get('sourceAttemptId') != payload['sourceAttemptId']
                    or markers[0].get('origin') == 'operator_withdrawal'):
                raise APIError('READOUT_WITHDRAWAL_MARKER', '读出重建或原候选来源已变化，不能重复撤回', 409)
            marker = markers[0]
            optimizer = self._node(wf, marker['optimizerNodeId'])
            if (optimizer.get('ownerId') != 's05_readout_optimization' or optimizer.get('procedureId') != 'ro_optimize'
                    or optimizer.get('resourceId') != marker['resourceId']
                    or optimizer['id'] != marker['resourceId'] + ':s05_readout_optimization'):
                raise APIError('READOUT_WITHDRAWAL_OWNER', '读出优化归属不匹配', 409)
            # Verify the immutable owner contract and the complete dependency graph.
            for node in wf['nodes']:
                spec = rt.steps.get(workflow_id + '/' + node['id'])
                reads, writes = PARAMETERS.get(node['procedureId'], ([], []))
                prefix = workflow_id + ':' + node['resourceId'] + ':'
                norm = lambda keys: tuple(prefix + PARAMETER_ALIASES.get(k, k) for k in keys)
                if (spec is None or tuple(spec.depends_on) != tuple(workflow_id + '/' + d for d in node['dependsOn'])
                        or tuple(spec.reads) != norm(reads) or tuple(spec.writes) != norm(writes)
                        or spec.criteria != wf['gates'].get(node['procedureId'], {})):
                    raise APIError('READOUT_WITHDRAWAL_OWNER', '已登记步骤的读写或依赖契约不匹配', 409)
            parameters, versions = self._parameters(rt, wf, {**optimizer, 'parameterOverrides': {}})
            source = restoration_source(rt.db, self.adapter, wf, marker, parameters, versions)
            before = {'values': {k: parameters[k] for k in READOUT_KEYS},
                      'parameterVersions': {k: versions[k] for k in READOUT_KEYS}}
            after = {'values': deepcopy(source['values']),
                     'parameterVersions': {k: versions[k] + 1 for k in READOUT_KEYS}}
            prefix = workflow_id + ':' + marker['resourceId'] + ':'
            for key in READOUT_KEYS:
                # Both readout components get a new version, including an equal
                # frequency: this is a new unvalidated working-point restoration.
                rt.db.execute('INSERT OR REPLACE INTO parameters VALUES(?,?,?)',
                              (prefix + key, dumps(after['values'][key]), after['parameterVersions'][key]))
                optimizer['parameterVersions'][key] = after['parameterVersions'][key]
            rt._invalidate([prefix + k for k in READOUT_KEYS])
            marker.update(state='withdrawn', endedAt=now(), withdrawalOperationId=payload['operationId'])
            self._start_readout_revalidation(rt, wf, optimizer)
            restored = wf['readoutRevalidations'][optimizer['resourceId']]
            restored.update(origin='operator_withdrawal', validationStatus='unverified',
                withdrawalOperationId=payload['operationId'], sourceAttemptId=payload['sourceAttemptId'],
                previousRevalidationId=payload['revalidationId'])
            for node in wf['nodes']:
                if node['id'] in restored['lockedNodeIds']:
                    # Current configuration display only. Historical result and
                    # attempt parameter snapshots retain their acquired values.
                    node.setdefault('parameters', {}).update(after['values'])
                    node.setdefault('parameterVersions', {}).update(after['parameterVersions'])
            # _start_readout_revalidation invalidates the entire pulse chain and
            # fixes subsequent ROopt to the restored value. Never auto-start it.
            wf.update(status='paused', engineState='readout_withdrawal_pending', cancelRequested=None,
                      workflowComplete=False, approved=False)
            record = {'ruleVersion': READOUT_WITHDRAWAL_VERSION, 'operationId': payload['operationId'],
                'source': 'operator_withdrawal', 'validationStatus': 'unverified', 'reason': reason.strip(),
                'createdAt': now(), 'before': before, 'after': after, 'sourceEvidence': source['sourceEvidence'],
                'invalidatedNodes': deepcopy(restored['lockedNodeIds']), 'revalidationId': restored['id'],
                'previousRevalidationId': payload['revalidationId'],
                'meaning': '恢复历史读出参数作为待复测工作点；不恢复任何旧验收，不启动采集。'}
            wf.setdefault('readoutWithdrawals', []).append(deepcopy(record))
            wf['lastReadoutWithdrawal'] = record
            self._record_decision(rt, wf, optimizer['id'], {'action': 'operator_withdrawal',
                'reason': record['meaning'] + ' ' + reason.strip(), 'evidenceIds': [],
                'sourceEvidence': source['sourceEvidence'], 'parameterChanges': {'before': before, 'after': after},
                'invalidatedNodes': record['invalidatedNodes'], 'ruleId': READOUT_WITHDRAWAL_VERSION}, 'operator')
            self.store.save(rt, wf, 'readout_candidate_withdrawn', {**record,
                'message': '已撤回读出候选并恢复原基准；全部受影响校准待复测，保持暂停'})
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], request_hash, dumps(wf)))
        return wf

    def set_budget(self, workflow_id, payload):
        ceilings = task_budget.CEILINGS
        try:
            dumps(payload)
        except (ValueError, TypeError):
            raise APIError('INVALID_BUDGET', '预算请求必须为有限的 JSON 值') from None
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            existing, request_hash = self._command(rt, wf, payload, 'budget')
            if existing:
                return existing
            if wf['mode'] != 'real' or wf['status'] not in ('draft', 'paused', 'attention'):
                raise APIError('INVALID_STATE', '只能在真机任务草稿、暂停或待处理检查点调整预算', 409)
            pending = rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone()
            if self._has_lease(rt, workflow_id) or pending:
                raise APIError('RECONCILIATION_REQUIRED', '采集租约或执行回执尚未确认，不能调整预算', 409)
            if set(payload) - {'operationId', 'expectedRevision', 'budget', 'reason'}:
                raise APIError('INVALID_BUDGET', '预算请求包含不允许的字段')
            proposed, reason = payload.get('budget'), payload.get('reason')
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
                raise APIError('INVALID_BUDGET_REASON', '请填写 1–2000 字的预算调整原因')
            previous = {key: wf[key] for key in ceilings}
            updated = task_budget.revised_limits(wf, proposed)
            wf.update(updated)
            wf.setdefault('budget', {}).update(updated)
            if proposed == {'mode':task_budget.MODE}:
                wf['budget'].update(mode=task_budget.MODE, basis='operator_selected_accounting')
                rt.db.execute('INSERT OR IGNORE INTO platform_accounting_workflows VALUES(?,NULL)', (workflow_id,))
                shot_accounting.import_existing(rt.db, wf, self.root)
            update = {'operationId': payload['operationId'], 'source': 'operator', 'before': previous,
                      'after': updated, 'reason': reason.strip(), 'ceilings': ceilings, 'updatedAt': now()}
            wf['lastBudgetUpdate'] = deepcopy(update)
            if wf['engineState'] == 'budget_exhausted':
                wf['engineState'] = 'budget_updated'
                if wf.get('currentNodeId'):
                    node = self._node(wf)
                    if node['engineState'] == 'budget_exhausted':
                        node.update(engineState='budget_updated', detail='操作员已调整预算；等待明确继续')
            self.store.save(rt, wf, 'budget_updated', {**update, 'message': '操作员调整任务预算：' + reason.strip() + '；未自动启动采集'})
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], request_hash, dumps(wf)))
        return wf
