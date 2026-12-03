"""Checked registration of the native single-qubit plans used for replay."""

import hashlib
from itertools import product
import json

from .common import APIError, ROOT, checked_path, digest, number
from .manual_pulse_preview import summarize
from .qutip_sources import _date, _require, observed_rows


REGISTRY = ROOT / 'config' / 'qutip-single-archives.json'
AXES = {
    'ro_resonator_survey': ('readout_frequency_hz', '读出频率', 'Hz'),
    'sq_spectroscopy': ('drive_frequency_hz', '驱动频率', 'Hz'),
    'sq_rabi_time': ('drive_duration_s', '驱动时长', 's'),
    'sq_t1': ('delay_s', '等待时长', 's'),
    'sq_ramsey': ('delay_s', '等待时长', 's'),
    'sq_echo': ('delay_s', '总等待时长', 's'),
}


def _registry(root):
    configured = root / 'config' / REGISTRY.name
    return json.loads((configured if configured.is_file() else REGISTRY).read_text(encoding='utf-8'))


def _asset(root, source_id, name, registration):
    local = root / 'data' / 'qutip-archives' / source_id
    if local.exists():
        return checked_path(local / name, parent=root)
    # The published delivery bundle and the preserved local runtime are siblings.
    return checked_path(root.parent / registration['files'][name]['path'], parent=root.parent)


def _read(root, source_id, name, registration):
    try:
        data = _asset(root, source_id, name, registration).read_bytes()
    except OSError as exc:
        raise APIError('QUTIP_SOURCE_MISSING', f'缺少已登记的归档 {source_id}/{name}', 404) from exc
    if hashlib.sha256(data).hexdigest() != registration['files'][name]['sha256']:
        raise APIError('QUTIP_EVIDENCE_CHANGED', f'证据摘要改变：{source_id}/{name}', 409)
    return data


def _indices(sweeps, mode):
    lengths = [len(sweep['values']) for sweep in sweeps]
    if mode == 'zip' and len(set(lengths)) == 1:
        return [[index]*len(sweeps) for index in range(lengths[0])]
    if mode == 'cartesian':
        return [list(indices) for indices in product(*(range(n) for n in lengths))]
    raise APIError('QUTIP_PLAN_UNSUPPORTED', '原生复合扫描的尺寸或展开方式无法核对', 422)


