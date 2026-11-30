"""The controller: one project root, one store, one worker thread.

The class is assembled from mixins; each file below owns one slice and can be
read on its own:

    backend/manual_steps.py          manual single-step permits
    backend/parameter_policy.py      parameter schema / bounds / normalization
    backend/platform_surface.py      health, ownership, account, reports, archive
    backend/rb_diagnostic_surface.py one-shot RB diagnostic permit
    backend/supplemental_acceptance.py explicit supplemental quality layer
    backend/readout_revalidation.py  fixed readout working point
    backend/model_context.py         read-only context for a model decision
    backend/chat_surface.py          assistant chat over registered evidence
    backend/workflow_editing.py      set_parameters / set_policy
    backend/stability_recovery.py    bounded spectral retry in a stability round
    backend/science_admission.py     science dependencies and joint budget
    backend/execution_support.py     adapter calls, snapshots, commits
    backend/workflow_binding.py      which adapter/profile a workflow runs on
    backend/workflow_queue.py        queue order, shared device, attention
    backend/workflow_lifecycle.py    run / complete / cancel / artifact
    backend/workflow_projection.py   get / list / detail / timers / recovery
    backend/workflow_commands.py     create / action / withdraw / set_budget
    backend/execution_loop.py        the run loop and _execute_node
    backend/model_decision.py        _brain / _decide

What stays here: construction, the adapter allowlist, the detached science
profile, science_catalog and artifact download, plus the names the test suite
patches on this module (see the patch anchors below).
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import threading

# --- Patch anchors -----------------------------------------------------------
# The test suite patches these *module attributes of backend.controller*:
#   backend.controller.now / evaluate / resolve_sources / calculate_diagnostics
#   backend.controller.time.time / urllib.request.build_opener
#   backend.controller.detached_science_profile
# Code that moved to other modules resolves those names through
# backend.patch_points, which looks them up here at call time. They must stay
# importable from this module even though nothing here uses them directly.
import time
import urllib.error
import urllib.parse
import urllib.request

from .capture_diagnostics import calculate_diagnostics, resolve_sources
from .common import APIError, ROOT, checked_path, digest, file_hash, now
from .quality import evaluate
# --- End patch anchors -------------------------------------------------------

from .catalog import Catalog, SCIENCE_IRB_METHODS
from .evidence_paths import evidence_path
from .experience import ExperienceLedger
from .result_archive import ResultArchive
from .store import Store
from .manual_steps import ManualSteps
from .parameter_policy import ParameterPolicy
from .platform_surface import PlatformSurface
from .rb_diagnostic_surface import RbDiagnosticSurface
from .supplemental_acceptance import SupplementalAcceptance
from .readout_revalidation import ReadoutRevalidation
from .model_context import ModelContext
from .chat_surface import ChatSurface
from .workflow_editing import WorkflowEditing
from .stability_recovery import StabilityRecovery
from .science_admission import ScienceAdmission
from .execution_support import ExecutionSupport
from .workflow_binding import WorkflowBinding
from .workflow_queue import WorkflowQueue
from .workflow_lifecycle import WorkflowLifecycle
from .workflow_projection import WorkflowProjection
from .workflow_commands import WorkflowCommands
from .execution_loop import ExecutionLoop
from .model_decision import ModelDecision

TERMINAL = {'completed', 'failed', 'aborted'}
DEFAULT_ADAPTER = 'arclight-native-cy8'


def detached_science_profile(root,base,name):
    profile=deepcopy(base)
    if profile.get('scienceFluxBaseLocks'):
        profile['hardwareLocks']=profile.pop('scienceFluxBaseLocks')
    for key in ('sciencePolicy','scienceIRBPolicy','scienceFluxPolicy','scienceRepeat5Policy'):profile.pop(key,None)
    if name=='science-shape-repeat5':
        from adapters.science_shape_repeat5.adapter import build_repeat5_profile
        return build_repeat5_profile(root,profile)
    if name=='science-flux':
        from adapters.science_flux_adapter import build_flux_profile
        return build_flux_profile(root,profile)
    if name=='science-v3-irb':
        from adapters.science_v3_irb.adapter import build_irb_profile
        return build_irb_profile(root,profile)
    if name=='science-v3':
        from adapters.science_v3_adapter import build_science_profile
        return build_science_profile(root,profile)
    raise APIError('UNKNOWN_ADAPTER','未知科学执行配置')


def configured_adapter(root):
    """Load one explicitly allowlisted adapter without importing instrument code."""
    root = checked_path(root)
    local = root / 'config' / 'runtime.local.json'
    settings = json.loads(local.read_text(encoding='utf-8-sig')) if local.is_file() else {}
    selected = settings.get('adapter', DEFAULT_ADAPTER)
    profiles = {'arclight-native-cy8': 'adapters/arclight_profile.json', 'f8-native-cy8': 'adapters/f8_bundled_profile.json',
                'arclight-native-cy8-site': 'config/arclight-site.local.json',
                'science-v3': 'config/science-v3.local.json','science-v3-irb':'config/science-v3-irb.local.json',
                'science-flux':'config/science-flux.local.json','science-shape-repeat5':'config/science-shape-repeat5.local.json'}
    if not isinstance(selected, str) or selected not in profiles:
        raise APIError('UNKNOWN_ADAPTER', '运行配置必须选择 arclight-native-cy8、f8-native-cy8 或 science-v3')
    profile_value = settings.get('profile', profiles[selected])
    if selected == 'f8-native-cy8' and 'profile' not in settings and (root / 'config' / 'f8.local.json').is_file():
        profile_value = 'config/f8.local.json'
    if not isinstance(profile_value, str):
        raise APIError('INVALID_ADAPTER_PROFILE', '执行器 profile 必须是项目内文件路径')
    profile = checked_path(root / profile_value, parent=root)
    if not profile.is_file():
        raise APIError('ADAPTER_PROFILE_MISSING', '执行器配置尚未准备完成：' + profile.name, 503)
    if selected == 'arclight-native-cy8-site':
        from adapters.arclight import ArcLightAdapter
        from adapters.arclight_site_v3.profile import site_profile, SITE_SETTINGS
        if profile != checked_path(root / SITE_SETTINGS, parent=root):
            raise APIError('INVALID_ADAPTER_PROFILE', '异址机台配置请使用 ' + SITE_SETTINGS)
        return ArcLightAdapter(root, site_profile(root))
    if selected == 'arclight-native-cy8':
        from adapters.arclight import ArcLightAdapter
        frozen_path = root / 'adapters/arclight_profile_v3.json'
        if profile != frozen_path and frozen_path.is_file():
            candidate = json.loads(profile.read_text(encoding='utf-8-sig'))
            if (candidate.get('id') == 'arclight-private-f8-q11-v3'
                    and candidate != json.loads(frozen_path.read_text(encoding='utf-8-sig'))):
                raise APIError('INVALID_ADAPTER_PROFILE', '本机 Python 或共享锁路径变更，请选择 arclight-native-cy8-site 配置')
        return ArcLightAdapter(root, profile)
    if selected=='science-flux':
        from adapters.science_flux_adapter import ScienceFluxAdapter
        from adapters.science_flux.contracts import POLICY
        value=json.loads(profile.read_text(encoding='utf-8-sig'))
        if value.get('scienceFluxPolicy')!=POLICY or value.get('enabled') is not False or value.get('sciencePolicy') or value.get('scienceIRBPolicy'):
            raise APIError('INVALID_ADAPTER_PROFILE','偏置执行须显式选择独立且默认禁用的配置')
        return ScienceFluxAdapter(root,value)
    if selected in ('science-v3','science-v3-irb','science-shape-repeat5'):
        from adapters.science_v3_adapter import ScienceV3Adapter
        from adapters.science_v3.plans import POLICY
        value = json.loads(profile.read_text(encoding='utf-8-sig'))
        if value.get('sciencePolicy') != POLICY or value.get('enabled') is not False:
            raise APIError('INVALID_ADAPTER_PROFILE', 'Science v3 必须显式选择独立且默认禁用的配置')
        if selected=='science-shape-repeat5':
            from adapters.science_shape_repeat5.adapter import ScienceRepeat5Adapter
            from adapters.science_shape_repeat5.plans import PROFILE_POLICY
            if value.get('scienceRepeat5Policy')!=PROFILE_POLICY:raise APIError('INVALID_ADAPTER_PROFILE','五门 Rabi 来源策略未声明')
            return ScienceRepeat5Adapter(root,value)
        if value.get('scienceRepeat5Policy'):raise APIError('INVALID_ADAPTER_PROFILE','五门来源策略须显式选择新执行配置')
        if selected=='science-v3-irb':
            from adapters.science_v3_irb.adapter import ScienceIRBAdapter
            from adapters.science_v3_irb.plans import POLICY as IRB_POLICY
            if value.get('scienceIRBPolicy')!=IRB_POLICY:raise APIError('INVALID_ADAPTER_PROFILE','IRB 独立策略未声明')
            return ScienceIRBAdapter(root,value)
        if value.get('scienceIRBPolicy'):raise APIError('INVALID_ADAPTER_PROFILE','IRB 配置必须显式选择对应执行器')
        return ScienceV3Adapter(root, value)
    from adapters.bundled_f8 import BundledF8Adapter
    return BundledF8Adapter(root, profile)

class Controller(ManualSteps, ParameterPolicy, PlatformSurface, RbDiagnosticSurface,
                 SupplementalAcceptance, ReadoutRevalidation, ModelContext, ChatSurface,
                 WorkflowEditing, StabilityRecovery, ScienceAdmission, ExecutionSupport,
                 WorkflowBinding, WorkflowQueue, WorkflowLifecycle,
                 WorkflowProjection, WorkflowCommands, ExecutionLoop, ModelDecision):
    def __init__(self, root=ROOT, *, adapter=None, db_path=None, start_worker=True, brain_url='http://127.0.0.1:8766'):
        self.root = Path(root)
        self.store = Store(db_path or self.root / 'data' / 'platform.sqlite', root=self.root)
        self.archive = ResultArchive(self.store, self.root)
        self.catalog = Catalog(self.root)
        self.brain_url = brain_url
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.worker = None
        if adapter is None:
            adapter = configured_adapter(self.root)
        self.adapter = adapter
        self.profile = getattr(adapter, 'profile', {})
        self._physical_adapter = getattr(adapter, 'physical_hardware', None) is True
        if not self._physical_adapter and getattr(adapter, 'test_adapter', None) is not True:
            raise APIError('ADAPTER_CONTRACT_REQUIRED', '执行器必须明确声明物理设备或测试替身，不能默认绕过设备独占')
        required = ['capabilities', 'preflight', 'execute', 'reconcile']
        if self._physical_adapter:
            required += ['with_execution_enabled', 'hardware_ownership', 'build_plan']
        if any(not callable(getattr(adapter, method, None)) for method in required):
            raise APIError('ADAPTER_CONTRACT_REQUIRED', '执行器缺少必需的独占、执行或回执接口')
        self.adapter_id = self.profile.get('id') or ('explicit-test-adapter' if not self._physical_adapter else None)
        if not self.adapter_id:
            raise APIError('ADAPTER_ID_REQUIRED', '物理执行器必须有稳定的配置编号')
        self.adapter_profile_hash = self._adapter_fingerprint()
        self._ownership_cache = None
        self.experience = ExperienceLedger(parameter_bounds=self._bounds(), root=self.root)
        with self.store.transaction() as rt:
            self.experience.ensure_schema(rt)
        self.history = self.catalog.history()
        self.records = self.history['records']
        self._bound_workflow_id = None
        self._workspace_service = None
        self._stability_service = None
        self._stability_error = None
        self._report_exports_service = None
        self._report_exports_lock = threading.RLock()
        self._register_imports()
        self._recover_interrupted()
        # Initialize recovery before the one controller worker can dispatch.
        from .stability import StabilityService
        self._stability_service = StabilityService(self)
        if start_worker:
            self.worker = threading.Thread(target=self._loop, name='qcal-experiment-owner', daemon=True)
            self.worker.start()

    def close(self):
        self.stop_event.set()
        self.wake.set()
        if self.worker:
            self.worker.join(timeout=25)
        if self._report_exports_service is not None:
            self._report_exports_service.shutdown()

    @property
    def report_exports(self):
        with self._report_exports_lock:
            if self._report_exports_service is None:
                from .report_exports import ReportExportService
                self._report_exports_service = ReportExportService(self)
            return self._report_exports_service

    @property
    def workspace(self):
        with self.store.lock:
            if self._workspace_service is None:
                from .workspace import Workspace
                self._workspace_service = Workspace(self)
            return self._workspace_service

    @property
    def stability(self):
        return self._stability_service


    def science_catalog(self, *, chip_version_id=None, deployment_version_id=None, resource_id, source_workflow_id=None, execution_profile="science-v3", bias_deployment_version_id=None):
        """Read-only capability view for an explicitly selected detached profile."""
        if execution_profile not in ('science-v3','science-v3-irb','science-flux','science-shape-repeat5'):raise APIError('UNKNOWN_ADAPTER','未知科学执行配置')
        if source_workflow_id and (chip_version_id or deployment_version_id):
            raise APIError('SCIENCE_CONFIGURATION_AMBIGUOUS', '实测来源与已发布配置只能选择一种', 409)
        if not source_workflow_id and any(not isinstance(value, str) or not value for value in
               (chip_version_id, deployment_version_id, resource_id)):
            raise APIError('SCIENCE_CONFIGURATION_REQUIRED', '请选择已发布芯片、接线版本及单个比特', 409)
        if source_workflow_id:
            binding = self._observed_science_binding(source_workflow_id, resource_id)
        else:
            binding = deepcopy(self.workspace.chips.resolve_binding(chip_version_id, deployment_version_id, [resource_id]))
        if bias_deployment_version_id:
            if execution_profile!='science-flux' or not source_workflow_id:raise APIError('BIAS_DEPLOYMENT_SCOPE','独立偏置接线仅用于实测资源的偏置任务',409)
            from .flux_binding import published_bias_binding
            binding=published_bias_binding(self.workspace.chips,binding,bias_deployment_version_id,resource_id)
        if execution_profile=='science-flux':
            from .flux_binding import scope_flux_binding
            binding=scope_flux_binding(binding,resource_id)
        binding['profile']=detached_science_profile(self.root,binding['profile'],execution_profile)
        binding['digest'] = digest({key: value for key, value in binding.items() if key != 'digest'})
        bound = self.with_binding(binding)
        preflight = bound.adapter.preflight()
        capabilities = deepcopy(bound.adapter.capabilities())
        if not preflight.get('staticReady'):
            for procedure in capabilities['procedures'].values():
                procedure.update(available=False, status='static_preflight_failed', reason=preflight.get('reason'))
        result = bound.catalog.describe(capabilities, bound._bounds())
        from .science_dependencies import ROLES as SCIENCE_SOURCE_METHODS, execution_roles
        for method in result['manualMethods']:
            method['executionProfile'] = execution_profile
            method['parameterBounds'] = bound._parameter_schema(method['procedureId'])
            method['scienceSourceMethods'] = {role: sorted(SCIENCE_SOURCE_METHODS.get(role, ()))
                                              for role in method.get('scienceSourceRoles', [])}
            defaults = getattr(bound.adapter, 'parameter_defaults', None)
            if callable(defaults):
                method['parameterDefaults'] = defaults(method['procedureId'])
            if method['procedureId'] in SCIENCE_IRB_METHODS:
                method['scienceSourceRolesByMode'] = {mode: sorted(execution_roles(method['procedureId'], {'drag_mode':mode}))
                    for mode in ('normalized_alpha','empirical_beta')}
                mode_keys = getattr(bound.adapter, 'parameter_keys_by_mode', None)
                if callable(mode_keys):method['parameterKeysByMode'] = mode_keys(method['procedureId'])
        result.update(executionProfile=execution_profile, preflight=preflight,
            configurationBinding={'chipVersionId': chip_version_id, 'deploymentVersionId': deployment_version_id,
                                  'resourceId': resource_id, 'adapterProfileHash': bound.adapter_profile_hash},
            requiresManualReferences=True, hardwareConnected=False)
        if binding.get('observedResourceBinding'):
            result['observedResourceBinding'] = deepcopy(binding['observedResourceBinding'])
            result['configurationBinding'].update(sourceWorkflowId=source_workflow_id, identityStatus='observed_resource',
                identityLabel='实测资源 '+resource_id+'／版图未确认', observedResourceBinding=deepcopy(binding['observedResourceBinding']))
        if binding.get('biasDeploymentVersionId'):
            result['configurationBinding']['biasDeploymentVersionId']=binding['biasDeploymentVersionId']
            result['biasDeploymentBinding']=deepcopy(binding['biasDeploymentBinding'])
        return result


    @staticmethod
    def _has_lease(rt, workflow_id):
        return rt.db.execute('SELECT 1 FROM platform_leases WHERE workflow_id=?', (workflow_id,)).fetchone() is not None


    def artifact(self, artifact_id):
        with self.store.connect() as rt:
            row = rt.db.execute('SELECT * FROM platform_artifacts WHERE id=?', (artifact_id,)).fetchone()
        if not row:
            raise APIError('NOT_FOUND', '产物未登记', 404)
        path = evidence_path(self.root, row['path'])
        if not path.is_file() or file_hash(path) != row['sha256']:
            raise APIError('ARTIFACT_HASH_MISMATCH', '产物已丢失或内容变化', 409)
        return path, json.loads(row['payload'])
