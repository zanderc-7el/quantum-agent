"""Science request dependencies and the joint selection/verification budget.

Admission here never acquires: it only refuses a request whose prerequisites
or joint capacity cannot be shown from persisted state.
"""
from contextlib import nullcontext
from copy import deepcopy

from .acquisition_budget import selection_lookahead, verification_probe
from .catalog import SCIENCE_FLUX_METHODS, SCIENCE_IRB_METHODS, SCIENCE_METHODS
from .common import APIError, digest, dumps
from .quality import science_rules


class ScienceAdmission:
    def _science_request_dependencies(self, rt, wf, node, request):
        """Resolve immutable source IDs afresh, never accepting a client proof."""
        if node['procedureId'] not in SCIENCE_METHODS:
            return
        if wf.get('smartParent'):
            from .smart_science import validate_target
            validate_target(self, rt, wf, request['parameters'])
        if not (self.profile.get('sciencePolicy') or self.profile.get('scienceFluxPolicy')):
            raise APIError('SCIENCE_PROFILE_REQUIRED', '科学实验需要独立执行配置', 409)
        if wf.get('gatesVersion') != science_rules(self.profile)[0] or wf.get('gatesSha256') != digest(wf.get('gates', {})):
            raise APIError('SCIENCE_GATES_CHANGED', '冻结科学验收规则已改变', 409)
        if wf.get('observedResourceBinding'):
            self._validate_observed_resource_binding(wf, rt)
            request['observedResourceBinding'] = deepcopy(wf['observedResourceBinding'])
        if node['procedureId'] in SCIENCE_FLUX_METHODS:
            from .flux_binding import validate_bias_binding
            if wf.get('configurationBinding',{}).get('biasDeploymentBinding'):
                validate_bias_binding(self.workspace.chips,wf,self.profile)
            from .flux_execution import request_authorization
            request_authorization(self,rt,wf,node,request)
        from .science_dependencies import ScienceDependencyResolver, MAX_REQUEST_BYTES
        scope = {'workflowId': wf['id'], 'resourceId': node['resourceId']}
        scope.update({key: wf[key] for key in ('chipVersionId', 'deploymentVersionId') if wf.get(key)})
        if node['procedureId']=='sq_flux_point_recheck':
            from .flux_points import resolve_point
            point=resolve_point(self,rt,node.get('workingPointId'),resource_id=node['resourceId'],scope=scope)
            previous_point=request.get('fluxPointEvidence')
            if previous_point is not None and previous_point!=point:
                raise APIError('FLUX_POINT_CHANGED','工作点来源已偏离本次操作冻结证明',409)
            if {'role':'flux_scan','recordId':point['recordId']} not in node.get('scienceReferences',[]):
                raise APIError('FLUX_POINT_EVIDENCE','工作点与选择的偏置扫描来源不一致',409)
            request['fluxPointEvidence']=point
        resolver = ScienceDependencyResolver(self)
        previous = request.pop('scienceDependencies', None)
        proof = resolver.resolve(rt, kind='measurement', scope=scope,
            refs=deepcopy(node.get('scienceReferences', [])), inputs={}, use='execution', consumer=request)
        if previous is not None and previous.get('closureSha256') != proof['closureSha256']:
            raise APIError('SCIENCE_DEPENDENCY_CHANGED', '前置来源已偏离本次操作冻结证明', 409)
        request['scienceDependencies'] = proof
        request_bytes = len(dumps(request).encode('utf-8'))
        if request_bytes > MAX_REQUEST_BYTES:
            raise APIError('SCIENCE_REQUEST_LIMIT',
                f'冻结执行请求为 {request_bytes} 字节，超过 {MAX_REQUEST_BYTES} 字节的证据容量；未创建采集许可或下发仪器。', 413)

    def _selection_budget(self, wf, request, plan, *, rt=None):
        """Plan-only lookahead; actual per-operation reservation remains in _call_adapter."""
        adapter_type = type(self.adapter)
        if request['procedureId'] in SCIENCE_METHODS:
            from adapters.science_v3_adapter import ScienceV3Adapter
            from adapters.science_v3.plans import VERIFY
            from adapters.science_shape_repeat5.adapter import ScienceRepeat5Adapter
            if request['procedureId'] in SCIENCE_FLUX_METHODS:
                from adapters.science_flux_adapter import ScienceFluxAdapter
                from adapters.science_flux.contracts import policy_for
                expected=policy_for(self.profile.get('biasRoutes',{}).get(request['resourceId']))
                if type(self.adapter) is not ScienceFluxAdapter or plan.get('adapter')!='science-flux' or plan.get('policy')!=expected:
                    raise APIError('VERIFICATION_BUDGET_UNKNOWN','偏置复测容量只接受已审计执行器与冻结线路策略')
                parameters=self.adapter.build_verification_parameters(request['procedureId'],deepcopy(plan['parameters']),{})
                basis='science_flux_same_bias_axes_full_fresh_acquisition_and_'+('declared_end_command' if expected.endswith('_v2') else 'restore')
            elif request['procedureId'] in SCIENCE_IRB_METHODS:
                from adapters.science_v3_irb.adapter import ScienceIRBAdapter
                from adapters.science_v3_irb.beta import policy_for, candidate_key
                expected=policy_for(request['procedureId'],plan['parameters'])
                if (type(self.adapter),plan.get('adapter')) not in ((ScienceIRBAdapter,'science-v3-irb'),(ScienceRepeat5Adapter,'science-repeat5')) or plan.get('policy')!=expected:
                    raise APIError('VERIFICATION_BUDGET_UNKNOWN','X/2 科学复测只接受已审计执行器及对应方法策略')
                candidate={}
                if request['procedureId']=='sq_drag_half_scan':
                    axis=plan['parameters']['scan_axis_values'];candidate={candidate_key(plan['parameters']):(axis[0]+axis[-1])/2}
                parameters=self.adapter.build_verification_parameters(request['procedureId'],deepcopy(plan['parameters']),candidate)
                basis='science_irb_full_fresh_seed_campaign' if request['procedureId']=='sq_drag_irb' else 'science_half_drag_same_scan_plus_frozen_candidate_rows'
            else:
                if (type(self.adapter),plan.get('adapter')) not in ((ScienceV3Adapter,'science-v3'),(ScienceRepeat5Adapter,'science-repeat5')):
                    raise APIError('VERIFICATION_BUDGET_UNKNOWN', '科学复测容量只接受已核验的执行器实现')
                parameters = deepcopy(plan['parameters'])
                key = 'shape_pi_amp' if request['procedureId']=='sq_shape_rabi_amplitude_repeat5' else VERIFY.get(request['procedureId'])
                if key:
                    axis = parameters['scan_axis_values']
                    parameters['verify_' + key] = (axis[0] + axis[-1]) / 2
                basis = 'science_v3_same_scan_plus_frozen_candidate_rows'
        else:
            implementation_id = adapter_type.__module__ + '.' + adapter_type.__qualname__
            profile_id = self.profile.get('id')
            from adapters.arclight_dynamic import DynamicArcLightAdapter, RUNTIME as DYNAMIC_RUNTIME
            if type(self.adapter) is DynamicArcLightAdapter:
                # This exact subclass changes only resource routing around the
                # inherited ArcLight sampling/verification builders. Authenticate
                # that frozen binding before reusing the audited count semantics.
                binding = self.profile.get('configurationBinding', {})
                if (self.profile.get('runtimeRoot') != DYNAMIC_RUNTIME
                        or self.profile.get('runner') != DYNAMIC_RUNTIME + '/platform_worker.py'
                        or self.profile.get('sourceManifest') != DYNAMIC_RUNTIME + '/source_manifest.json'
                        or not all(binding.get(key) for key in ('chipVersionId','deploymentVersionId','chipHash','deploymentHash'))
                        or plan.get('configurationBinding') != binding
                        or plan.get('routing') != self.adapter._routing(request['resourceId'])):
                    raise APIError('VERIFICATION_BUDGET_UNKNOWN', '动态配置未满足已核验采样容量语义')
                implementation_id, profile_id = 'adapters.arclight.ArcLightAdapter', 'arclight-private-f8-q11-v2'
            parameters, basis = verification_probe(
                implementation_id=implementation_id, profile_id=profile_id, procedure_id=request['procedureId'],
                request_parameters=request['parameters'], selection_plan=plan)
        probe = deepcopy(request)
        probe['parameters'] = parameters
        probe['operationId'] = 'budget-verify/' + digest(request['operationId'])
        probe.pop('biasCommandAuthorization',None)
        if request['procedureId'] in SCIENCE_FLUX_METHODS:
            from adapters.science_flux.contracts import command_authorization,is_commanded
            route=self.profile.get('biasRoutes',{}).get(request['resourceId'],{})
            if is_commanded(route):probe['biasCommandAuthorization']=command_authorization(route,probe['operationId'],stage='plan_only')
        if request['procedureId'] in SCIENCE_METHODS:
            with (nullcontext(rt) if rt is not None else self.store.connect()) as reader:
                self._science_request_dependencies(reader, wf, self._node(wf, request['nodeId']), probe)
        from .attempt_execution import attach_plan
        attach_plan(self, probe)
        verification_plan = self.adapter.build_plan(probe)
        return selection_lookahead(wf, plan, verification_plan, basis=basis)
