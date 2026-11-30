"""Helpers used by the execution loop: adapter calls, snapshots, commits.

None of them decides whether to run; _execute_node owns that. They only
validate, dispatch one operation and project its receipt.
"""
from copy import deepcopy
import json

from .catalog import PARAMETERS, SCIENCE_METHODS
from .common import APIError, dumps, number
from .manual_steps import is_manual
from .ownership_diagnostics import OwnershipRefusal, record_rollback_refusal
from .result_archive import record_effect
from .stopped_receipts import stopped_summary
from . import shot_accounting, workflow_budget as task_budget
from .parameter_names import CALIBRATION_KEYS, PARAMETER_ALIASES


class ExecutionSupport:
    def _call_adapter(self, request, lease_token):
        def emit(event):
            with self.store.transaction() as rt:
                lease = rt.db.execute('SELECT token FROM platform_leases WHERE attempt_id=?', (request['attemptId'],)).fetchone()
                if not lease or lease[0] != lease_token:
                    raise APIError('LEASE_LOST', '设备执行租约不匹配')
                wf = self.get(request['runId'], rt)
                node = self._node(wf, request['nodeId'])
                previous = node.get('telemetry', {})
                if previous.get('controllerOperationId', previous.get('operationId')) != request['operationId']:
                    previous = {}
                    node['progress'] = 0
                # Bind the callback without changing an adapter's own event ID.
                event = {**event, 'controllerOperationId': request['operationId'],
                         'controllerAttemptId': request['attemptId']}
                progress = event.get('progress')
                if number(progress):
                    node['progress'] = max(0, min(99, progress))
                node['telemetry'] = {**previous, **event}
                self.store.save(rt, wf, 'worker_progress', {'nodeId': node['id'], 'message': str(event.get('message') or event.get('event') or '采集进度'), 'telemetry': event})
        try:
            if self._physical_adapter:
                if request.get('rabiWindowAuthorization'):
                    from .smart_rabi_window import validate_live as validate_rabi_window
                    with self.store.connect() as reader:
                        validate_rabi_window(self, reader, request)
                if request.get('executionBinding'):
                    from .attempt_execution import validate_request
                    with self.store.connect() as reader:
                        validate_request(self, reader, request, live=True)
                wf = self.get(request['runId'])
                self._assert_adapter_binding(wf)
                if not (wf.get('hardwareConfirmed') or self.profile.get('connectionConfirmedAt')):
                    raise APIError('HARDWARE_HANDOFF_REQUIRED', '本次任务尚未确认设备独占交接，未启动采集', 409)
                ownership = self.hardware_ownership(refresh=True)
                from .flux_execution import owns_verification_reservation
                if not ownership['verified'] or (ownership['owners'] and not owns_verification_reservation(self,request,ownership)):
                    raise OwnershipRefusal(wf, self._node(wf,request['nodeId']), ownership, 'dispatch')
                # This instance is scoped to an accepted, exclusive run. Do not
                # persist an enabled flag that silently arms future workflows.
                execution_adapter = self.adapter.with_execution_enabled()
                if getattr(execution_adapter, 'physical_hardware', None) is not True or execution_adapter.profile.get('enabled') is not True:
                    raise APIError('ADAPTER_CONTRACT_REQUIRED', '执行器未提供有效的任务作用域启用实例')
                expected = {k: v for k, v in self.profile.items() if k != 'enabled'}
                actual = {k: v for k, v in execution_adapter.profile.items() if k != 'enabled'}
                if actual != expected:
                    raise APIError('ADAPTER_SCOPE_CHANGED', '任务作用域启用不得更换设备配置')
            else:
                execution_adapter = self.adapter
            if hasattr(execution_adapter, 'build_plan'):
                if request['procedureId'] in SCIENCE_METHODS:
                    with self.store.connect() as reader:
                        current = self.get(request['runId'], reader)
                        self._science_request_dependencies(reader, current, self._node(current, request['nodeId']), request)
                estimate = execution_adapter.build_plan(request).get('estimated_total_shots')
                if type(estimate) is not int or estimate <= 0:
                    raise APIError('INVALID_BUDGET', '执行器没有提供可核查的采集预算')
                with self.store.transaction() as rt:
                    wf = self.get(request['runId'], rt)
                    if request.get('rbDiagnostic'):
                        self._assert_rb_diagnostic_dispatch(rt, wf, self._node(wf, request['nodeId']),
                            request['rbDiagnostic']['id'], attempt_id=request['attemptId'])
                    remaining = task_budget.remaining(wf, 'maxTotalShots', wf.get('reservedShots', 0))
                    if remaining is not None and estimate > remaining:
                        raise APIError('TOTAL_SHOTS_BUDGET', '本任务累计采集预算不足，未下发本次采集')
                    if task_budget.only_accounting(wf):
                        shot_accounting.reserve(rt.db,wf['id'],request['operationId'],estimate)
                    wf['reservedShots'] = wf.get('reservedShots', 0) + estimate
                    self.store.save(rt, wf, 'budget_reserved', {'message': f'本次预留 {estimate} shots；未知执行不返还预算',
                                                             'operationId': request['operationId'], 'shots': estimate})
            result = execution_adapter.execute(request, emit, lambda: self._cancel_requested(request['runId']))
        except Exception as exc:
            if isinstance(exc,APIError) and exc.code=='SHOT_RESERVATION_EXISTS':
                raise  # The original invocation owns its receipt and device lease.
            if isinstance(exc,OwnershipRefusal):
                # Keep the observed refusal even if later reconciliation itself
                # fails; this event does not acknowledge or release any effect.
                with self.store.transaction() as rt:
                    record_rollback_refusal(rt,exc)
            receipt = self.adapter.reconcile(request['operationId'])
            with self.store.transaction() as rt:
                status = receipt.get('status')
                if status in ('not_started', 'rejected', 'failed_before_start'):
                    rt.db.execute("UPDATE platform_effects SET state='not_started',result=? WHERE operation_id=?", (dumps(receipt), request['operationId']))
                elif status in ('cancelled', 'failed_after_shutdown') and receipt.get('shutdownConfirmed') is True:
                    receipt['partialArtifacts'] = [self._artifact(rt, artifact) for artifact in receipt.get('partialArtifacts', [])]
                    rt.db.execute('UPDATE platform_effects SET state=?,result=? WHERE operation_id=?', (status, dumps(receipt), request['operationId']))
                    record_effect(rt.db, request['operationId'], self.root)
                else:
                    rt.db.execute("UPDATE platform_effects SET state='unknown',result=? WHERE operation_id=?", (dumps(receipt), request['operationId']))
            raise
        with self.store.transaction() as rt:
            result['artifacts'] = [self._artifact(rt, a) for a in result.get('artifacts', [])]
            rt.db.execute("UPDATE platform_effects SET state='completed',result=? WHERE operation_id=?", (dumps(result), request['operationId']))
            record_effect(rt.db, request['operationId'], self.root)
            rt._event(request['runId'], 'effect_completed', {'operationId': request['operationId'], 'attemptId': request['attemptId']})
        return result

    def _validation_snapshot(self, rt, wf, node, parameters, versions):
        accepted = []
        keys = self.adapter.validation_parameter_keys() if callable(getattr(self.adapter, 'validation_parameter_keys', None)) else CALIBRATION_KEYS
        for prior in wf['nodes']:
            if prior['resourceId'] != node['resourceId'] or prior['engineState'] != 'verified':
                continue
            if prior['procedureId'] not in ('sq_rabi_amplitude', 'sq_rabi_time', 'ro_iq01', 'ro_optimize'):
                continue
            row = rt.db.execute('SELECT payload FROM platform_attempts WHERE id=?', (prior.get('latestAttemptId'),)).fetchone()
            if not row:
                continue
            attempt = json.loads(row[0])
            if not attempt.get('verificationOperationId') or attempt.get('result', {}).get('quality', {}).get('status') != 'passed':
                continue
            # A later calibration may change the working point without deleting
            # an earlier successful diagnostic. Only current independently
            # verified evidence belongs in a downstream calibration snapshot.
            result = attempt['result']
            actual = result.get('parameters', {})
            if result.get('stale') or any(k not in actual or k not in parameters or not self._same_parameter(actual[k], parameters[k]) for k in keys):
                continue
            accepted.append({'procedureId': prior['procedureId'], 'status': 'passed',
                             'selectionOperationId': attempt['operationId'], 'verificationOperationId': attempt['verificationOperationId'],
                             'ruleVersion': wf['gatesVersion']})
        return {'version': 1, 'runId': wf['id'], 'resourceId': node['resourceId'], 'parameters': parameters,
                'parameterVersions': versions, 'acceptedEvidence': accepted}

    def _calibration_context_reasons(self, rt, wf, node, result):
        if not self._physical_adapter:
            return []
        if node['procedureId'] in SCIENCE_METHODS:
            # V3 has optional shape/transition fields and generated sampling
            # defaults. Compare against the actual frozen operation plans rather
            # than requiring every possible schema field in committed calibration.
            try:
                rows = list(rt.db.execute('SELECT operation_id,state,request FROM platform_effects WHERE workflow_id=? AND attempt_id=?',
                    (wf['id'], node.get('latestAttemptId'))))
                effects = {row['operation_id'].rsplit('/',1)[-1]:row for row in rows}
                if any(stage not in effects or effects[stage]['state'] != 'completed' for stage in ('measure','verify')):
                    return ['科学验收缺少已完成的首测及独立复测执行记录']
                measure = json.loads(effects['measure']['request'])
                verification = json.loads(effects['verify']['request'])
                current, versions = self._parameters(rt, wf, node)
                if (current != measure['parameters'] or any(versions.get(key,0) != version
                        for key, version in measure.get('parameterVersions',{}).items())):
                    return ['科学采集后参数或版本已改变，必须重新采集']
                self._science_request_dependencies(rt, wf, node, verification)
                expected = self.adapter.build_plan(verification)['parameters']
                if result.get('parameters') != expected:
                    return ['科学采集参数与冻结的独立复测计划不一致']
                return []
            except Exception as exc:
                return ['科学来源或冻结采集上下文未通过重新核验：' + str(exc)]
        keys = self.adapter.validation_parameter_keys() if callable(getattr(self.adapter, 'validation_parameter_keys', None)) else CALIBRATION_KEYS
        actual = result.get('parameters')
        actual = actual if isinstance(actual, dict) else {}
        committed, _ = self._parameters(rt, wf, {**node, 'parameterOverrides': {}})
        missing = [k for k in keys if k not in actual or k not in committed]
        if missing:
            return ['实际采集回执缺少完整校准上下文，不能验收：' + ', '.join(missing)]
        changed = self._nonoutput_context_changes(node, actual, committed, keys)
        if changed:
            detail = ', '.join(f'{k}: {committed[k]} → {actual[k]}' for k in changed)
            return ['本轮实测工作点与已提交校准不同，当前方法不能提交这些上下文参数；请回到相应上游校准验证：' + detail]
        return []

    def _nonoutput_context_changes(self, node, actual, committed, keys):
        outputs = {PARAMETER_ALIASES.get(k, k) for k in PARAMETERS.get(node['procedureId'], ([], []))[1]}
        return [key for key in keys if key not in outputs and not self._same_parameter(actual[key], committed[key])]

    def _spectrum_drive_conflicts(self, rt, wf, node, planned):
        if not self._physical_adapter or wf.get('mode') != 'real' or node['procedureId'] != 'sq_spectroscopy':
            return {}
        committed, versions = self._parameters(rt, wf, {**node, 'parameterOverrides': {}})
        validated = self.adapter.validation_parameter_keys() if callable(getattr(self.adapter,'validation_parameter_keys',None)) else CALIBRATION_KEYS
        # A profile default (version zero) does not attest an accepted pi amplitude.
        keys = [k for k in ('drive_amp','half_pi_amp') if versions.get(k,0)>0 and k in validated and k in planned and k in committed]
        return {k:(committed[k],planned[k]) for k in self._nonoutput_context_changes(node, planned, committed, keys)}

    def _require_spectrum_drive_context(self, rt, wf, node, planned):
        conflicts = self._spectrum_drive_conflicts(rt, wf, node, planned)
        if conflicts:
            labels = {'drive_amp':'驱动幅度', 'half_pi_amp':'半门幅度'}
            message = '；'.join(f'{labels[k]}（{k}）已提交 {current!s}，拟下发 {proposed!s}' for k,(current,proposed) in conflicts.items())
            raise APIError('SPECTRUM_DRIVE_CONTEXT_CONFLICT', message+'。请在本步参数中恢复继承已提交幅度。', 409)

    def _commit_candidate(self, rt, wf, node, candidate, versions):
        prefix = wf['id'] + ':' + node['resourceId'] + ':'
        changed = []
        changed_readout = []
        baseline, _ = self._parameters(rt, wf, {**node, 'parameterOverrides': {}})
        allowed = {PARAMETER_ALIASES.get(k, k) for k in PARAMETERS.get(node['procedureId'], ([], []))[1]}
        if node['procedureId']=='sq_drag_half_scan':
            from adapters.science_v3_irb.beta import candidate_key
            allowed={candidate_key(node.get('result',{}).get('parameters',node.get('parameters',{})))}
        for key, value in candidate.items():
            key = PARAMETER_ALIASES.get(key, key)
            if key not in allowed or not number(value):
                continue
            row = rt.db.execute('SELECT revision,value FROM parameters WHERE name=?', (prefix + key,)).fetchone()
            version = row['revision'] if row else 0
            if version != versions.get(key, 0):
                raise APIError('STALE_REVISION', '候选基准已变化，不能提交')
            if row and json.loads(row['value']) == value:
                continue
            previous = json.loads(row['value']) if row else baseline.get(key)
            if key in ('readout_hz', 'readout_amp') and not self._same_parameter(previous, value):
                changed_readout.append(key)
            rt.db.execute('INSERT OR REPLACE INTO parameters VALUES(?,?,?)', (prefix + key, dumps(value), version + 1))
            node['parameterVersions'][key] = version + 1
            changed.append(prefix + key)
        if changed:
            rt._invalidate(changed, exclude=wf['id'] + '/' + node['id'])
            affected = self._invalidate(wf, node['id'], include_target=False)
            self._readout_revalidation(rt, wf, node)
            rebuild_target = None
            if node['procedureId'] == 'ro_optimize' and changed_readout:
                rebuild_target = self._start_readout_revalidation(rt, wf, node)
                affected = list(dict.fromkeys(affected + [n['id'] for n in wf['nodes'] if n['resourceId'] == node['resourceId'] and n['engineState'] == 'stale']))
            self._record_decision(rt, wf, node['id'], {'action': 'commit', 'reason': '独立复测通过后提交候选版本',
                'evidenceIds': [a['id'] for a in node['result']['artifacts']], 'parameterChanges': candidate,
                'invalidatedNodes': affected}, 'rule')
            return rebuild_target

    def _rb_prerequisites_current(self, workflow_id, node_id):
        if not self._physical_adapter:
            return True
        keys = self.adapter.validation_parameter_keys() if callable(getattr(self.adapter, 'validation_parameter_keys', None)) else CALIBRATION_KEYS
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            node = self._node(wf, node_id)
            parameters, versions = self._parameters(rt, wf, node)
            for procedures, fallback in ((('sq_rabi_amplitude', 'sq_rabi_time'), 's03_rabi_amplitude'), (('ro_iq01',), 's04_readout_fidelity')):
                candidates = [n for n in wf['nodes'] if n['resourceId'] == node['resourceId'] and n['procedureId'] in procedures]
                matched = False
                for prior in candidates:
                    actual = prior.get('result', {}).get('parameters', {})
                    mismatch = [k for k in keys if k not in actual or k not in parameters or not self._same_parameter(actual[k], parameters[k])]
                    if prior['engineState'] == 'verified' and not mismatch:
                        matched = True
                        break
                if not matched:
                    prior = self._node(wf, node['resourceId'] + ':' + fallback)
                    actual = prior.get('result', {}).get('parameters', {})
                    mismatch = [k for k in keys if k not in actual or k not in parameters or not self._same_parameter(actual[k], parameters[k])]
                    if is_manual(wf):
                        wf.update(status='attention', engineState='prerequisites_missing')
                        node.update(status='attention', engineState='prerequisites_missing',
                                    detail='RB 前置校准与当前工作点不一致；请明确回退并复测：' + prior['label'])
                        self.store.save(rt, wf, 'attention', {'message': node['detail']})
                        return False
                    affected = self._invalidate(wf, prior['id'], include_target=True)
                    wf['status'], wf['engineState'], wf['currentNodeId'] = 'queued', 'backtrack_queued', prior['id']
                    self._record_decision(rt, wf, node_id, {'action': 'backtrack', 'reason': 'RB 前置校准与当前工作点不同，需要在当前参数下重新验证：' + ','.join(mismatch),
                                                         'evidenceIds': [], 'ruleId': 'field.readout_change', 'targetNodeId': prior['id'], 'invalidatedNodes': affected}, 'rule')
                    self.store.save(rt, wf, 'backtrack', {'message': 'RB 前置检查返回 ' + prior['label']})
                    return False
        return True

    @staticmethod
    def _partial_result(artifacts, receipts=(), *, selection_retained=False):
        summary = stopped_summary(receipts, selection_retained=selection_retained)
        return {'dataKind': 'real', 'partial': True, 'metrics': {}, 'artifacts': artifacts,
                **({'executionSummary': summary} if summary else {}),
                'quality': {'status': 'unverified', 'reasons': [summary['message'] if summary else '采集已停止，测量数据与独立验证结果尚待核查']}}

    @staticmethod
    def _completed_selection_for_reconciliation(rt, workflow_id, attempt, effect):
        """Retain only the registered, complete first acquisition of this attempt."""
        attempt_id = attempt.get('id')
        if (not isinstance(attempt_id, str) or effect['attempt_id'] != attempt_id
                or effect['workflow_id'] != workflow_id or effect['operation_id'] != attempt_id + '/verify'
                or attempt.get('operationId') != attempt_id + '/measure'):
            return None
        selection = (attempt.get('result') or {}).get('selectionResult')
        if (not isinstance(selection, dict) or selection.get('dataKind') != 'real'
                or selection.get('partial') or 'selectionResult' in selection
                or selection.get('quality', {}).get('status') != 'unverified'):
            return None
        row = rt.db.execute("SELECT result FROM platform_effects WHERE operation_id=? AND workflow_id=? AND attempt_id=? AND state='completed'",
            (attempt['operationId'], workflow_id, attempt_id)).fetchone()
        if not row:
            return None
        try:
            source = json.loads(row[0])
        except (ValueError, TypeError):
            return None
        if (not isinstance(source, dict) or source.get('dataKind') != 'real' or source.get('partial')
                or not source.get('acquiredAt') or not source.get('artifacts')
                or any(selection.get(key) != source.get(key) for key in
                       ('acquiredAt', 'parameters', 'metrics', 'series', 'artifacts'))):
            return None
        return deepcopy(selection)
