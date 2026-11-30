"""The run loop and one node execution: plan, dispatch, commit, decide.

This is where a measurement is actually requested. Everything outside it
only prepares a plan or explains a stored result.
"""
from contextlib import nullcontext
from copy import deepcopy
import json
import time

from .acquisition_budget import verify_admission
from .catalog import SCIENCE_FLUX_METHODS, SCIENCE_IRB_METHODS, SCIENCE_METHODS
from .common import APIError, dumps, ident, number
from .manual_steps import awaiting_acceptance, is_manual
from .ownership_diagnostics import OwnershipRefusal
from .patch_points import evaluate, now
from .stopped_receipts import stopped_summary
from .workspace import device_fault_blocks, device_key
from . import model_recovery, shot_accounting

TERMINAL = {'completed', 'failed', 'aborted'}

class ExecutionLoop:
    def _loop(self):
        while not self.stop_event.is_set():
            if time.monotonic() >= getattr(self, '_smart_science_check', 0):
                self._smart_science_check = time.monotonic() + 1
                try:
                    from .smart_science import tick as check_smart_science
                    check_smart_science(self)
                except Exception as exc:
                    import sys
                    self._smart_science_check = time.monotonic() + 15
                    print('Q11 gate queue: '+type(exc).__name__, file=sys.stderr, flush=True)
            if time.monotonic() >= getattr(self, '_smart_report_check', 0):
                self._smart_report_check = time.monotonic() + 2
                try:
                    from .smart_q11_report_jobs import tick as check_smart_report
                    check_smart_report(self)
                except Exception as exc:
                    import sys
                    self._smart_report_check = time.monotonic() + 30
                    print('Q11 report queue: '+type(exc).__name__, file=sys.stderr, flush=True)
            if getattr(self, '_model_recovery_error', None) is None:
                try:
                    model_recovery.recover_due(self)
                except Exception as exc:
                    import sys
                    self._model_recovery_error = {'type': type(exc).__name__, 'at': now()}
                    print('Model recovery scheduler disabled: ' + type(exc).__name__, file=sys.stderr, flush=True)
            if self._stability_error is None:
                try:
                    self.stability.tick()
                except Exception as exc:
                    import sys
                    self._stability_error = {'type': type(exc).__name__, 'at': now(),
                        'message': '周期调度已暂停，请检查服务日志；普通测量队列继续受控制器管理'}
                    print('Stability scheduler paused: '+type(exc).__name__, file=sys.stderr, flush=True)
                    try:
                        self.stability.halt_after_error(type(exc).__name__)
                    except Exception:
                        # Do not dispatch periodic children if their stop could
                        # not be persisted. Their authorization remains frozen.
                        print('Stability permit persistence failed; periodic dispatch disabled', file=sys.stderr, flush=True)
            self._pause_shared_queue()
            queued = self._queued_workflows()
            if self._stability_error is not None:
                queued = [w for w in queued if not w.get('stabilityBinding')]
            if self._workspace_service is not None:
                queued = [w for w in queued if not self.workspace.queue_blocker(w)]
            if queued:
                try:
                    self.run_workflow(queued[0]['id'])
                except Exception as exc:
                    self._attention(queued[0]['id'], 'controller_error', str(exc))
            else:
                self.wake.wait(.5)
                self.wake.clear()

    def _yield_to_waiter(self, workflow_id, *, decision=False):
        """Hand over only after the complete attempt has released its lease.

        Selection and its independent verification are never separated. A known
        quality failure can defer its model request, but unknown effects or a
        quarantined lease never become a free-device claim.
        """
        with self.store.transaction() as rt:
            current = self.get(workflow_id, rt)
            if (current['mode'] != 'real' or current['policy'] != 'autopilot'
                    or current['status'] not in ('queued', 'running', 'attention')
                    or current.get('cancelRequested') or current.get('rbDiagnostic', {}).get('state') in ('queued','running')
                    or self._has_lease(rt, workflow_id)
                    or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone()):
                return False
            if not decision and all(n['engineState'] in ('verified','acknowledged','unsupported') for n in current['nodes']):
                return False
            workflows = self.store.workflows(rt)
            if self._shared_blocker(current, workflows):
                return False
            group = device_key(current.get('configurationBinding', {}).get('profile', self.profile))
            waiting = [w for w in self._queued_workflows(rt) if w['id'] != workflow_id and w['mode'] == 'real'
                       and not w.get('cancelRequested') and not w.get('configurationIssue')
                       and (not is_manual(w) or w.get('manualStep', {}).get('state') == 'queued')
                       and device_key(w.get('configurationBinding', {}).get('profile', self.profile)) == group
                       and not self._shared_blocker(w, workflows)
                       and not self._has_lease(rt, w['id'])
                       and not rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (w['id'],)).fetchone()]
            if not waiting:
                return False
            current.update(status='queued', engineState='decision_queued' if decision else 'queued', queueEnteredAt=now())
            self.store.save(rt, current, 'device_queue_yield', {
                'message': '本步采集回执已结束，先交接给已排队任务；稍后再处理本任务' if decision else '本步首测与独立复测已结束，先交接给已排队任务',
                'waitingWorkflowId': waiting[0]['id'], 'boundary': 'completed_attempt', 'decisionDeferred': decision})
        self.wake.set()
        return True

    def _replay(self, workflow_id):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            wf['status'], wf['engineState'] = 'running', 'replaying'
            self.store.save(rt, wf, 'replay_started', {'message': '开始回放已登记的真实历史记录；不会连接仪器'})
        # Replay follows original chronology, preserving every procedure and attempt.
        records = sorted((r for r in self.records if r['resourceId'] in wf['resourceIds']),
                         key=lambda r: (r['result'].get('acquiredAt') or '', r['id']))
        for index, record in enumerate(records):
            if self.stop_event.is_set():
                return
            with self.store.transaction() as rt:
                wf = self.get(workflow_id, rt)
                if wf.get('cancelRequested'):
                    self._finish_cancel_locked(rt, wf)
                    return
                if record['id'] in wf['processedRecordIds']:
                    continue
                node_id = record['resourceId'] + ':' + record['ownerId']
                node = self._node(wf, node_id)
                node['attempt'] += 1
                result = evaluate(record['result'], record['procedureId'], 'replay')
                result['artifacts'] = [self._artifact(rt, a, verify=True) for a in result['artifacts']]
                attempt = {'id': ident('attempt'), 'nodeId': node_id, 'number': node['attempt'], 'state': 'historical',
                           'startedAt': now(), 'endedAt': now(), 'parameters': record['parameters'], 'parameterVersions': {},
                           'result': result, 'operationId': wf['id'] + '/replay/' + record['id'], 'mode': 'replay',
                           'procedureId': record['procedureId'], 'sourceRecordId': record['id']}
                self.store.attempt(rt, wf['id'], attempt)
                node.update(result=result, parameters=deepcopy(record['parameters']), latestAttemptId=attempt['id'],
                            status='attention', engineState='historical', progress=100,
                            detail='历史实测：' + result.get('methodLabel', record['procedureId']) + '；当前校准未验证')
                wf['currentNodeId'], wf['progress'] = node_id, round((index + 1) * 100 / max(1, len(records)))
                wf['iterations'] += 1
                wf['processedRecordIds'].append(record['id'])
                self.store.save(rt, wf, 'historical_record', {'message': f"回放 {record['resourceId']} · {result.get('methodLabel', record['procedureId'])}", 'recordId': record['id'], 'nodeId': node_id})
            self.stop_event.wait(.08)
        self._complete(workflow_id)

    def _finish_cancel_locked(self, rt, wf):
        action = wf.get('cancelRequested') or 'pause'
        wf['status'] = 'aborted' if action == 'abort' else 'paused'
        wf['engineState'], wf['cancelRequested'] = wf['status'], None
        if action != 'abort' and is_manual(wf) and awaiting_acceptance(wf):
            wf['engineState'] = 'awaiting_acceptance'
        diagnostic = wf.get('rbDiagnostic') or {}
        if diagnostic.get('state') in ('queued', 'running'):
            diagnostic.update(state='interrupted', finishedAt=now(), resultStatus='unverified')
            wf['workflowComplete'] = False
        self._finish_timing(wf)
        self.store.save(rt, wf, wf['status'], {'message': '已在无活动采集的检查点' + ('终止' if action == 'abort' else '暂停')})

    def _parameters(self, rt, wf, node):
        prefix = wf['id'] + ':' + node['resourceId'] + ':'
        values = {k: v for k, v in self.profile.get('resources', {}).get(node['resourceId'], {}).items()
                  if k not in ('q', 'calibrationStatus') and (number(v) or k in self.profile.get('parameterBounds', {}))}
        if wf.get('stabilityBinding'):
            values.update(wf.get('initialParameters', {}))
        if (wf.get('smartRun') or {}).get('schema') == 'q11-full-same-gate/1':
            initialization = wf['smartRun'].get('initialization', {})
            values.update(initialization.get('parameters', {}))
            from .smart_q11_launch import spectroscopy_initial_hints
            values.update(spectroscopy_initial_hints(wf, node, initialization, values))
        versions = {k: 0 for k in values}
        for key, entry in rt.get_parameters().items():
            if key.startswith(prefix):
                values[key[len(prefix):]], versions[key[len(prefix):]] = entry['value'], entry['revision']
        # Observed parameters are snapshots, not overrides. A retry/backtrack
        # must inherit freshly committed upstream values unless explicitly tuned.
        values.update(node.get('parameterOverrides', {}))
        if node['procedureId'] in SCIENCE_METHODS:
            from adapters.science_v3.plans import BOUNDS
            allowed=set(self.adapter.validation_parameter_keys()) if node['procedureId'] in SCIENCE_IRB_METHODS or node['procedureId'] in SCIENCE_FLUX_METHODS else set(BOUNDS)|{'scan_axis_values'}
            if wf.get('smartParent') and node['procedureId']=='sq_drag_half_scan':
                from adapters.science_v3_irb.half_scan import SCAN_FIELDS
                allowed.intersection_update(SCAN_FIELDS)
            elif wf.get('smartParent') and node['procedureId']=='sq_drag_irb':
                from adapters.science_v3_irb.plans import FIELDS, DEFAULTS
                allowed.intersection_update(FIELDS|set(DEFAULTS)|{'pulse_compatibility'})
            values = {key: value for key, value in values.items() if key in allowed}
            versions = {key: versions.get(key, 0) for key in values}
        return values, versions

    def _validate_plan(self, wf, node, parameters, versions, operation_id, *, joint_budget=False, rt=None):
        scoped = self if getattr(self, '_attempt_execution_authorization', None) else self.for_node(wf['id'], node['id'], rt)
        if scoped is not self:
            return scoped._validate_plan(wf, node, parameters, versions, operation_id, joint_budget=joint_budget, rt=rt)
        if not callable(getattr(self.adapter, 'build_plan', None)):
            if joint_budget and self._physical_adapter:
                raise APIError('INVALID_BUDGET', '物理执行器缺少可核查的采集计划')
            return
        request = {'runId': wf['id'], 'nodeId': node['id'], 'attemptId': 'parameter-validation',
                   'operationId': 'validate/' + operation_id, 'resourceId': node['resourceId'],
                   'procedureId': node['procedureId'], 'parameters': parameters, 'parameterVersions': versions,
                   'adapterId': self.adapter_id, 'adapterProfileHash': self.adapter_profile_hash,
                   'deadline': time.time() + self.profile.get('maximumRunSeconds', 3600)}
        if node['procedureId'] in SCIENCE_METHODS:
            request['configurationBinding'] = deepcopy(self.profile.get('configurationBinding', {}))
            request['explicitParameterKeys'] = sorted(node.get('parameterOverrides', {}))
        if node['procedureId'] in ('sq_rb', 'sq_allxy'):
            with (nullcontext(rt) if rt is not None else self.store.connect()) as reader:
                request['validationSnapshot'] = self._validation_snapshot(reader, wf, node, parameters, versions)
        try:
            with (nullcontext(rt) if rt is not None else self.store.connect()) as reader:
                if joint_budget and self._physical_adapter:
                    from .gate_calibration_context import require_current_gate
                    require_current_gate(self, reader, wf, node, parameters)
                    from .smart_rabi_window import check_plan as check_rabi_window
                    check_rabi_window(self, reader, wf, node, parameters, versions)
                self._science_request_dependencies(reader, wf, node, request)
            from .attempt_execution import attach_plan
            attach_plan(self, request)
            plan = self.adapter.build_plan(request)
            if joint_budget and self._physical_adapter:
                if node['procedureId'] == 'sq_spectroscopy':
                    with (nullcontext(rt) if rt is not None else self.store.connect()) as reader:
                        self._require_spectrum_drive_context(reader, wf, node, plan.get('parameters') or {})
                return self._selection_budget(wf, request, plan, rt=rt)
        except Exception as exc:
            if isinstance(exc, APIError) and exc.code == 'SPECTRUM_DRIVE_CONTEXT_CONFLICT':
                raise
            raise APIError(getattr(exc, 'code', 'INVALID_PLAN'), str(exc)) from None

    def _execute_node(self, workflow_id, node_id, *, diagnostic_branch_id=None):
        scoped = self.for_node(workflow_id, node_id)
        if scoped is not self:
            return scoped._execute_node(workflow_id, node_id, diagnostic_branch_id=diagnostic_branch_id)
        wf_before = self.get(workflow_id)
        if is_manual(wf_before):
            self._assert_manual_dispatch(wf_before, node_id)
        self._assert_adapter_binding(wf_before)
        try:
            supplemental = self._assert_supplemental_snapshot(wf_before)
        except (APIError, OSError, ValueError, TypeError) as exc:
            self._attention(workflow_id, 'supplemental_acceptance_mismatch', str(exc), node_id=node_id)
            return False
        node_before = self._node(wf_before, node_id)
        if wf_before.get('stabilityBinding'):
            from .stability import admit_t1
            if not admit_t1(self, wf_before, node_before):
                return False
        if node_before['procedureId'] == 'sq_rb' and diagnostic_branch_id is None:
            if not self._rb_prerequisites_current(workflow_id, node_id):
                return False
        with self.store.transaction() as rt:
            wf, attempt_id = self.get(workflow_id, rt), ident('attempt')
            node = self._node(wf, node_id)
            manual = is_manual(wf)
            if manual:
                self._assert_manual_dispatch(wf, node_id)
            if diagnostic_branch_id is not None:
                self._assert_rb_diagnostic_dispatch(rt, wf, node, diagnostic_branch_id)
            group = device_key(self.profile)
            if self._device_lease(rt):
                wf['status'], wf['engineState'] = 'attention', 'resource_busy'
                self.store.save(rt, wf, 'attention', {'message': '共享仪器仍占用或隔离中'})
                return False
            parameters, versions = self._parameters(rt, wf, node)
            marker = self._readout_revalidation(rt, wf, node, parameters, versions)
            parameters = self._readout_revalidation_parameters(node, parameters, marker)
            lookahead = None
            if self._physical_adapter:
                try:
                    lookahead = self._validate_plan(wf, node, parameters, versions, attempt_id,
                                                    joint_budget=True, rt=rt)
                except APIError as exc:
                    # Admission is before lease, effect, attempt count or result replacement.
                    wf.update(status='attention', currentNodeId=node_id,
                              engineState='budget_exhausted' if 'BUDGET' in exc.code else 'plan_rejected')
                    node.update(status='attention', engineState=wf['engineState'], detail=exc.message,
                                lastAdmissionError={'code': exc.code, 'message': exc.message, 'at': now()})
                    self.store.save(rt, wf, 'acquisition_admission_rejected',
                                    {'nodeId': node_id, 'errorCode': exc.code, 'message': exc.message})
                    return False
            token = ident('lease')
            if manual:
                wf['manualStep'].update(state='running', attemptId=attempt_id)
            rt.db.execute('INSERT INTO platform_leases VALUES(?,?,?,?,?)', (group, workflow_id, attempt_id, 'active', token))
            node['attempt'] += 1
            attempt = {'id': attempt_id, 'nodeId': node_id, 'number': node['attempt'], 'state': 'running', 'startedAt': now(),
                       'parameters': parameters, 'parameterVersions': versions, 'operationId': attempt_id + '/measure',
                       'mode': 'real', 'procedureId': node['procedureId']}
            request = {'runId': workflow_id, 'nodeId': node_id, 'attemptId': attempt_id,
                       'operationId': attempt['operationId'], 'resourceId': node['resourceId'], 'procedureId': node['procedureId'],
                       'parameters': parameters, 'parameterVersions': versions,
                       'adapterId': self.adapter_id, 'adapterProfileHash': self.adapter_profile_hash,
                       'deadline': time.time() + self.profile.get('maximumRunSeconds', 3600),
                       'outputDir': str(self.root / 'data' / 'runs' / workflow_id / attempt_id), 'leaseToken': token}
            from .attempt_execution import claim
            claim(self, rt, wf, node, attempt, request)
            from .smart_rabi_window import claim as claim_rabi_window
            claim_rabi_window(wf, node, attempt, request)
            if node['procedureId'] in SCIENCE_METHODS:
                request['configurationBinding'] = deepcopy(self.profile.get('configurationBinding', {}))
                request['explicitParameterKeys'] = sorted(node.get('parameterOverrides', {}))
            if diagnostic_branch_id is not None:
                wf['rbDiagnostic'].update(state='running', attemptId=attempt_id)
                branch = {k: wf['rbDiagnostic'][k] for k in ('id','policyVersion','commandOperationId',
                    'sourceNodeId','sourceAttemptId','sourceProofSha256','publication')}
                request['rbDiagnostic'] = deepcopy(branch)
                attempt['rbDiagnostic'] = deepcopy(branch)
            if lookahead is not None:
                request['budgetLookahead'] = deepcopy(lookahead)
                attempt['budgetLookahead'] = deepcopy(lookahead)
            if marker:
                request['readoutRevalidation'] = deepcopy(marker)
                attempt['readoutRevalidation'] = deepcopy(marker)
                if node_id == marker['optimizerNodeId']:
                    marker['state'] = 'active'
            request['validationSnapshot'] = self._validation_snapshot(rt, wf, node, parameters, versions)
            if supplemental and node['id'] in supplemental['applicableNodeIds']:
                request['supplementalAcceptance'] = {k: supplemental[k] for k in
                    ('policyVersion', 'policyHash', 'moduleSha256', 'sourceManifestSha256', 'baseGatesSha256')}
            self._science_request_dependencies(rt, wf, node, request)
            rt.db.execute('INSERT INTO platform_effects VALUES(?,?,?,?,?,NULL)',
                          (request['operationId'], workflow_id, attempt_id, 'pending', dumps(request)))
            self.store.attempt(rt, workflow_id, attempt)
            node['lastCompletedAttemptId'] = node.get('latestAttemptId')
            node.pop('result', None)
            node.pop('telemetry', None)
            # A prior refusal stays in its event/attempt; do not present it as
            # the ownership observation for this new acquisition attempt.
            node.pop('ownershipCheck', None)
            node.update(status='running', engineState='acquiring', latestAttemptId=attempt_id,
                        parameters=parameters, parameterVersions=versions, progress=0,
                        detail='正在采集本轮新数据')
            wf.update(status='running', engineState='acquiring', currentNodeId=node_id, iterations=wf['iterations'] + 1)
            if not wf.get('firstAcquisitionAt'):
                wf['firstAcquisitionAt'] = attempt['startedAt']
            self.store.save(rt, wf, 'acquisition_started', {'message': node['qubits'] + ' · ' + node['label'], 'attemptId': attempt_id})
        preliminary = verification = verify_request = None
        command_finalization_attempted=False
        try:
            result = self._call_adapter(request, token)
            if result is None:
                return False
            preliminary = evaluate(result, request['procedureId'], 'real', wf['gates'], independent=False,
                                   rule_version=wf['gatesVersion'])
            self._readout_revalidation_quality(request, preliminary)
            self._apply_supplemental_acceptance(wf, request, preliminary, 'selection')
            if diagnostic_branch_id is not None:
                self._rb_diagnostic_candidate_contract(preliminary, 'selection')
            candidate = self._validated_candidate(request['procedureId'], preliminary, 'selection')
            # Only start independent verification once all numerical gates are already satisfied.
            gate_reasons = [r for r in preliminary['quality']['reasons'] if r != '需要独立采集复测']
            independent = False
            verification = None
            if not gate_reasons and not self._cancel_requested(workflow_id):
                verify_request = deepcopy(request)
                verify_request['operationId'] = attempt_id + '/verify'
                if request['procedureId'] in SCIENCE_FLUX_METHODS:
                    from .flux_execution import verification_authorization
                    verification_authorization(self,verify_request,request['operationId'])
                # Each independent acquisition has its own operation time limit.
                verify_request['deadline'] = time.time() + self.profile.get('maximumRunSeconds', 3600)
                raw_candidate = deepcopy(result.get('candidateParameters', {}))
                for key, value in candidate.items():
                    verify_request['parameters'][key] = value
                verification_parameters = getattr(self.adapter, 'build_verification_parameters', None)
                if callable(verification_parameters):
                    verify_request['parameters'] = verification_parameters(request['procedureId'], verify_request['parameters'], candidate)
                with self.store.transaction() as rt:
                    current = self.get(workflow_id, rt)
                    if manual:
                        self._assert_manual_dispatch(current, node_id, attempt_id)
                    if diagnostic_branch_id is not None:
                        self._assert_rb_diagnostic_dispatch(rt, current, self._node(current, node_id), diagnostic_branch_id, attempt_id=attempt_id)
                    # The first acquisition is complete and registered. Publish it
                    # now, without implying that independent verification passed.
                    attempt['result'] = {'dataKind': 'real', 'partial': True, 'verificationPending': True,
                        'metrics': {}, 'artifacts': [],
                        'quality': {'status': 'unverified', 'reasons': ['首测已完成；独立复测尚未验收']},
                        'selectionResult': deepcopy(preliminary)}
                    self._node(current).update(engineState='verifying', detail='正在独立复测候选参数',
                        result=deepcopy(attempt['result']), mainProcedureComplete=False)
                    verify_request['validationSnapshot'] = self._validation_snapshot(rt, current, self._node(current), verify_request['parameters'], versions)
                    self._science_request_dependencies(rt, current, self._node(current), verify_request)
                    if self._physical_adapter:
                        # Candidate changes are now known. Check only verification's
                        # actual cost; selection has already consumed its reservation.
                        verify_request['verificationBudgetCheck'] = verify_admission(
                            current, self.adapter.build_plan(verify_request), request.get('budgetLookahead'))
                    self._science_request_dependencies(rt, current, self._node(current), verify_request)
                    rt.db.execute('INSERT INTO platform_effects VALUES(?,?,?,?,?,NULL)',
                                  (verify_request['operationId'], workflow_id, attempt_id, 'pending', dumps(verify_request)))
                    self.store.attempt(rt, workflow_id, attempt)
                    self.store.save(rt, current, 'verification_started', {'message': '开始新的独立采集验证候选参数'})
                verification = self._call_adapter(verify_request, token)
                if verification is None:
                    return False
                source_ids = {a['sha256'] for a in result.get('artifacts', []) if a['kind'] == 'raw'}
                verify_ids = {a['sha256'] for a in verification.get('artifacts', []) if a['kind'] == 'raw'}
                independent = bool(source_ids and verify_ids and source_ids.isdisjoint(verify_ids))
                result = evaluate(verification, request['procedureId'], 'real', wf['gates'], independent=independent,
                                  rule_version=wf['gatesVersion'])
                if request['procedureId'] in SCIENCE_FLUX_METHODS:
                    from .science_flux_quality import check_independent
                    cross_reasons=check_independent(preliminary,verification,request['procedureId'])
                    if cross_reasons:
                        result['quality'].update(status='failed',reasons=result['quality']['reasons']+cross_reasons)
                if request['procedureId']=='sq_drag_irb':
                    from .science_irb_quality import check_independent
                    cross_reasons=check_independent(preliminary,verification)
                    if cross_reasons:
                        result['quality'].update(status='failed',reasons=result['quality']['reasons']+cross_reasons)
                        result['diagnosticMetrics']={key:result['metrics'].pop(key) for key in ('gate_fidelity','clifford_fidelity') if key in result['metrics']}
                self._readout_revalidation_quality(verify_request, result)
                if preliminary.get('supplementalQuality'):
                    result['supplementalQuality'] = deepcopy(preliminary['supplementalQuality'])
                self._apply_supplemental_acceptance(wf, verify_request, result, 'verification')
                self._apply_supplemental_acceptance(wf, verify_request, result, 'cross', selection=(request, preliminary))
                if diagnostic_branch_id is not None:
                    self._rb_diagnostic_candidate_contract(result, 'verification')
                repeated_candidate = self._validated_candidate(request['procedureId'], result, 'verification')
                consistency = self._repeatability(candidate, repeated_candidate,
                                                  preliminary.get('parameters') or request['parameters']) if repeated_candidate is not None else []
                if consistency:
                    result['quality']['status'] = 'failed'
                    result['quality']['reasons'].extend(consistency)
                result['selectionResult'] = preliminary
                result['verificationCandidateParameters'] = deepcopy(verification.get('candidateParameters', {}))
                result['candidateParameters'] = candidate
                if candidate != raw_candidate:
                    result['candidateNormalization'] = {'requested': raw_candidate, 'applied': candidate,
                                                        'reason': '执行器脉冲策略及采样网格规范化', 'adapterId': self.adapter_id}
            else:
                result = preliminary
            from .flux_execution import finalize_lease
            command_finalization_attempted=True
            finalize_lease(self,request,token)
            with self.store.transaction() as rt:
                current = self.get(workflow_id, rt)
                current_node = self._node(current, node_id)
                if manual:
                    self._assert_manual_dispatch(current, node_id, attempt_id)
                if diagnostic_branch_id is not None:
                    self._assert_rb_diagnostic_dispatch(rt, current, current_node, diagnostic_branch_id, attempt_id=attempt_id, allow_cancel=True)
                    result['diagnosticScope'] = {**deepcopy(request['rbDiagnostic']),
                        'scope': 'rb_only_after_failed_cpmg', 'workflowComplete': False,
                        'sourceQualityStatus': 'failed', 'publication': 'disabled_diagnostic_only'}
                rebuild_target = None
                if result['quality']['status'] == 'passed':
                    context_reasons = self._calibration_context_reasons(rt, current, current_node, result)
                    if context_reasons:
                        result['quality']['status'] = 'failed'
                        result['quality']['reasons'].extend(context_reasons)
                if result.get('supplementalQuality') and result['quality']['status'] != 'passed':
                    # Already registered by _call_adapter. Preserve the original
                    # SHA metadata plus rejection receipt when a later integrity
                    # check fails; never replace the native file or its hash.
                    result['artifacts'] = deepcopy(result.get('artifacts', []))
                else:
                    result['artifacts'] = [self._artifact(rt, a) for a in result.get('artifacts', [])]
                attempt.update(state='verified' if result['quality']['status'] == 'passed' else 'attention', endedAt=now(), result=result,
                               verificationOperationId=attempt_id + '/verify' if verification else None)
                self.store.attempt(rt, workflow_id, attempt)
                passed = result['quality']['status'] == 'passed'
                if passed and manual:
                    attempt['state'] = 'awaiting_acceptance'
                    self.store.attempt(rt, workflow_id, attempt)
                current_node.update(result=result, progress=100, status='success' if passed else 'attention',
                                    engineState='verified' if passed else 'quality_attention', mainProcedureComplete=passed,
                                    detail='独立复测通过' if passed else '；'.join(result['quality']['reasons']))
                if manual:
                    current_node.update(status='attention', engineState='awaiting_acceptance' if passed else 'quality_attention',
                                        mainProcedureComplete=False)
                    current.update(status='attention', engineState=current_node['engineState'], approved=False)
                    current['manualStep'].update(state='finished', finishedAt=now(), resultStatus=result['quality']['status'])
                if diagnostic_branch_id is not None:
                    current_node['diagnosticScope'] = deepcopy(result['diagnosticScope'])
                    current_node['detail'] = ('RB诊断独立验收通过；CPMG仍未通过，不发布完整校准' if passed else
                                              'RB诊断未通过：' + '；'.join(result['quality']['reasons']))
                # Finish receipts are not claims that the physical RF output is proven OFF.
                rt.db.execute('DELETE FROM platform_leases WHERE workflow_id=? AND token=?', (workflow_id, token))
                if passed and not manual:
                    if diagnostic_branch_id is None:
                        rebuild_target = self._commit_candidate(rt, current, current_node, result.get('candidateParameters', {}), versions)
                    if diagnostic_branch_id is None and current_node['procedureId'] == 'sq_rb' and self._physical_adapter and callable(getattr(self.adapter, 'publish_calibration', None)):
                        snapshot = self._validation_snapshot(rt, current, current_node, parameters, versions)
                        snapshot['acceptedEvidence'].append({'procedureId': 'sq_rb', 'status': 'passed',
                            'selectionOperationId': attempt['operationId'], 'verificationOperationId': attempt['verificationOperationId'],
                            'ruleVersion': current['gatesVersion']})
                        calibration = self.adapter.publish_calibration(snapshot)
                        result['artifacts'].append(self._artifact(rt, calibration))
                        current_node['calibrationVersion'] = calibration['calibrationVersion']
                        attempt['result'] = result
                        self.store.attempt(rt, workflow_id, attempt)
                    previous = [json.loads(r[0]) for r in rt.db.execute('SELECT payload FROM platform_decisions WHERE workflow_id=? AND node_id=? ORDER BY rowid DESC',
                                                                       (workflow_id, node_id))]
                    prior_decision = next((d for d in previous if d.get('source') == 'model' and d.get('action') == 'retry'), None)
                    if prior_decision:
                        candidate_experience = self.experience.observe_verified(rt, current, current_node, attempt, prior_decision)
                        if candidate_experience:
                            current_node['experienceCandidateId'] = candidate_experience['id']
                current_marker = self._readout_revalidation(rt, current, current_node)
                if request.get('readoutRevalidation') and current_marker and node_id == current_marker['optimizerNodeId']:
                    current_marker.update(state=('active' if manual else 'completed') if passed else 'fixed_failed',
                                          lastFixedAttemptId=attempt_id)
                    if manual or current_marker.get('origin') == 'operator_withdrawal':
                        current_marker['validationStatus'] = ('awaiting_acceptance' if manual else 'verified') if passed else 'failed'
                    if passed and not manual:
                        current_marker['endedAt'] = now()
                current['progress'] = round(100 * sum(n['engineState'] == 'verified' for n in current['nodes']) / len(current['nodes']))
                from .smart_main_checkpoint import record as record_smart_main
                main_checkpointed = (not manual and diagnostic_branch_id is None
                    and record_smart_main(self, rt, current, node_id))
                self.store.save(rt, current, 'readout_revalidation_started' if rebuild_target else ('awaiting_acceptance' if manual else 'node_verified') if passed else 'quality_attention',
                                {'message': self._node(current)['detail'] if rebuild_target else current_node['label'] + '：' + current_node['detail'], 'attemptId': attempt_id})
            if self._cancel_requested(workflow_id):
                self._finish_cancel(workflow_id)
                return False
            if diagnostic_branch_id is not None:
                # One explicit permission ends here, on either scientific outcome.
                # It never enters normal approve/autopilot/publication scheduling.
                return False
            if manual:
                return False
            if main_checkpointed:
                # The durable queue owns the next transition. In particular a
                # failed result reaches _decide once through decision_queued.
                self.wake.set()
                return False
            if passed:
                if rebuild_target:
                    return current['status'] == 'queued'
                if current['policy'] == 'strict':
                    self._attention(workflow_id, 'awaiting_acceptance', '独立复测通过，等待确认后推进')
                    return False
                return True
            if self._yield_to_waiter(workflow_id, decision=True):
                return False
            return self._decide(workflow_id, node_id)
        except Exception as exc:
            ownership_refusal=exc if isinstance(exc,OwnershipRefusal) else None
            finalization_failed=isinstance(exc,APIError) and exc.code=='BIAS_LOCK_RECONCILIATION'
            if not command_finalization_attempted:
                try:
                    from .flux_execution import finalize_lease
                    finalize_lease(self,request,token)
                except Exception as release_exc:
                    finalization_failed=True
                    exc=APIError('BIAS_LOCK_RECONCILIATION',str(exc)+'；'+str(release_exc),409)
            with self.store.transaction() as rt:
                current = self.get(workflow_id, rt)
                if diagnostic_branch_id is not None and isinstance(exc, APIError) and exc.code.startswith('RB_DIAGNOSTIC_'):
                    diagnostic = current.get('rbDiagnostic') or {}
                    if diagnostic.get('id') == diagnostic_branch_id:
                        diagnostic.update(state='invalidated', errorCode=exc.code)
                stored_node = self._node(current, node_id)
                stored_result = stored_node.get('result') or {}
                if stored_node.get('latestAttemptId') == attempt_id and stored_result.get('verificationPending'):
                    # A failed final commit may roll back the database while the
                    # local attempt already holds a passed result. Use the durable
                    # unaccepted placeholder before clearing pending below.
                    attempt['result'] = deepcopy(stored_result)
                pending = finalization_failed or rt.db.execute("SELECT 1 FROM platform_effects WHERE attempt_id=? AND state IN ('pending','unknown')", (attempt_id,)).fetchone()
                state = 'needs_reconciliation' if pending else 'execution_failed'
                if not pending and isinstance(exc, APIError) and 'BUDGET' in exc.code:
                    state = 'budget_exhausted'
                if pending:
                    rt.db.execute("UPDATE platform_leases SET state='quarantined' WHERE token=?", (token,))
                else:
                    rt.db.execute('DELETE FROM platform_leases WHERE token=?', (token,))
                stopped = list(rt.db.execute("SELECT state,result FROM platform_effects WHERE attempt_id=? AND state IN ('cancelled','failed_after_shutdown')", (attempt_id,)))
                stopped_receipts = [json.loads(row['result']) for row in stopped]
                if stopped:
                    if not pending:
                        state = 'cancelled' if all(row['state'] == 'cancelled' for row in stopped) else 'failed_after_shutdown'
                    artifacts = {a['id']: a for row in stopped for a in json.loads(row['result']).get('partialArtifacts', [])}
                    attempt['result'] = self._partial_result(list(artifacts.values()), stopped_receipts)
                preserved_selection = bool(attempt.get('result', {}).pop('verificationPending', False))
                if preserved_selection:
                    attempt['result']['quality']['reasons'] = ['独立复测未完成验收；已完成的候选采集单独保留']
                if (verify_request is not None and verification is None and isinstance(preliminary, dict)
                        and preliminary.get('dataKind') == 'real' and not preliminary.get('partial')
                        and rt.db.execute("SELECT 1 FROM platform_effects WHERE operation_id=? AND state='completed'",
                                          (request['operationId'],)).fetchone()):
                    if not attempt.get('result'):
                        attempt['result'] = {'dataKind': 'real', 'partial': True, 'metrics': {}, 'artifacts': [],
                            'quality': {'status': 'unverified', 'reasons': ['独立复测尚未完成；已完成的候选采集单独保留']}}
                    attempt['result']['selectionResult'] = deepcopy(preliminary)
                    preserved_selection = True
                if verify_request is not None and verification is not None:
                    effect = rt.db.execute("SELECT * FROM platform_effects WHERE operation_id=? AND workflow_id=? AND attempt_id=? AND state='completed'",
                        (verify_request['operationId'], workflow_id, attempt_id)).fetchone()
                    if effect:
                        recovered = json.loads(effect['result'])
                        selection = self._completed_selection_for_reconciliation(rt, workflow_id, attempt, effect)
                        if (isinstance(recovered, dict) and recovered == verification and selection is not None
                                and recovered.get('dataKind') == 'real' and not recovered.get('partial')
                                and recovered.get('acquiredAt') and recovered.get('artifacts')):
                            recovered['quality'] = {'status': 'unverified',
                                'reasons': ['独立复测采集已完成，但验收或提交失败：' + str(exc)]}
                            recovered.pop('verificationPending', None)
                            recovered['selectionResult'] = selection
                            attempt['result'] = recovered
                            attempt['verificationOperationId'] = verify_request['operationId']
                            preserved_selection = True
                message = str(exc)
                if stopped and not pending:
                    summary = stopped_summary(stopped_receipts, selection_retained=bool(attempt.get('result', {}).get('selectionResult')))
                    if summary:
                        message = summary['message']
                        attempt['result']['executionSummary'] = summary
                        attempt['result']['quality']['reasons'] = [message]
                        if summary.get('reason') == 'connection_failed':
                            current['sharedDeviceFault'] = True
                attempt.update(state=state, endedAt=now(), error=str(exc))
                if ownership_refusal is not None:
                    attempt['ownershipCheck']=deepcopy(ownership_refusal.ownershipCheck)
                self.store.attempt(rt, workflow_id, attempt)
                node = self._node(current, node_id)
                node.update(status='attention', engineState=state, detail=message)
                if ownership_refusal is not None:
                    node['ownershipCheck']=deepcopy(ownership_refusal.ownershipCheck)
                if stopped or preserved_selection:
                    node['result'] = deepcopy(attempt['result'])
                current.update(status='attention', engineState=state)
                if manual and current.get('manualStep', {}).get('attemptId') == attempt_id:
                    current['manualStep'].update(state='finished', finishedAt=now(), resultStatus='unverified')
                self.store.save(rt, current, 'reconciliation_required' if pending else 'attention', {'message': message,
                    **({'ownershipCheck':ownership_refusal.ownershipCheck} if ownership_refusal is not None else {})})
                if device_fault_blocks(current):
                    self._pause_shared_queue(_rt=rt)
                if not pending and current.get('cancelRequested'):
                    self._finish_cancel_locked(rt, current)
            return False

    @staticmethod
    def _invalidate(wf, node_id, include_target=False):
        affected = {node_id}
        while True:
            expanded = affected | {n['id'] for n in wf['nodes'] if set(n['dependsOn']) & affected}
            if expanded == affected:
                break
            affected = expanded
        if not include_target:
            affected.discard(node_id)
        diagnostic = wf.get('rbDiagnostic') or {}
        if diagnostic and affected:
            diagnostic.update(state='invalidated', finishedAt=now(), resultStatus='unverified')
        for node in wf['nodes']:
            if node['id'] in affected:
                node.pop('humanAcceptedAttemptId', None)
                node.pop('humanAcceptedAt', None)
                for accepted_key in ('agentAcceptedAttemptId','agentAcceptedAt','agentAcceptedByParentId'):
                    node.pop(accepted_key, None)
                node['status'], node['engineState'], node['progress'], node['mainProcedureComplete'] = 'pending', 'stale', 0, False
                node['detail'] = '前置参数已变更，历史结果保留，等待重新测量'
                if node.get('result'):
                    node['result']['stale'] = True
        return sorted(affected)

    def _record_decision(self, rt, wf, node_id, decision, source):
        record = {**decision, 'id': ident('decision'), 'nodeId': node_id, 'createdAt': now(), 'source': source,
                  'attemptId': self._node(wf, node_id).get('latestAttemptId')}
        if decision.get('action') == 'backtrack' and decision.get('targetNodeId'):
            wf['edges'] = [edge for edge in wf['edges'] if not (edge.get('kind') == 'backtrack' and edge['from'] == node_id and edge['to'] == decision['targetNodeId'])]
            wf['edges'].append({'from': node_id, 'to': decision['targetNodeId'], 'kind': 'backtrack', 'decisionId': record['id']})
        self.store.decision(rt, wf['id'], record)
        return record
