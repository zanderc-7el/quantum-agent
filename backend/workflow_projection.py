"""Read a workflow back: recovery, timers, node lookup and API views.

Every method here is read-only against the ledger except _recover_interrupted,
which reconciles a run interrupted by a previous process.
"""
from copy import deepcopy
import json
import time
from datetime import datetime, timezone

from .common import APIError, digest, number
from .catalog import SCIENCE_METHODS
from .manual_steps import is_manual
from .patch_points import now
from . import shot_accounting

TERMINAL = {'completed', 'failed', 'aborted'}

class WorkflowProjection:
    def _recover_interrupted(self):
        with self.store.transaction() as rt:
            for wf in self.store.workflows(rt):
                # Older manual handovers cleared the workflow wait but left its
                # selected node waiting forever. Repair only an already-confirmed,
                # idle handover; never reopen a permit or clear unknown effects.
                if (is_manual(wf) and wf.get('hardwareConfirmed') and wf['status']=='paused'
                        and wf['engineState']=='manual_ready' and not wf.get('cancelRequested')
                        and not self._has_lease(rt,wf['id'])
                        and not rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')",(wf['id'],)).fetchone()
                        and not any(n['engineState'] in ('needs_reconciliation','unknown','acquiring','verifying') for n in wf['nodes'])
                        and self._clear_confirmed_hardware_wait(wf)):
                    self.store.save(rt,wf,'manual_handover_repaired',{'message':'已同步接线确认状态；仍需明确提交本步测量'})
                manual = wf.get('manualStep') or {}
                if manual.get('state') in ('queued', 'running'):
                    manual.update(state='interrupted', finishedAt=now())
                    if wf['status'] == 'queued':
                        wf.update(status='paused', engineState='manual_ready')
                    self.store.save(rt, wf, 'manual_step_interrupted', {'message': '服务重启：逐步许可已关闭，未自动重发'})
                diagnostic = wf.get('rbDiagnostic') or {}
                if diagnostic.get('state') in ('queued', 'running'):
                    diagnostic.update(state='interrupted', finishedAt=now(), resultStatus='unverified')
                    wf['workflowComplete'] = False
                    if wf['status'] == 'queued':
                        wf.update(status='paused', engineState='paused')
                        self.store.save(rt, wf, 'rb_diagnostic_interrupted', {'message': '服务重启：单次诊断许可已关闭，未自动重发'})
                        continue
                    if wf['status'] != 'running':
                        # Preflight/ownership/reconciliation may have put the
                        # run in attention while its one-shot permit was open.
                        # Persist closure without clearing existing quarantine.
                        self.store.save(rt, wf, 'rb_diagnostic_interrupted', {'message': '服务重启：关闭未结束的单次诊断许可，保留原停机及隔离状态'})
                        continue
                from .smart_main_checkpoint import recover as recover_smart_main
                main_recovery = recover_smart_main(self, rt, wf)
                if main_recovery in ('valid', 'restored'):
                    if main_recovery == 'restored':
                        self.store.save(rt, wf, 'smart_main_checkpoint_recovered',
                            {'message': '完整采集回执已保存；恢复下一步规划，未重发已完成采集'})
                    continue
                if main_recovery == 'unsafe':
                    # Reuse the normal quarantine below, including a queued
                    # checkpoint whose receipts became unresolved or changed.
                    wf['status'] = 'running'
                if wf['status'] != 'running':
                    continue
                if wf.get('smartRun', {}).get('schema') == 'q11-full-same-gate/1':
                    from .smart_science import recover_parent
                    if recover_parent(self, rt, wf):
                        continue
                if wf['mode'] == 'replay':
                    wf['status'], wf['engineState'] = 'paused', 'replay_interrupted'
                else:
                    wf['status'], wf['engineState'] = 'attention', 'needs_reconciliation'
                    rt.db.execute("UPDATE platform_leases SET state='quarantined' WHERE workflow_id=?", (wf['id'],))
                    rt.db.execute("UPDATE platform_effects SET state='unknown' WHERE workflow_id=? AND state='pending'", (wf['id'],))
                self.store.save(rt, wf, 'reconciliation_required', {'message': '服务重启：保留执行记录，未自动重发仪器命令'})

    def get(self, workflow_id, rt=None):
        if rt is None:
            with self.store.connect() as conn:
                return self.get(workflow_id, conn)
        wf = self.store.get(rt, workflow_id)
        if wf is None:
            raise APIError('NOT_FOUND', '任务不存在', 404)
        return self._with_timing(rt, wf)

    def list(self):
        with self.store.connect() as rt:
            return [self._with_timing(rt, wf) for wf in self.store.workflows(rt)]

    def snapshot(self):
        """Read the event cursor and timing-enriched workflows without writes."""
        with self.store.lock, self.store.connect() as rt:
            seq = rt.db.execute('SELECT coalesce(max(seq),0) FROM events').fetchone()[0]
            return {'version': 1, 'seq': seq,
                    'workflows': [self._with_timing(rt, wf) for wf in self.store.workflows(rt)]}

    def present_workflows(self, workflows):
        from .receipt_presentation import read_receipts, workflow_view
        from .flux_execution import present_start_requirements
        with self.store.connect() as rt:
            return [present_start_requirements(workflow_view(shot_accounting.view(rt.db,wf), [json.loads(row[0]) for row in rt.db.execute(
                'SELECT payload FROM platform_attempts WHERE workflow_id=?', (wf['id'],))],
                read_receipts(rt.db, wf['id'])),wf.get('configurationBinding',{}).get('profile',self.profile)) if isinstance(wf, dict) and isinstance(wf.get('id'), str)
                and isinstance(wf.get('nodes'), list) else deepcopy(wf) for wf in workflows]

    def present_detail(self, workflow_id, detail):
        from .receipt_presentation import read_receipts, detail_view
        with self.store.connect() as rt:
            return detail_view(workflow_id, detail, read_receipts(rt.db, workflow_id))

    @staticmethod
    def _timestamp(value):
        if not isinstance(value, str):
            return None
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return parsed if parsed.tzinfo is not None else None
        except ValueError:
            return None

    def _with_timing(self, rt, wf):
        # Legacy records are enriched in memory only. Task creation is never
        # used as a substitute for a real acquisition attempt's start.
        start = wf.get('firstAcquisitionAt') if wf.get('mode') == 'real' else None
        if self._timestamp(start) is None:
            starts = []
            if wf.get('mode') == 'real':
                for row in rt.db.execute('SELECT payload FROM platform_attempts WHERE workflow_id=?', (wf['id'],)):
                    attempt = json.loads(row[0])
                    value = attempt.get('startedAt')
                    if attempt.get('mode') == 'real' and self._timestamp(value) is not None:
                        starts.append(value)
            start = min(starts, key=self._timestamp) if starts else None
        finish = wf.get('finishedAt') if wf.get('status') in TERMINAL else None
        if wf.get('status') in TERMINAL and self._timestamp(finish) is None:
            # Prefer the immutable terminal event for legacy tasks; updatedAt
            # is a stable fallback when an older event ledger is unavailable.
            for row in rt.db.execute("SELECT event,at,payload FROM events WHERE run_id=? AND event IN ('completed','aborted','model_decision') ORDER BY seq DESC", (wf['id'],)):
                if row['event'] == 'model_decision' and json.loads(row['payload']).get('action') != 'stop':
                    continue
                finish = datetime.fromtimestamp(row['at'], timezone.utc).isoformat()
                break
            if self._timestamp(finish) is None:
                finish = wf.get('updatedAt') if self._timestamp(wf.get('updatedAt')) is not None else None
        wf['firstAcquisitionAt'], wf['finishedAt'] = start, finish
        end = self._timestamp(finish) if wf.get('status') in TERMINAL else self._timestamp(now())
        wf['elapsed'] = max(0.0, (end - self._timestamp(start)).total_seconds()) if start and end else 0
        return wf

    @staticmethod
    def _finish_timing(wf):
        if wf.get('status') in TERMINAL and not wf.get('finishedAt'):
            wf['finishedAt'] = now()

    def _node(self, wf, node_id=None):
        node_id = node_id or wf.get('currentNodeId')
        node = next((n for n in wf['nodes'] if n['id'] == node_id), None)
        if node is None:
            raise APIError('NODE_NOT_FOUND', '任务中不存在该节点', 404)
        return node

    def detail(self, workflow_id, node_id):
        scoped = self.for_node(workflow_id, node_id, purpose='view')
        if scoped is not self:
            return scoped.detail(workflow_id, node_id)
        wf = self.get(workflow_id)
        node = self._node(wf, node_id)
        attempts, decisions = self.store.detail(workflow_id, node_id)
        with self.store.connect() as rt:
            parameters, versions = self._parameters(rt, wf, node)
            resolved = {'status': 'unavailable', 'source': 'adapter.build_plan',
                        'reason': '当前执行器没有只读执行计划'}
            if wf['mode'] == 'real' and callable(getattr(self.adapter, 'build_plan', None)):
                try:
                    self._assert_adapter_binding(wf)
                    request = {'runId': wf['id'], 'nodeId': node_id, 'attemptId': 'detail-preview',
                        'operationId': 'detail-preview/' + digest({'workflowId':wf['id'],'nodeId':node_id,'revision':wf['revision']}),
                        'resourceId': node['resourceId'], 'procedureId': node['procedureId'],
                        'parameters': deepcopy(parameters), 'parameterVersions': versions,
                        'adapterId':self.adapter_id, 'adapterProfileHash':self.adapter_profile_hash,
                        'deadline':time.time() + self.profile.get('maximumRunSeconds',3600)}
                    if node['procedureId'] in ('sq_rb','sq_allxy'):
                        request['validationSnapshot'] = self._validation_snapshot(rt, wf, node, parameters, versions)
                    if node['procedureId'] in SCIENCE_METHODS:
                        request['configurationBinding'] = deepcopy(self.profile.get('configurationBinding', {}))
                        request['explicitParameterKeys'] = sorted(node.get('parameterOverrides', {}))
                        self._science_request_dependencies(rt, wf, node, request)
                    from .attempt_execution import attach_plan
                    attach_plan(self, request)
                    plan = self.adapter.build_plan(request)
                    if not isinstance(plan.get('parameters'), dict):
                        raise APIError('INVALID_PLAN', '执行计划未返回解析后的参数')
                    self._require_spectrum_drive_context(rt, wf, node, plan['parameters'])
                    resolved = {'status':'ready', 'source':'adapter.build_plan',
                        'parameters':deepcopy(plan['parameters']), 'estimatedTotalShots':plan.get('estimated_total_shots'),
                        'totalRows':plan.get('totalRows'), 'adapterProfileHash':self.adapter_profile_hash,
                        'scope':'当前参数的只读采集计划；不是历史实际执行参数或运行许可'}
                except Exception as exc:
                    resolved.update(code=getattr(exc,'code','INVALID_PLAN'), reason=str(exc))
        defaults = {key: value for key, value in resolved.get('parameters', {}).items() if key not in parameters}
        from .attempt_execution import summary
        return {'node': node, 'attempts': attempts, 'decisions': decisions, 'rules': node['rules'],
                'attemptExecutionVersion':summary(self,wf,node),
                'executionVersionOptions':([{'id':'rabi16-v1','label':'幅度 Rabi · 每点 16 块'}]
                    if wf.get('adapterId')=='arclight-private-f8-q11-v3' and wf.get('policy')=='strict'
                    and node.get('procedureId')=='sq_rabi_amplitude' and not wf.get('configurationBinding') else []),
                'parameters': parameters, 'parameterBounds': self._parameter_schema(node['procedureId']),
                'parameterVersions':versions,'workflowRevision':wf['revision'],
                'resolvedExecutionPlan':resolved, 'executionDefaults':defaults, 'executionDefaultsSource':'adapter.build_plan'}

    def pulse_preview(self, workflow_id, node_id, payload):
        """Read-only draft planning: no command, reservation, effect or acceptance."""
        scoped = self.for_node(workflow_id, node_id, purpose='view')
        if scoped is not self:
            return scoped.pulse_preview(workflow_id, node_id, payload)
        from .manual_pulse_preview import METHODS, summarize, unavailable
        if not isinstance(payload, dict) or set(payload)-{'expectedRevision','parameters','scanIndices'}:
            raise APIError('BAD_PARAMETERS','预览只接受当前参数草稿与扫描点')
        with self.store.connect() as rt:
            wf=self.get(workflow_id,rt);node=self._node(wf,node_id)
            if type(payload.get('expectedRevision')) is not int or payload['expectedRevision']!=wf['revision']:
                raise APIError('STALE_REVISION','任务版本已更新，请读取当前配置后预览',409)
            changes=payload.get('parameters',{})
            if not isinstance(changes,dict) or len(changes)>128:raise APIError('BAD_PARAMETERS','预览参数无效')
            self._assert_adapter_binding(wf)
            parameters,versions=self._parameters(rt,wf,node);schema=self._parameter_schema(node['procedureId'])
            for key,value in changes.items():self._validate_parameter(key,value,schema)
            normalized=self._normalize_changes(node['procedureId'],deepcopy(changes),parameters) if changes else {}
            for key,value in normalized.items():self._validate_parameter(key,value,schema)
            merged={**parameters,**normalized}
            # The mutation-path helper may persist an invalidation decision.
            # Preview only checks the same frozen marker and never calls it.
            marker=deepcopy(wf.get('readoutRevalidations',{}).get(node['resourceId']))
            if marker and marker['state'] in ('active','fixed_failed'):
                baseline,baseline_versions=self._parameters(rt,wf,{**node,'parameterOverrides':{}})
                if any(not self._same_parameter(value,baseline.get(k)) or marker['parameterVersions'][k]!=baseline_versions.get(k,0)
                       for k,value in marker['values'].items()):
                    raise APIError('PULSE_PREVIEW_REFERENCE_CHANGED','读出工作点或来源版本已改变；预览不修改核验状态',409)
            else:marker=None
            merged=self._readout_revalidation_parameters(node,merged,marker)
            context={'schema':'manual-pulse-preview/1','workflowId':workflow_id,'nodeId':node_id,
                'resourceId':node.get('resourceId'),'workflowRevision':wf['revision'],'parameterVersions':versions,
                'requestedChanges':deepcopy(changes),'normalizedChanges':normalized,
                'dispatched':False,'hardwareConnected':False,'scope':'当前版本参数草稿；不是执行许可或历史实际结果'}
            if wf['mode']!='real' or node['procedureId'] not in METHODS or not callable(getattr(self.adapter,'build_plan',None)):
                return {**context,**unavailable('此方法的完整原生时序尚未覆盖，未绘制替代模型。')}
            operation='pulse-preview/'+digest({'workflowId':workflow_id,'nodeId':node_id,'parameters':merged})
            request={'runId':workflow_id,'nodeId':node_id,'attemptId':'pulse-preview','operationId':operation,
                'resourceId':node['resourceId'],'procedureId':node['procedureId'],'parameters':merged,
                'parameterVersions':versions,'adapterId':self.adapter_id,'adapterProfileHash':self.adapter_profile_hash,
                'deadline':time.time()+self.profile.get('maximumRunSeconds',3600)}
            from .attempt_execution import attach_plan
            attach_plan(self, request)
            try:plan=self.adapter.build_plan(request)
            except Exception as exc:raise APIError(getattr(exc,'code','INVALID_PLAN'),str(exc)) from None
            self._require_spectrum_drive_context(rt, wf, node, plan.get('parameters') or {})
            return {**context,'effectiveParameters':deepcopy(plan.get('parameters',{})),
                'planSha256':digest(plan),**summarize(plan,payload.get('scanIndices'))}
