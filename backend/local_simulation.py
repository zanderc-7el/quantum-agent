"""Isolated SIM-20 demonstration workspace. No device adapter or hardware commands."""

import json
import threading
import uuid
from contextvars import ContextVar

from .catalog import FULL_SINGLE_AUXILIARY, SCIENCE_METHODS, Catalog
from .common import ROOT, APIError, ident, now, number
from .controller import Controller
from .synthetic_signals import response
from .topology_runs import (
    SIM_SOURCE,
    check_idle,
    confirmed_pair,
    resolve_run,
    simulation_couplers,
    validate_pair_start,
)
from .workspace import Workspace

CHIP = 'SIM-20 · 20 比特模拟芯片'
STATION = '模拟八号机'
SOURCE = SIM_SOURCE
IDS = [f'Q{i:02}' for i in range(20)]
METHOD = ContextVar('simulation_procedure', default=None)


def model(i):
    # Stagger adjacent frequencies. Four virtual readout buses, five sites each.
    f = 4560 + 68 * (i % 5) + 32 * (i // 5) + 285 * (i % 2)
    read = 6720 + 97 * (i % 5) + 18 * (i // 5)
    return {
        'drive_hz': f * 1e6,
        'readout_hz': read * 1e6,
        'drive_amp': round(0.51 + (i * 13 % 17) * 0.009, 4),
        'drive_length_s': (36 + i % 4 * 4) * 1e-9,
        'readout_amp': round(0.58 + i % 6 * 0.036, 3),
        'readout_width_s': 1.6e-6,
        'xy_attenuation_db': 3.75,
        'xy_delay_s': 100e-9,
        'xy_filter_mhz': 4700,
        'pulse_compatibility': 'f8_validated_short_half_dc_buff2ns_v1',
        't1_us': 36 + i * 17 % 37,
        't2_us': 25 + i * 11 % 19,
        'assignment_pct': round(96.8 + i * 7 % 27 / 10, 2),
    }


PARAMS = {q: model(i) for i, q in enumerate(IDS)}
for values in PARAMS.values():
    values['half_pi_amp'] = round(values['drive_amp'] / 2, 5)


def topology():
    nodes, edges = [], []
    for i, q in enumerate(IDS):
        nodes.append({'resourceId': q, 'designId': 'SIM-' + q, 'x': i % 5 * 1.45, 'y': i // 5})
        for peer in ([i - 1] if i % 5 else []) + ([i - 5] if i >= 5 else []):
            edges.append(
                {
                    'id': f'{IDS[peer]}-{q}',
                    'from': IDS[peer],
                    'to': q,
                    'kind': 'coupling',
                    'confirmation': 'confirmed',
                    'source': SOURCE,
                }
            )
    return {'nodes': nodes, 'edges': edges, 'source': SOURCE}


def seed_chip(chips):
    sites, routes = [], {}
    for i, (q, p) in enumerate(PARAMS.items()):
        sites.append(
            {
                'id': q,
                'label': q,
                'identityStatus': 'confirmed',
                'physicalId': 'SIM-' + q,
                'busId': f'SIM-B{i // 5 + 1}',
                'parameters': p,
                'provenance': {k: {'kind': 'default', 'sourceId': SOURCE, 'location': q} for k in p},
            }
        )
        routes[q] = {
            'xyPhysical': [i // 4, i % 4],
            'readoutPhysical': [8, i // 5],
            'adcPhysical': [0, i // 5],
            'source': SOURCE,
        }
    chip = chips.save_chip(
        {
            'operationId': 'sim-chip-1',
            'name': CHIP,
            'source': SOURCE,
            'qubits': sites,
            'topology': topology(),
            'simulation': True,
        }
    )
    ver = chips.publish_chip(chip['id'], {'operationId': 'sim-chip-pub-1', 'expectedRevision': 1})
    paths = []
    for name, direction, labels in [
        ('XY 驱动', 'input', ['虚拟 AWG', '低温衰减器', 'XY 驱动线', 'SIM-20']),
        ('读出输入', 'input', ['虚拟读出源', '输入衰减器', '读出总线', 'SIM-20']),
        ('读出返回', 'output', ['SIM-20', '低温放大器', '室温放大器', '虚拟 ADC']),
    ]:
        paths.append(
            {
                'id': 'sim-' + str(len(paths)),
                'label': name,
                'direction': direction,
                'confirmation': 'confirmed',
                'source': SOURCE,
                'station': STATION,
                'components': [
                    {
                        'id': str(j),
                        'label': s,
                        'type': (
                            'chip'
                            if s == 'SIM-20'
                            else 'adc'
                            if 'ADC' in s
                            else 'amplifier'
                            if '放大' in s
                            else 'attenuator'
                            if '衰减' in s
                            else 'instrument'
                            if j == 0
                            else 'cable'
                        ),
                        'source': SOURCE,
                        'confirmation': 'confirmed',
                    }
                    for j, s in enumerate(labels)
                ],
            }
        )
    dep = chips.save_deployment(
        {
            'operationId': 'sim-wiring-1',
            'name': 'SIM-20 · 虚拟接线',
            'machine': STATION,
            'source': SOURCE,
            'routes': routes,
            'signalPaths': paths,
            'instrument': {'id': 'SIM-F8', 'address': 'simulation://sim-20'},
            'simulation': True,
            'wiringConfirmed': False,
        }
    )
    wire = chips.publish_deployment(dep['id'], {'operationId': 'sim-wiring-pub-1', 'expectedRevision': 1})
    return ver, wire


class OfflineAdapter:
    test_adapter = True

    def __init__(self):
        bounds = json.loads((ROOT / 'adapters/arclight_profile.json').read_text(encoding='utf-8'))['parameterBounds']
        self.profile = {'id': 'sim-20-offline', 'enabled': False, 'parameterBounds': bounds}

    def capabilities(self):
        return {
            'id': self.profile['id'],
            'enabled': False,
            'physicalHardware': False,
            'dataKind': 'simulated',
            'resources': [],
            'procedures': {},
        }

    def preflight(self):
        return {
            'ready': False,
            'enabled': False,
            'executionReady': False,
            'hardwareConnected': False,
            'checks': [],
            'notes': ['离线模拟环境，无硬件连接。'],
        }

    def execute(self, *args, **kwargs):
        raise APIError('SIMULATION_ONLY', '模拟环境不支持真机操作。', 409)

    reconcile = execute


class SimulationCatalog(Catalog):
    def __init__(self, root, chip, wiring):
        super().__init__(root)
        self.chip, self.wiring = chip, wiring
        self.methods = {
            o['main_procedure_id']: (o['name'], o['id']) for o in self.owners if o['id'].startswith('s')
        }
        self.methods.update(
            {method: (label, owner) for owner, method, label, _, _ in FULL_SINGLE_AUXILIARY}
        )
        self.methods.update({k: (v[0], v[1]) for k, v in SCIENCE_METHODS.items()})

    def history(self):
        return {
            'version': 1,
            'records': [],
            'resources': [
                dict(
                    id=q,
                    label=q,
                    engineKey=f'SIM · {p["drive_hz"] / 1e9:.3f} GHz',
                    busId=f'SIM-B{i // 5 + 1}',
                    **p,
                )
                for i, (q, p) in enumerate(PARAMS.items())
            ],
        }

    def describe(self, capabilities, parameter_bounds=None):
        out = super().describe(capabilities, parameter_bounds)
        out.update(
            localSimulation=True,
            simulationChip=self.chip,
            simulationWiring=self.wiring,
            simulationCouplers=simulation_couplers(self.chip, self.wiring),
            adapter={'id': 'sim-20-offline', 'name': 'SIM-20 · 离线模拟'},
            manualMethods=[
                {
                    'procedureId': k,
                    'label': v[0],
                    'capability': 'available',
                    'parameterBounds': parameter_bounds,
                    'dependsOn': [],
                }
                for k, v in self.methods.items()
            ],
            stages=[{'id': 'pulse', 'label': '离线模拟 · 不连接仪器'}],
        )
        return out

    def nodes(self, resources, mode, capabilities, experiment='single', coverage='main'):
        nodes, _ = super().nodes(resources, mode, capabilities, experiment, coverage)
        if METHOD.get() and experiment != 'two':
            key = METHOD.get()
            label, owner = self.methods[key]
            n = next(n for n in nodes if n['ownerId'] == owner)
            n.update(
                id=n['resourceId'] + ':sim:' + key,
                label=label,
                procedureId=key,
                mainProcedureId=key,
                dependsOn=[],
                name=key,
            )
            nodes = [n]
        elif experiment == 'two':
            # Each qubit has its own prerequisites. Joint operations appear only once.
            singles = [n for n in nodes if n['ownerId'].startswith('s')]
            pair = [
                n for n in nodes if n['ownerId'].startswith('d') and n['resourceId'] == resources[0]['id']
            ]
            for n in pair:
                n.update(qubits=' / '.join(r['id'] for r in resources))
                n['dependsOn'] += [
                    resources[1]['id'] + ':' + k.split(':')[1] for k in n['dependsOn'] if ':s' in k
                ]
            nodes = singles + pair
            if METHOD.get():
                nodes = [n for n in pair if n['procedureId'] == METHOD.get()]
                if len(nodes) != 1:
                    raise APIError('SIMULATION_METHOD', '该双比特项目暂不可用。', 409)
                nodes[0]['dependsOn'] = []
        for node in nodes:
            node.update(capability='available', detail='等待模拟', simulation=True)
        return nodes, [{'from': k, 'to': n['id']} for n in nodes for k in n['dependsOn']]


class SimulationController(Controller):
    def __init__(self, root=ROOT, *, brain_url='http://127.0.0.1:8766', demo_db=None, seed=True):
        super().__init__(
            root,
            adapter=OfflineAdapter(),
            start_worker=False,
            brain_url=brain_url,
            db_path=demo_db or root / 'data/sim-20/platform.sqlite',
        )
        self._workspace_service = SimulationWorkspace(self)
        self.catalog = SimulationCatalog(self.root, *seed_chip(self.workspace.chips))
        self.history = self.catalog.history()
        if seed:
            self.seed_examples()
            batch = self.workspace.create_campaign(
                {
                    'name': '模拟 · 三比特标定对照',
                    'resourceIds': ['Q00', 'Q01', 'Q02'],
                    'operationId': 'simulation-group-1',
                    'chipVersionId': self.catalog.chip['id'],
                    'deploymentVersionId': self.catalog.wiring['id'],
                }
            )
            for item in batch['children']:
                wf = self.get(item['workflowId'])
                if wf['status'] == 'draft':
                    self.action(
                        wf['id'],
                        {
                            'action': 'start',
                            'operationId': 'group-start-' + wf['id'],
                            'expectedRevision': wf['revision'],
                        },
                    )
                    self._replay(wf['id'], example=True)
        self.worker = threading.Thread(target=self._loop, name='local-simulation', daemon=True)
        self.worker.start()

    def health(self):
        return {
            **super().health(),
            'projectId': 'qcal-local-f8-platform',
            'localSimulation': True,
            'adapter': {'id': self.adapter_id, 'name': 'SIM-20 · 离线模拟'},
        }

    def create(self, data, **kwargs):
        if (
            data.get('mode') != 'replay'
            or kwargs.get('_binding')
            or any(
                data.get(k)
                for k in (
                    'executionProfile',
                    'sourceWorkflowId',
                    'chipVersionId',
                    'deploymentVersionId',
                    'manualProcedureId',
                    'manualParameters',
                )
            )
        ):
            raise APIError('SIMULATION_ONLY', '本地模拟环境只允许创建模拟任务。', 409)
        ids, proc = data.get('resourceIds'), data.get('simulationMethod')
        count = 2 if data.get('experiment') == 'two' else 1
        if (
            not isinstance(ids, list)
            or len(ids) != count
            or any(not isinstance(q, str) or q not in PARAMS for q in ids)
            or len(set(ids)) != count
        ):
            raise APIError('SIMULATION_SELECTION', '请选择不同的模拟比特。')
        if count == 2 and not confirmed_pair(self.catalog.chip['topology'], ids):
            raise APIError('TOPOLOGY_COUPLING', '请选择具有直连耦合的两个模拟比特。', 409)
        if proc is not None and (
            count != 1 or not isinstance(proc, str) or proc not in self.catalog.methods
        ):
            raise APIError('SIMULATION_METHOD', '模拟实验方法无效。')
        settings = data.get('simulationParameters', {})
        if not isinstance(settings, dict) or (settings and not proc):
            raise APIError('SIMULATION_PARAMETERS', '请核对模拟参数。')
        for k, v in settings.items():
            if not number(v) or k not in self._bounds():
                raise APIError('SIMULATION_PARAMETERS', '仅支持目录内的数值参数。')
            self._validate_parameter(k, v, self._bounds())
        for key in ('amp', 'time'):
            lo, hi = ('amp_start', 'amp_stop') if key == 'amp' else ('start_s', 'stop_s')
            if lo in settings and hi in settings and settings[lo] >= settings[hi]:
                raise APIError('SIMULATION_RANGE', '扫描终点需要大于起点。')
        data = {**data, 'policy': 'threshold', 'coverage': 'main'}
        data.setdefault('operationId', str(uuid.uuid4()))
        joint_method = kwargs.pop('_joint_method', None)
        token = METHOD.set(proc or joint_method)
        try:
            wf = super().create(data, **kwargs)
        finally:
            METHOD.reset(token)
        rt = kwargs.get('_rt')
        if rt is not None:
            wf.update(
                simulation=True,
                campaignId=kwargs.get('_campaign_id'),
                simulationManual=bool(proc),
                machine=STATION,
                owner='模拟操作员',
                adapter={'id': self.adapter_id, 'name': 'SIM-20 · 离线模拟'},
            )
            for n in wf['nodes']:
                n.update(parameters={**PARAMS[n['resourceId']], 'points': 61, 'shots': 1024, **settings})
            self.store.save(rt, wf, 'simulation_ready', {'message': 'SIM-20 模拟配置就绪，结果仅供演示。'})
        return wf

    def _command(self, rt, wf, payload, kind, *, stop_intent=False):
        command = super()._command(rt, wf, payload, kind, stop_intent=stop_intent)
        if (
            command[0] is None
            and kind == 'action'
            and payload.get('action') == 'start'
            and wf['status'] == 'draft'
            and wf.get('topologyRun')
            and wf['experiment'] == 'two'
        ):
            validate_pair_start(rt, wf, self.catalog.chip, self.catalog.wiring)
        return command

    def _parameters(self, rt, wf, node):
        if not node.get('simulation'):
            return super()._parameters(rt, wf, node)
        # Use the saved synthetic snapshot, never the instrument's active calibration.
        settings = dict(phase_deg=0, readout_phase_deg=0, **node.get('parameters', {}))
        return settings, {key: 0 for key in settings}

    def report(self, workflow_id):
        report = super().report(workflow_id)
        report['source'] = 'simulated'
        return report

    def _replay(self, workflow_id, *, example=False):
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            if wf['status'] != 'queued' or not wf.get('simulation'):
                return
            wf.update(status='running', engineState='replaying')
            self.store.save(rt, wf, 'simulation_started', {'message': '开始计算模拟曲线，不连接仪器。'})
        for n in wf['nodes']:
            if self.stop_event.is_set():
                return
            with self.store.transaction() as rt:
                wf = self.get(workflow_id, rt)
                if wf.get('cancelRequested'):
                    return self._finish_cancel_locked(rt, wf)
                node = self._node(wf, n['id'])
                if node.get('result'):
                    continue
                result = response(wf, node, PARAMS[node['resourceId']])
                attempt = {
                    'id': ident('attempt'),
                    'nodeId': node['id'],
                    'number': 1,
                    'state': 'simulated',
                    'startedAt': now(),
                    'endedAt': now(),
                    'parameters': node['parameters'],
                    'parameterVersions': {},
                    'result': result,
                    'operationId': workflow_id + '/simulation/' + node['id'],
                    'mode': 'replay',
                    'procedureId': node['procedureId'],
                    'sourceRecordId': result['sourceRunId'],
                }
                self.store.attempt(rt, workflow_id, attempt)
                node.update(
                    result=result,
                    attempt=1,
                    latestAttemptId=attempt['id'],
                    status='success',
                    engineState='simulated',
                    progress=100,
                    detail='模拟完成 · ' + result['methodLabel'],
                )
                wf['processedRecordIds'].append(result['sourceRunId'])
                wf.update(
                    currentNodeId=node['id'],
                    iterations=len(wf['processedRecordIds']),
                    progress=round(100 * len(wf['processedRecordIds']) / len(wf['nodes'])),
                )
                self.store.save(
                    rt,
                    wf,
                    'simulation_result',
                    {'message': f'模拟完成 · {node["qubits"]} · {node["label"]}', 'nodeId': node['id']},
                )
            if not example:
                self.stop_event.wait(0.26)
        with self.store.transaction() as rt:
            wf = self.get(workflow_id, rt)
            if wf.get('cancelRequested'):
                return self._finish_cancel_locked(rt, wf)
            wf.update(
                status='completed', engineState='simulation_completed', progress=100, workflowComplete=False
            )
            self._finish_timing(wf)
            wf['resultSummary'] = {
                'verifiedNodes': 0,
                'totalNodes': len(wf['nodes']),
                'recordCount': len(wf['nodes']),
                'workflowComplete': False,
                'coverage': 'main',
                'meaning': '模拟完成，所有曲线均为合成数据，不用于真机验收。',
            }
            self.store.save(rt, wf, 'completed', {'message': wf['resultSummary']['meaning']})

    def seed_examples(self):
        for key, qs, name, method in [
            ('read', ['Q03'], 'Q03 · 读出腔扫频', 'ro_resonator_survey'),
            ('t1', ['Q07'], 'Q07 · 弛豫时间 T₁', 'sq_t1'),
            ('rabi', ['Q11'], 'Q11 · Rabi 定幅', 'sq_rabi_amplitude'),
            ('single2', ['Q18'], 'Q18 · 单比特标定', None),
            ('pair', ['Q11', 'Q12'], 'Q11 / Q12 · 双比特 CZ', None),
            ('single', ['Q11'], 'Q11 · 单比特全流程', None),
        ]:
            op = 'sim-example-1-' + key
            with self.store.connect() as rt:
                if rt.db.execute('SELECT 1 FROM platform_commands WHERE id=?', (op,)).fetchone():
                    continue
            wf = self.create(
                {
                    'name': '模拟 · ' + name,
                    'mode': 'replay',
                    'resourceIds': qs,
                    'experiment': 'two' if len(qs) == 2 else 'single',
                    'operationId': op,
                    'simulationMethod': method,
                }
            )
            self.action(
                wf['id'],
                {'action': 'start', 'operationId': op + '-start', 'expectedRevision': wf['revision']},
            )
            self._replay(wf['id'], example=True)


class SimulationWorkspace(Workspace):
    """Use the normal grouping, persistence and action queue, with no hardware binding."""

    @staticmethod
    def _batch(body, name, targets):
        return {
            'id': ident('campaign'),
            'revision': 1,
            'name': name,
            'createdAt': now(),
            'chipVersionId': body['chipVersionId'],
            'deploymentVersionId': body['deploymentVersionId'],
            'resourceIds': targets,
            'children': [],
            'permits': [],
            'simulation': True,
        }

    def launch_topology(self, body):
        with self.store.transaction() as rt:
            old, fingerprint = self._command(rt, body, 'topology_run')
            if old is not None:
                return old
            mode, label, procedure, coupler = resolve_run(body, self.c.catalog.chip, self.c.catalog.wiring)
            targets = body['resourceIds']
            # Older callers submit immediately. A saved draft reserves no qubits.
            start = body.get('start', True)
            if mode != 'two':
                check_idle(rt, targets)
            batch = self._batch(body, '拓扑 · ' + label, targets) if mode == 'batch' else None
            receipt = {'workflowIds': [], 'campaignId': batch['id'] if batch else None}
            for ids in [[q] for q in targets] if batch else [targets]:
                wf = self.c.create(
                    {
                        'name': body.get('name', '').strip()
                        or ' / '.join(ids) + ' · ' + label + (' · ' + coupler['id'] if coupler else ''),
                        'mode': 'replay',
                        'resourceIds': ids,
                        'experiment': 'two' if mode == 'two' else 'single',
                        'simulationMethod': procedure if mode == 'single' else None,
                    },
                    _rt=rt,
                    _campaign_id=receipt['campaignId'],
                    _joint_method=procedure if mode == 'two' else None,
                )
                wf['topologyRun'] = {
                    k: body.get(k) for k in ('chipVersionId', 'deploymentVersionId', 'edgeId', 'protocol')
                }
                if body.get('manual'):
                    wf['simulationManual'] = True
                if coupler:
                    wf['topologyRun'].update(couplerId=coupler['id'], couplerLine=coupler['controlLine'])
                    if procedure == 'tq_exchange_off':
                        wf['nodes'][0]['label'] = coupler['id'] + ' · ' + label
                self.store.save(rt, wf, 'topology_bound', {'message': '拓扑选测 · ' + wf['name']})
                if start:
                    self.c.action(
                        wf['id'],
                        {'operationId': ident('op'), 'action': 'start', 'expectedRevision': wf['revision']},
                        _rt=rt,
                    )
                receipt['workflowIds'].append(wf['id'])
                if batch:
                    batch['children'].append({'resourceId': ids[0], 'workflowId': wf['id']})
            if batch:
                self._put(rt, 'campaigns', batch)
            self._remember(rt, body, fingerprint, receipt)
        if start:
            self.c.wake.set()
        return receipt

    def create_campaign(self, body):
        targets = body.get('resourceIds')
        name = str(body.get('name', '')).strip()
        if (
            not name
            or len(name) > 160
            or not isinstance(targets, list)
            or not targets
            or any(not isinstance(q, str) or q not in IDS for q in targets)
            or len(set(targets)) != len(targets)
        ):
            raise APIError('INVALID_CAMPAIGN', '请填写任务组名称并选择不同的模拟比特。')
        if (
            body.get('chipVersionId') != self.c.catalog.chip['id']
            or body.get('deploymentVersionId') != self.c.catalog.wiring['id']
        ):
            raise APIError('SIMULATION_ONLY', '请选择 SIM-20 模拟芯片和虚拟接线版本。', 409)
        with self.store.transaction() as rt:
            old, fingerprint = self._command(rt, body, 'create_campaign')
            if old is not None:
                return old
            batch = self._batch(body, name, targets)
            for q in targets:
                wf = self.c.create(
                    {'name': f'{name} · {q}', 'mode': 'replay', 'resourceIds': [q]},
                    _rt=rt,
                    _campaign_id=batch['id'],
                )
                batch['children'].append({'resourceId': q, 'workflowId': wf['id']})
            self._put(rt, 'campaigns', batch)
            response = self._campaign_view(rt, batch)
            self._remember(rt, body, fingerprint, response)
            return response

    def _campaign_view(self, rt, campaign):
        view = super()._campaign_view(rt, campaign)
        for child in view['children']:
            wf = self.store.get(rt, child['workflowId'])
            child['simulationCount'] = sum(bool(n.get('result')) for n in wf['nodes'])
        return view


if __name__ == '__main__':
    from .server import main

    main(controller_type=SimulationController)
