"""Explicitly installed supplemental acceptance policy.

A workflow may freeze one extra quality layer over the base gates. The
module compiles exactly the bytes whose hash is recorded, and evidence is
only read back through the artifact registry.
"""
import hashlib
import json
import types
from pathlib import Path

from .common import APIError, checked_path, digest, dumps, file_hash
from .patch_points import now
from .evidence_paths import evidence_path
from .parameter_names import CALIBRATION_KEYS


class SupplementalAcceptance:
    def _loaded_supplemental_module(self):
        # Compile exactly the bytes whose hash is frozen, independent of any
        # older sys.modules cache. This fixed source path is not user input.
        path = Path(__file__).with_name('supplemental_quality.py')
        source = path.read_bytes()
        source_hash = hashlib.sha256(source).hexdigest()
        cached = getattr(self, '_supplemental_loaded_module', None)
        if cached is not None:
            if cached._qcal_source_sha256 != source_hash:
                raise APIError('SUPPLEMENTAL_SOURCE_CHANGED', '补充验收源码已变化；请在检查点重新加载服务，不能混用已加载版本', 409)
            return cached
        module = types.ModuleType('backend._supplemental_quality_' + source_hash[:16])
        module.__file__ = str(path)
        exec(compile(source, str(path), 'exec'), module.__dict__)
        module._qcal_source_sha256 = source_hash
        self._supplemental_loaded_module = module
        return module

    def _supplemental_sources(self):
        if getattr(self, '_execution_base', None) is not None:
            # The extension verifies and executes the exact frozen v3 analysis;
            # the workflow's pre-existing quality policy remains that version.
            return self._execution_base._supplemental_sources()
        module = self._loaded_supplemental_module()
        root = checked_path(getattr(self.adapter, 'root', self.root))
        manifest_name, runtime_name = self.profile.get('sourceManifest'), self.profile.get('runtimeRoot')
        if not isinstance(manifest_name, str) or not isinstance(runtime_name, str):
            raise APIError('SUPPLEMENTAL_SOURCE_UNAVAILABLE', '当前执行器没有可冻结的原生分析源码清单')
        manifest = checked_path(root / manifest_name, parent=root)
        analysis_name = (self.profile.get('analysisSource') if self.profile.get('id') == 'arclight-private-f8-q11-v3'
                         else runtime_name + '/platform_analysis.py')
        if not isinstance(analysis_name, str):
            raise APIError('SUPPLEMENTAL_SOURCE_UNAVAILABLE', '当前版本缺少明确的原生分析来源')
        analysis_source = checked_path(root / analysis_name, parent=root)
        records = json.loads(manifest.read_text(encoding='utf-8'))
        entries = [entry for entry in records if isinstance(entry, dict) and isinstance(entry.get('path'), str)
                   and entry['path'].replace('\\', '/').endswith('/platform_analysis.py')
                   and checked_path(root / entry['path'], parent=root) == analysis_source]
        if len(entries) != 1 or file_hash(analysis_source) != entries[0].get('sha256'):
            raise APIError('SUPPLEMENTAL_SOURCE_MISMATCH', '原生 platform_analysis.py 不匹配冻结清单')
        return module, {'moduleSha256': module._qcal_source_sha256,
                        'sourceManifestSha256': file_hash(manifest),
                        'nativeAnalysisSha256': entries[0]['sha256']}

    def install_supplemental_acceptance(self, workflow_id, payload):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            existing, request_hash = self._command(rt, wf, payload, 'supplemental_acceptance')
            if existing:
                return existing
            if set(payload) - {'operationId', 'expectedRevision', 'policyVersion', 'reason'}:
                raise APIError('INVALID_SUPPLEMENTAL_POLICY', '补充验收请求包含不允许的字段')
            if wf['mode'] != 'real' or wf['status'] not in ('draft', 'paused', 'attention'):
                raise APIError('INVALID_STATE', '补充验收只能在非终态真机任务的检查点显式安装', 409)
            if self._has_lease(rt, workflow_id) or rt.db.execute("SELECT 1 FROM platform_effects WHERE workflow_id=? AND state IN ('pending','unknown')", (workflow_id,)).fetchone():
                raise APIError('RECONCILIATION_REQUIRED', '存在活动采集或未知回执，不能安装补充验收', 409)
            if wf.get('supplementalAcceptance'):
                raise APIError('SUPPLEMENTAL_ALREADY_INSTALLED', '该任务已经冻结补充验收；不能重复安装或静默替换', 409)
            reason = payload.get('reason')
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
                raise APIError('INVALID_SUPPLEMENTAL_REASON', '请填写 1–2000 字的补充验收安装原因')
            module = self._loaded_supplemental_module()
            if payload.get('policyVersion') != module.POLICY_VERSION:
                raise APIError('INVALID_SUPPLEMENTAL_POLICY', '未知补充验收版本')
            nodes = [n for n in wf['nodes'] if n['procedureId'] in module.SUPPORTED_PROCEDURES]
            if not nodes:
                raise APIError('SUPPLEMENTAL_NOT_APPLICABLE', '当前蓝图没有适用的测量方法')
            for node in nodes:
                if node['attempt'] != 0 or rt.db.execute('SELECT 1 FROM platform_attempts WHERE workflow_id=? AND node_id=?', (workflow_id, node['id'])).fetchone():
                    raise APIError('SUPPLEMENTAL_ALREADY_STARTED', '适用测量已有执行记录，不能追溯改变旧验收：' + node['label'], 409)
            self._assert_adapter_binding(wf)
            module, sources = self._supplemental_sources()
            policy = module.policy_snapshot()
            snapshot = {'policyVersion': module.POLICY_VERSION, 'policySnapshot': policy, 'policyHash': digest(policy),
                        **sources, 'baseGatesVersion': wf['gatesVersion'], 'baseGatesSha256': digest(wf['gates']),
                        'adapterProfileHash': wf['adapterProfileHash'], 'installedAt': now(), 'reason': reason.strip(),
                        'operationId': payload['operationId'], 'source': 'operator',
                        'applicableProcedures': [p for p in module.SUPPORTED_PROCEDURES if any(n['procedureId'] == p for n in nodes)],
                        'applicableNodeIds': [n['id'] for n in nodes]}
            wf['supplementalAcceptance'] = snapshot
            self.store.save(rt, wf, 'supplemental_acceptance_installed', {
                **snapshot, 'message': '操作员显式安装补充验收 ' + module.POLICY_VERSION + '：' + reason.strip() + '；原验收门槛与测量源码不变，未自动启动'})
            rt.db.execute('INSERT INTO platform_commands VALUES(?,?,?)', (payload['operationId'], request_hash, dumps(wf)))
        return wf

    def _assert_supplemental_snapshot(self, wf):
        snapshot = wf.get('supplementalAcceptance')
        if not snapshot:
            return None
        module, sources = self._supplemental_sources()
        nodes = [n for n in wf['nodes'] if n['procedureId'] in module.SUPPORTED_PROCEDURES]
        expected = {'policyVersion': module.POLICY_VERSION, 'policyHash': digest(module.policy_snapshot()),
                    **sources, 'baseGatesVersion': wf['gatesVersion'], 'baseGatesSha256': digest(wf['gates']),
                    'adapterProfileHash': wf['adapterProfileHash'], 'applicableNodeIds': [n['id'] for n in nodes],
                    'applicableProcedures': [p for p in module.SUPPORTED_PROCEDURES if any(n['procedureId'] == p for n in nodes)]}
        if any(snapshot.get(k) != v for k, v in expected.items()) or digest(snapshot.get('policySnapshot')) != snapshot['policyHash']:
            raise APIError('SUPPLEMENTAL_BINDING_MISMATCH', '补充验收快照、源码或原验收绑定已变化；不能静默应用另一套规则', 409)
        return snapshot

    def _supplemental_evidence(self, request, result, snapshot):
        """Read only registered, hash-bound native analysis and acquisition receipts."""
        operation = request['operationId']
        expected_policy = {k: snapshot[k] for k in ('policyVersion', 'policyHash', 'moduleSha256', 'sourceManifestSha256', 'baseGatesSha256')}
        if request.get('supplementalAcceptance') != expected_policy:
            raise APIError('SUPPLEMENTAL_BINDING_MISMATCH', '采集请求未绑定当前显式安装的补充验收')
        root = checked_path(getattr(self.adapter, 'root', self.root))
        operations = checked_path(getattr(self.adapter, 'operations', root / 'data/runs/arclight_operations'), parent=root)
        directory = checked_path(operations / hashlib.sha256(operation.encode()).hexdigest(), parent=operations)
        with self.store.connect() as rt:
            effect = rt.db.execute('SELECT workflow_id,attempt_id,state,request FROM platform_effects WHERE operation_id=?', (operation,)).fetchone()
            if (not effect or effect['state'] != 'completed' or effect['workflow_id'] != request['runId']
                    or effect['attempt_id'] != request['attemptId'] or digest(json.loads(effect['request'])) != digest(request)):
                raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '采集回执与本任务请求不符')
            artifacts = []
            for item in result.get('artifacts', []):
                if item.get('kind') != 'raw' and item.get('name') not in ('plan.json', 'platform_analysis.json', 'job.json', 'status.json'):
                    continue
                row = rt.db.execute('SELECT path,sha256,payload FROM platform_artifacts WHERE id=?', (item.get('id'),)).fetchone()
                if not row or row['sha256'] != item.get('sha256'):
                    raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '分析产物没有匹配的已登记 SHA256')
                metadata = json.loads(row['payload'])
                artifacts.append((metadata, evidence_path(root, row['path'], parent=directory)))

        def registered(name, parent=None):
            matches = [(a, p) for a, p in artifacts if a.get('name') == name and (parent is None or p.parent == parent)]
            if len(matches) != 1:
                raise APIError('SUPPLEMENTAL_EVIDENCE_MISSING', '缺少唯一已登记产物：' + name)
            return matches[0]

        def read_json(item):
            metadata, path = item
            if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
                raise APIError('SUPPLEMENTAL_EVIDENCE_MISSING', '分析 JSON 缺失或超过大小限制')
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != metadata['sha256']:
                raise APIError('SUPPLEMENTAL_EVIDENCE_HASH', '已登记分析 JSON 的内容已改变')
            def invalid_constant(value):
                raise ValueError('Nonfinite JSON constant: ' + value)
            return json.loads(content.decode('utf-8-sig'), parse_constant=invalid_constant)

        plan_item = registered('plan.json', directory)
        plan = read_json(plan_item)
        identity = {k: request.get(k) for k in ('runId', 'nodeId', 'attemptId', 'operationId', 'resourceId', 'procedureId', 'parameterVersions')}
        if (plan.get('adapter') != 'arclight' or plan.get('compileOnlyEvidence') or plan.get('operationId') != operation
                or plan.get('resourceId') != request['resourceId'] or plan.get('procedureId') != request['procedureId']
                or plan.get('requestIdentity') != identity or result.get('dataKind') != 'real'
                or result.get('provenance', {}).get('freshAcquisition') is not True
                or result.get('provenance', {}).get('operationId') != operation):
            raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '原生计划没有绑定本次真实任务、对象和操作')
        actual = plan.get('parameters')
        if (not isinstance(actual, dict) or actual != result.get('parameters')
                or any(actual.get(k) != v for k, v in request['parameters'].items())):
            raise APIError('SUPPLEMENTAL_CONTEXT_MISMATCH', '原生计划与请求、结果的实际参数不一致')
        keys = self.adapter.validation_parameter_keys() if callable(getattr(self.adapter, 'validation_parameter_keys', None)) else CALIBRATION_KEYS
        if any(k not in actual or k not in request['parameterVersions'] for k in keys):
            raise APIError('SUPPLEMENTAL_CONTEXT_MISSING', '缺少完整校准工作点或参数版本')
        analysis_item = registered('platform_analysis.json')
        folder = analysis_item[1].parent
        if not folder.is_relative_to(directory / 'results'):
            raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '分析报告不属于本次原生采集目录')
        report, job, state = read_json(analysis_item), read_json(registered('job.json', folder)), read_json(registered('status.json', folder))
        planned_job = plan['jobs'][-1]
        expected_rows = plan['expectedJobRows'][-1]
        execution_fields = ('xy_physical_channel', 'xy_filter_mhz', 'xy_attenuation_db', 'xy_delay_s',
                            'captures', 'acquisitions_per_point', 'randomize', 'order_seed')
        if (job.get('name') != planned_job.get('name') or job.get('target') != request['resourceId']
                or job.get('parameters') != actual or job.get('spec') != planned_job.get('spec')
                or not isinstance(job.get('config'), dict) or job['config'] != planned_job.get('config')
                or any((key in job) != (key in planned_job) or job.get(key) != planned_job.get(key)
                       for key in execution_fields)
                or state.get('job') != job.get('name') or state.get('target') != request['resourceId']
                or state.get('mode') != 'real_hardware' or state.get('state') != 'acquired'
                or state.get('shutdown_ok') is not True or state.get('points_completed') != expected_rows
                or type(expected_rows) is not int or expected_rows <= 0):
            raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '原生任务或完整采集回执不匹配')
        if (report.get('analysis', {}).get('procedureId') != request['procedureId']
                or report.get('analysis', {}).get('source_sha256') != snapshot['nativeAnalysisSha256']
                or report.get('analysis') != result.get('analysisQuality') or report.get('metrics') != result.get('metrics')):
            raise APIError('SUPPLEMENTAL_ANALYSIS_BINDING', '分析内容、源码 SHA 或结果指标不匹配原始 JSON')
        raw = []
        for metadata, path in artifacts:
            if metadata.get('kind') != 'raw':
                continue
            before = path.stat()
            actual_hash = file_hash(path) if before.st_size <= 512 * 1024 * 1024 else None
            after = path.stat()
            if actual_hash != metadata['sha256'] or (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise APIError('SUPPLEMENTAL_EVIDENCE_HASH', '原始采集文件 SHA 或完整性不匹配')
            raw.append(metadata['sha256'])
        main_raw = registered('raw_scan.npz', folder)[0]['sha256']
        if not raw or report['analysis'].get('raw_sha256') != main_raw or main_raw not in raw:
            raise APIError('SUPPLEMENTAL_EVIDENCE_BINDING', '分析没有绑定同目录的原始采集数据')
        context_hash = digest({'values': {k: actual[k] for k in keys},
                               'versions': {k: request['parameterVersions'][k] for k in keys}})
        evidence = {'operationId': operation, 'rawSha256s': sorted(set(raw)),
                    'analysisArtifactSha256': analysis_item[0]['sha256'], 'calibrationContextSha256': context_hash,
                    'analysisArtifactId': analysis_item[0]['id'], 'planArtifactId': plan_item[0]['id']}
        return report, evidence

    def _apply_supplemental_acceptance(self, wf, request, result, stage, selection=None):
        snapshot = wf.get('supplementalAcceptance')
        if not snapshot or request['procedureId'] not in snapshot.get('applicableProcedures', []):
            return
        try:
            self._assert_supplemental_snapshot(wf)
            module = self._loaded_supplemental_module()
            bindings = {'selection': selection, 'verification': (request, result)} if stage == 'cross' else {stage: (request, result)}
            reports, evidence = {}, {}
            for role, pair in bindings.items():
                if not pair:
                    raise APIError('SUPPLEMENTAL_EVIDENCE_MISSING', '缺少独立采集配对')
                reports[role], evidence[role] = self._supplemental_evidence(pair[0], pair[1], snapshot)
            context = {'runId': request['runId'], 'resourceId': request['resourceId'],
                       **{k: snapshot[k] for k in ('baseGatesVersion', 'baseGatesSha256', 'sourceManifestSha256', 'moduleSha256')},
                       'policySha256': snapshot['policyHash']}
            receipt = module.evaluate_supplemental_quality(request['procedureId'], stage, reports,
                policy=snapshot['policySnapshot'], base_gates=wf['gates'], evidence=evidence, context=context)
            receipt['registeredEvidence'] = evidence
        except (APIError, OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            receipt = {'schema': 'qcal-supplemental-quality/1', 'ruleVersion': snapshot['policyVersion'],
                       'stage': stage, 'status': 'unverified', 'accepted': False, 'checks': [],
                       'reasons': [str(exc)], 'bindingError': getattr(exc, 'code', type(exc).__name__),
                       'policyHash': snapshot['policyHash'], 'evidenceHash': None,
                       'acquisitionClaim': 'derived_validation_only'}
        bundle = result.setdefault('supplementalQuality', {'policyVersion': snapshot['policyVersion'],
            'policyHash': snapshot['policyHash'], 'receipts': {}})
        bundle['receipts'][stage] = receipt
        bundle['accepted'] = all(bundle['receipts'].get(s, {}).get('accepted') is True for s in ('selection', 'verification', 'cross'))
        if receipt['accepted'] is not True:
            if result['quality']['status'] != 'failed':
                result['quality']['status'] = 'failed' if receipt['status'] == 'failed' else 'unverified'
            result['quality']['reasons'].extend('补充验收（' + stage + '）：' + reason for reason in receipt['reasons'] or ['证据不足'])
