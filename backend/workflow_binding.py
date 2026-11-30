"""Which adapter and profile one workflow or node executes against.

A binding copies the controller and swaps in the recorded profile, so an
existing exact profile is never silently replaced by version routing.
"""
from copy import copy, deepcopy
import json

from .common import APIError, checked_path, digest, file_hash, number
from .workspace import device_key


class WorkflowBinding:
    def for_workflow(self, workflow_id, rt=None):
        if getattr(self, '_execution_base', None) is not None:
            return self._execution_base.for_workflow(workflow_id, rt)
        if self._bound_workflow_id == workflow_id:
            return self
        wf = self.get(workflow_id, rt)
        binding = wf.get('configurationBinding')
        if not binding:
            from adapters.arclight import ArcLightAdapter
            # Keep an already exact current profile (including a deliberately
            # configured local snapshot); version routing must not replace it
            # merely because another file uses the same human-readable ID.
            if (type(self.adapter) is ArcLightAdapter and wf.get('mode') == 'real'
                    and wf.get('adapterId') == self.adapter_id
                    and wf.get('adapterProfileHash') == self.adapter_profile_hash
                    and self._adapter_fingerprint() == self.adapter_profile_hash):
                return self
            from adapters.arclight_dynamic import DynamicArcLightAdapter
            from adapters.science_v3_adapter import ScienceV3Adapter
            from adapters.science_v3_irb.adapter import ScienceIRBAdapter
            from adapters.science_flux_adapter import ScienceFluxAdapter
            from adapters.science_shape_repeat5.adapter import ScienceRepeat5Adapter
            if type(self.adapter) in (ArcLightAdapter, DynamicArcLightAdapter, ScienceV3Adapter, ScienceIRBAdapter, ScienceFluxAdapter, ScienceRepeat5Adapter):
                from .arclight_versions import profile_for_workflow
                profile = profile_for_workflow(self.adapter.root, wf)
                if profile is not None:
                    bound = copy(self)
                    bound.adapter = ArcLightAdapter(self.adapter.root, profile)
                    bound.profile = bound.adapter.profile
                    bound.adapter_id = profile['id']
                    bound.adapter_profile_hash = bound._adapter_fingerprint()
                    bound._ownership_cache = None
                    bound._bound_workflow_id = workflow_id
                    return bound
            return self
        bound = self.with_binding(binding)
        bound._bound_workflow_id = workflow_id
        return bound

    def for_node(self, workflow_id, node_id, rt=None, *, purpose='next', attempt=None):
        from .attempt_execution import for_node
        return for_node(self, workflow_id, node_id, rt, purpose=purpose, attempt=attempt)

    def for_attempt(self, workflow_id, attempt, rt=None):
        return self.for_node(workflow_id, attempt['nodeId'], rt, attempt=attempt) if attempt.get('executionBinding') else self.for_workflow(workflow_id, rt)

    def select_execution_version(self, workflow_id, node_id, payload):
        from .attempt_execution import select
        return select(self, workflow_id, node_id, payload)

    def with_binding(self, binding):
        from adapters.arclight_dynamic import DynamicArcLightAdapter
        bound = copy(self)
        adapter_class = DynamicArcLightAdapter
        if binding['profile'].get('scienceFluxPolicy'):
            from adapters.science_flux_adapter import ScienceFluxAdapter
            from adapters.science_flux.contracts import POLICY as FLUX_POLICY
            if binding['profile']['scienceFluxPolicy']!=FLUX_POLICY or binding['profile'].get('sciencePolicy') or binding['profile'].get('scienceIRBPolicy'):
                raise APIError('INVALID_ADAPTER_PROFILE','未知或混用的偏置执行策略')
            adapter_class=ScienceFluxAdapter
        elif binding['profile'].get('sciencePolicy'):
            from adapters.science_v3_adapter import ScienceV3Adapter
            from adapters.science_v3.plans import POLICY
            if binding['profile']['sciencePolicy'] != POLICY:
                raise APIError('INVALID_ADAPTER_PROFILE', '未知科学执行策略')
            adapter_class = ScienceV3Adapter
            if binding['profile'].get('scienceIRBPolicy'):
                from adapters.science_v3_irb.adapter import ScienceIRBAdapter
                from adapters.science_v3_irb.plans import POLICY as IRB_POLICY
                if binding['profile']['scienceIRBPolicy']!=IRB_POLICY:raise APIError('INVALID_ADAPTER_PROFILE','未知 IRB 执行策略')
                adapter_class=ScienceIRBAdapter
            if binding['profile'].get('scienceRepeat5Policy'):
                from adapters.science_shape_repeat5.adapter import ScienceRepeat5Adapter
                from adapters.science_shape_repeat5.plans import PROFILE_POLICY
                if binding['profile']['scienceRepeat5Policy']!=PROFILE_POLICY:raise APIError('INVALID_ADAPTER_PROFILE','未知五门来源策略')
                adapter_class=ScienceRepeat5Adapter
        bound.adapter = adapter_class(self.root, deepcopy(binding['profile']))
        bound.profile = bound.adapter.profile
        bound.adapter_id = bound.profile['id']
        bound._physical_adapter = True
        bound.adapter_profile_hash = bound._adapter_fingerprint()
        bound._ownership_cache = None
        bound.history = {**self.history, 'resources': deepcopy(binding['resources']), 'records': []}
        bound.records = []
        bound.catalog = copy(self.catalog)
        bound.catalog.history = lambda: deepcopy(bound.history)
        return bound

    def _observed_science_binding(self, source_workflow_id, resource_id, *, rt=None):
        """Freeze an actually measured resource without inventing a design identity."""
        if any(not isinstance(value,str) or not 1 <= len(value) <= 256 for value in (source_workflow_id,resource_id)):
            raise APIError('SCIENCE_SOURCE_SCOPE', '请选择唯一来源任务及实测资源编号', 409)
        if rt is None:
            with self.store.connect() as reader:
                return self._observed_science_binding(source_workflow_id, resource_id, rt=reader)
        source = self.get(source_workflow_id, rt)
        if source.get('mode') != 'real' or resource_id not in source.get('resourceIds', []):
            raise APIError('SCIENCE_SOURCE_SCOPE', '来源必须是同一实测资源的真机任务', 409)
        bound = self.for_workflow(source_workflow_id, rt)
        bound._assert_adapter_binding(source)
        from adapters.arclight import ArcLightAdapter
        from adapters.arclight_dynamic import DynamicArcLightAdapter
        from adapters.science_v3_adapter import ScienceV3Adapter, build_science_profile
        from adapters.arclight_configurable_runtime.routing import validate_route
        from adapters.science_v3_irb.adapter import ScienceIRBAdapter
        from adapters.science_flux_adapter import ScienceFluxAdapter
        from adapters.science_shape_repeat5.adapter import ScienceRepeat5Adapter
        if type(bound.adapter) not in (ArcLightAdapter, DynamicArcLightAdapter, ScienceV3Adapter, ScienceIRBAdapter,ScienceFluxAdapter,ScienceRepeat5Adapter):
            raise APIError('SCIENCE_SOURCE_SCOPE', '实测资源绑定只接受已审计的原生执行器', 409)
        if source.get('observedResourceBinding'):
            self._validate_observed_resource_binding(source, rt)
            binding = deepcopy(source['configurationBinding'])
            binding['resources'] = [item for item in binding['resources'] if item['id'] == resource_id]
            node = next(node for node in source['nodes'] if node['resourceId'] == resource_id)
            current, _ = bound._parameters(rt,source,{**node,'parameterOverrides':{}})
            binding['profile']['resources'][resource_id].update(current)
            binding['profile']['id'] = 'science-v3-observed-' + digest(binding['profile'])[:20]
            binding['digest'] = digest({key:value for key,value in binding.items() if key != 'digest'})
            return binding
        if source.get('chipVersionId') or source.get('deploymentVersionId'):
            raise APIError('SCIENCE_SOURCE_SCOPE', '已有发布配置的来源应选择对应芯片和接线版本', 409)
        preflight = bound.adapter.preflight()
        if not preflight.get('staticReady', preflight.get('ready', False)):
            raise APIError('SCIENCE_SOURCE_PREFLIGHT', '来源执行器静态校验失败', 409)
        rank = {'ro_optimize':3, 'ro_iq01':2, 'ro_resonator_survey':1}
        candidates = sorted((node for node in source['nodes'] if node['resourceId'] == resource_id
            and node['procedureId'] in rank and node['engineState'] == 'verified'
            and node.get('result',{}).get('quality',{}).get('status') == 'passed'
            and not node.get('result',{}).get('stale')), key=lambda node:rank[node['procedureId']], reverse=True)
        if not candidates:
            raise APIError('SCIENCE_RESOURCE_UNOBSERVED', '来源尚无当前已验收的真机读出指纹', 409)
        node = candidates[0]
        row = rt.db.execute('SELECT payload FROM platform_attempts WHERE workflow_id=? AND id=?',
            (source['id'],node.get('latestAttemptId'))).fetchone()
        attempt = json.loads(row[0]) if row else {}
        result = node['result']
        if (attempt.get('state') != 'verified' or attempt.get('result') != result or not attempt.get('verificationOperationId')
                or result.get('dataKind') != 'real' or result.get('partial')):
            raise APIError('SCIENCE_RESOURCE_UNOBSERVED', '实测资源指纹缺少当前独立验收记录', 409)
        raw = [item for item in result.get('artifacts',[]) if item.get('kind') == 'raw']
        if not raw:
            raise APIError('SCIENCE_RESOURCE_UNOBSERVED', '实测资源指纹没有原始采集文件', 409)
        for item in raw:
            path, metadata = self.artifact(item['id'])
            if not path.is_relative_to(self.root.resolve()) or metadata.get('sha256') != item.get('sha256'):
                raise APIError('SCIENCE_RESOURCE_UNOBSERVED', '实测资源指纹的原始文件不属于冻结来源', 409)
        snapshot = {key:deepcopy(value) for key,value in bound.profile.items() if key not in ('enabled','connectionConfirmedAt')}
        route = validate_route(snapshot.get('routingByResource',{}).get(resource_id,snapshot['instrument']))
        anchor = {'nodeId':node['id'], 'attemptId':attempt['id'], 'selectionOperationId':attempt['operationId'],
            'verificationOperationId':attempt['verificationOperationId'], 'resultSha256':digest(result),
            'readoutHz':result.get('candidateParameters',{}).get('readout_hz',result.get('parameters',{}).get('readout_hz')),
            'rawArtifacts':[{'id':item['id'],'sha256':item['sha256']} for item in raw]}
        if not number(anchor['readoutHz']):
            raise APIError('SCIENCE_RESOURCE_UNOBSERVED', '实测资源缺少已采集读出频率', 409)
        observed = {'schema':'qcal-observed-resource/1','kind':'observed_resource','resourceId':resource_id,
            'sourceWorkflowId':source['id'],'sourceAdapterId':source['adapterId'],
            'sourceAdapterProfileHash':source['adapterProfileHash'],'sourceProfileSnapshotSha256':digest(snapshot),
            'routeSha256':digest(route),'deviceKey':device_key(snapshot),'physicalDesignId':None,
            'identityClaim':'measured_resource_not_design_identity','readoutAnchor':anchor}
        observed['sha256'] = digest(observed)
        profile = build_science_profile(self.root, snapshot)
        profile['observedResourceBinding'] = deepcopy(observed)
        # Parameters are initialization only. Each selected scientific source is
        # independently authenticated at execution; this binding accepts none.
        current, _ = bound._parameters(rt, source, {**node,'parameterOverrides':{}})
        profile['resources'][resource_id].update(current)
        profile['id'] = 'science-v3-observed-' + digest({'binding':observed,'profile':profile})[:20]
        profile['enabled'] = False
        binding = {'resources':[{'id':resource_id,'label':resource_id,'identityStatus':'observed_resource',
            'physicalId':None,'identityLabel':'实测资源 '+resource_id+'／版图未确认'}],
            'profile':profile,'sourceProfile':snapshot,'observedResourceBinding':observed,
            'source':{'kind':'observed_resource','sourceWorkflowId':source['id'],'acceptedCalibration':False}}
        binding['digest'] = digest(binding)
        return binding

    def _validate_observed_resource_binding(self, wf, rt):
        observed = wf.get('observedResourceBinding')
        if not observed:
            return
        if (not isinstance(observed,dict) or observed.get('schema') != 'qcal-observed-resource/1'
                or observed.get('physicalDesignId') is not None
                or digest({key:value for key,value in observed.items() if key != 'sha256'}) != observed.get('sha256')):
            raise APIError('SCIENCE_RESOURCE_BINDING_CHANGED', '实测资源身份摘要不一致', 409)
        origin_workflow = self.get(observed.get('sourceWorkflowId'), rt)
        if origin_workflow.get('observedResourceBinding'):
            raise APIError('SCIENCE_RESOURCE_BINDING_CHANGED', '实测资源根来源不能形成继承循环', 409)
        from adapters.arclight import ArcLightAdapter
        snapshot = wf.get('configurationBinding',{}).get('sourceProfile',{})
        origin_controller = copy(self)
        origin_controller.adapter = ArcLightAdapter(self.root, snapshot)
        origin_controller.profile = origin_controller.adapter.profile
        origin_controller.adapter_id = snapshot.get('id')
        origin_controller.adapter_profile_hash = origin_controller._adapter_fingerprint()
        origin_controller._bound_workflow_id = None
        original = origin_controller._observed_science_binding(observed['sourceWorkflowId'], observed['resourceId'], rt=rt)
        if (original['observedResourceBinding'] != observed
                or wf.get('configurationBinding',{}).get('observedResourceBinding') != observed
                or wf.get('configurationBinding',{}).get('profile',{}).get('observedResourceBinding') != observed
                or digest(wf.get('configurationBinding',{}).get('sourceProfile',{})) != observed['sourceProfileSnapshotSha256']):
            raise APIError('SCIENCE_RESOURCE_BINDING_CHANGED', '来源、读出指纹或冻结设备路由已改变', 409)

    def _assert_adapter_binding(self, wf):
        if getattr(self, '_execution_base', None) is not None:
            from .attempt_execution import assert_binding
            return assert_binding(self, wf)
        if wf['mode'] == 'real' and (wf.get('adapterId') != self.adapter_id or wf.get('adapterProfileHash') != self.adapter_profile_hash
                                    or self._adapter_fingerprint() != self.adapter_profile_hash):
            raise APIError('ADAPTER_CHANGED', '任务绑定的执行器或配置已变化，请创建与当前配置绑定的新任务', 409)

    def _adapter_fingerprint(self):
        profile = {k: v for k, v in self.profile.items() if k not in ('enabled', 'connectionConfirmedAt')}
        identity = {'profile': profile}
        if self._physical_adapter and self.profile.get('sourceManifest'):
            root = checked_path(getattr(self.adapter, 'root', self.root))
            manifest = checked_path(root / self.profile['sourceManifest'], parent=root)
            if not manifest.is_file():
                raise APIError('ADAPTER_MANIFEST_MISSING', '执行器源码清单不存在，不能冻结当前任务')
            identity['sourceManifestSha256'] = file_hash(manifest)
        return digest(identity)

    def _register_imports(self):
        with self.store.transaction() as rt:
            registered = {}
            for record in self.records:
                for artifact in record.get('result', {}).get('artifacts', []):
                    self._artifact(rt, artifact, verify=False)
                    registered[artifact['id']] = artifact['sha256']
            # Some files (e.g. the original plot index) belong to the archive as
            # a whole, without an individual measurement record.
            for artifact in self.history.get('artifacts', []):
                if registered.get(artifact['id']) != artifact['sha256']:
                    self._artifact(rt, artifact, verify=False)