def _plan(root, source_id, registration, *, complete):
    native = json.loads(_read(root, source_id, 'plan.json', registration))
    compiled = json.loads(_read(root, source_id, 'compiled_plan.json', registration))
    operation = native['operationId']
    identity = native['requestIdentity']
    method, stage = registration['procedureId'], registration['stage']
    job, = native['jobs']
    q1 = job['config']['Q1']
    spec = job['spec']
    _require(native['procedureId'] == identity['procedureId'] == method
             and native['resourceId'] == identity['resourceId'] == job['target'] == 'Q11'
             and operation == identity['operationId'] == identity['attemptId']+'/'+stage, '操作归属和角色')
    sweeps = spec['sweeps']
    sweep_names = [axis['name'] for axis in sweeps]
    indices = _indices(sweeps, spec['meta']['expand_mode'])
    _require(len(indices) == len(compiled), '编译与扫描点数')
    axis, label, unit = AXES[method]
    captures, blocks, shots = job['captures'], job['acquisitions_per_point'], spec['meta']['shots']
    _require(all(type(n) is int and n > 0 for n in (captures, blocks, shots))
             and len(indices) * captures == native['totalRows'], '采样数')
    primary_rows, references, native_coords, segments, reference_segments = [], {}, [], [], {}
    coord = []
    for row, (scan, receipt) in enumerate(zip(indices, compiled, strict=True)):
        values = [s['values'][i] for s, i in zip(sweeps, scan, strict=True)]
        named = dict(zip(sweep_names, values, strict=True))
        bindings = {s['bindings']: v for s, v in zip(sweeps, values, strict=True)}
        _require(row == receipt['base_index'] and bindings == receipt['axes'], '原生编译行绑定')
        native_coords.append(bindings)
        x = named['half_delay_a_s'] + named['half_delay_b_s'] if method == 'sq_echo' else named[axis]
        _require(number(x) and x >= 0, '有效扫描坐标')
        if complete:
            view = summarize(native, scan)
            _require(view['status'] == 'ready', view.get('reason', '原生脉冲'))
        if named.get('drive_state') == 'off':
            references[x] = row
            if complete:
                reference_segments[x] = view['segments']
        else:
            coord.append(x)
            primary_rows.append(row)
            if complete:
                segments.append(view['segments'])
    _require(len(coord) != 0 and len(coord) == len(set(coord)) and coord == sorted(coord), '唯一且递增的扫描坐标')
    if method == 'sq_spectroscopy':
        _require(set(references) == set(coord), '同频率驱动关闭参考')

    first = summarize(native, indices[primary_rows[0]])
    _require(first['status'] == 'ready', first.get('reason', '原生脉冲'))
    native_params = native['parameters']
    gate = q1['gate']['U_gates']
    ro = next(segment for segment in first['segments'] if segment['channel'] == 'Read in')
    controls = {
        'driveHz': q1['para']['drivFreq'], 'driveAmplitude': gate['pi_amp'],
        'durationS': gate['pi_len'], 'bufferS': gate['buff'], 'shape': gate['shape'],
        'captures': captures, 'blocksPerCapture': blocks, 'shotsPerBlock': shots,
        'readoutHz': ro['frequencyHz'], 'readoutStartS': first['readoutStartS'],
        'readoutWidthS': first['readoutDurationS'], 'readoutAmplitude': first['readoutAmplitude'],
        'controlReadoutGapS': first['controlReadoutGapS'],
        'analysisRotationHz': native_params.get('rotation_hz') if method in ('sq_ramsey','sq_echo') else None,
        'acquisitionPhaseRad': q1['para']['demodPhase'],
        'readoutSegments': [p for p in first['segments'] if p['channel'] in ('Read in','Read out')],
        'anharmonicityConfigHz': gate.get('Delta2'),
    }
    if complete:
        controls.update(segmentsByPoint=segments, nativeCoordinates=native_coords, primaryRows=primary_rows)
        if references:
            controls.update(referenceRows=[references[x] for x in coord],
                            referenceSegmentsByPoint=[reference_segments[x] for x in coord])
    artifacts = registration['files']
    return {
        'id': source_id, 'label': 'Q11 '+registration['label']+' · '+('首测' if stage=='measure' else '独立复测'),
        'stage': stage, 'workflowId': identity['runId'], 'attemptId': identity['attemptId'],
        'operationId': operation, 'nodeId': identity['nodeId'], 'procedureId': method,
        'acquiredAt': _date(registration['acquiredAt']), 'startedAt': _date(registration['startedAt']),
        'orderedQubits': ['Q11'], 'chipId': job['config']['Chip']['name'], 'chipVersionId': None,
        'chipVersionStatus': '旧归档须沿同一工作流核对芯片身份',
        'planHash': digest({name: artifacts[name]['sha256'] for name in ('plan.json', 'compiled_plan.json')}),
        'artifacts': [{'name': name, 'sha256': entry['sha256']} for name, entry in artifacts.items()],
        'controls': controls, 'quantity':'iq_mean', 'unit':'a.u.',
        'source': '八号机 Q11 归档',
        'axes':[{'name':axis, 'label':label, 'unit':unit, 'values':coord}],
    }


def sources(root):
    root = checked_path(root)
    return [_plan(root, source_id, entry, complete=False) for source_id, entry in _registry(root).items()
            if all(_asset(root, source_id, name, entry).is_file() for name in ('plan.json', 'compiled_plan.json'))]


def plan(root, source_id):
    root = checked_path(root)
    registration = _registry(root).get(source_id)
    if not registration:
        raise APIError('QUTIP_SOURCE_UNKNOWN', '没有找到该采集来源', 404)
    return _plan(root, source_id, registration, complete=True)


def observations(root, source_id, expected_plan):
    root = checked_path(root)
    current = plan(root, source_id)
    if current != expected_plan:
        raise APIError('QUTIP_EVIDENCE_CHANGED', '采集控制或证据摘要已改变', 409)
    registration = _registry(root)[source_id]
    status = json.loads(_read(root, source_id, 'status.json', registration))
    coords = json.loads(_read(root, source_id, 'axes.json', registration))
    binary = _read(root, source_id, 'raw_scan.npz', registration)
    controls = current['controls']
    rows = observed_rows(current, status, coords, binary, controls['nativeCoordinates'])
    original = current['axes'][0]['values']
    points = [dict(rows[index], x=x) for x, index in zip(original, controls['primaryRows'], strict=True)]
    if 'referenceRows' in controls:
        for point, index in zip(points, controls['referenceRows'], strict=True):
            point['reference'] = dict(rows[index], x=point['x'])
    return {'id':source_id, 'operationId':current['operationId'], 'quantity':current['quantity'],
            'unit':current['unit'], 'points':points, 'rawSha256':registration['files']['raw_scan.npz']['sha256']}
