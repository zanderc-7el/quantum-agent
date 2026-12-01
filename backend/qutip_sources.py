"""Read-only entry points for the two Q11 acquisitions in the delivery archive."""

from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path

from .common import APIError, checked_path, digest, number
from .manual_pulse_preview import summarize


DELIVERY = Path('豆包测控智能体_交付/经验与实测/06_平台Q11_1126/s03_rabi_amplitude')
PROCEDURE = 'sq_rabi_amplitude'
AXIS = 'cfg.Q1.gate.U_gates.pi_amp'
PREFIX = 'q11-rabi-amplitude-'
COMPILED_SHA = '39565c6badcf8d51a1f240875713a8a3c4c2c76d79394d92e27e73e0b87df540'
ASSETS = {
    'measure': {
        'plan.json': '49be7b1a16085c7ce7d7740722de4082a7203168d2042bbe5c62c3e706a64f25',
        'status.json': 'cacfb3b1cb42837929efa2652b6e78fccbfdda966e4d7426a0e0552b3055a12c',
        'compiled_plan.json': COMPILED_SHA,
        'axes.json': '262a6964b0535c9cd1efb75941ace46062b2cf3703f7772f547e31c00e0388e6',
        'raw_scan.npz': 'd0d9d02ce808eb2b23349d6391986e688660472332432be91e4ad932fda9dc68',
    },
    'verify': {
        'plan.json': '16e65c3fb30b2432668bc9a0940ab2308d7c770de9bf0ae09eaee39a749ec0e8',
        'status.json': '18382ee21c1f7990e6bed43fec1f649e04216690945411a576578dbb1fda5fb9',
        'compiled_plan.json': COMPILED_SHA,
        'axes.json': '64c3c1b074eaacada365a7ec40a72e3e6ea43ed1898b2d7246b565d164563bfb',
        'raw_scan.npz': '2f613cfabd8b6509a6ff608f10d573d381c5a9fa1ce18d9f925f1a13d9664f23',
    },
}
SHANGHAI = timezone(timedelta(hours=8))
# Read-only registration from the checksummed status files. Those files also
# contain measured means and therefore belong in the observation vault.
ACQUISITION_TIMES = {
    'measure': ('2026-11-26T05:06:33.231773', '2026-11-26T05:14:46.642864'),
    'verify': ('2026-11-26T05:14:58.822432', '2026-11-26T05:23:12.676884'),
}


def _archive(root: Path) -> Path:
    root = checked_path(root)
    if (root / 'measure').is_dir() and (root / 'verify').is_dir():
        return root
    internal = root / 'data' / 'qutip-archives' / 'q11-rabi-amplitude'
    return checked_path(internal if internal.exists() else root.parent / DELIVERY)


def _stage(source_id):
    stage = source_id.removeprefix(PREFIX) if isinstance(source_id, str) else None
    if stage not in ASSETS or source_id != PREFIX + stage:
        raise APIError('QUTIP_SOURCE_UNKNOWN', '没有找到该采集来源', 404)
    return stage


def _read(archive, stage, name):
    path = checked_path(archive / stage / name, parent=archive)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise APIError('QUTIP_SOURCE_MISSING', f'归档缺少 {stage}/{name}', 404) from exc
    if hashlib.sha256(data).hexdigest() != ASSETS[stage][name]:
        raise APIError('QUTIP_EVIDENCE_CHANGED', f'证据摘要改变：{stage}/{name}', 409)
    return data


def _require(condition, detail):
    if not condition:
        raise APIError('QUTIP_PLAN_UNSUPPORTED', f'无法核对归档执行计划：{detail}', 422)


def _date(local):
    # status.json is native local time. The delivery acceptance note explicitly
    # gives Asia/Shanghai and the UTC equivalent for each of these acquisitions.
    stamp = datetime.fromisoformat(local)
    return (stamp if stamp.tzinfo else stamp.replace(tzinfo=SHANGHAI)).isoformat()


def plan(root: Path, source_id: str) -> dict:
    """Open only checksummed control evidence, without loading target I/Q."""
    if isinstance(source_id, str) and not source_id.startswith(PREFIX):
        from . import qutip_extended_sources
        return qutip_extended_sources.plan(root, source_id)
    stage = _stage(source_id)
    archive = _archive(root)
    native = json.loads(_read(archive, stage, 'plan.json'))
    compiled = json.loads(_read(archive, stage, 'compiled_plan.json'))
    identity = native['requestIdentity']
    operation = native['operationId']
    job, = native['jobs']
    summary = summarize(native)
    _require(summary['status'] == 'ready', summary.get('reason', '原生时序'))
    _require(operation == identity['operationId'] == identity['attemptId'] + '/' + stage,
             '首测/复测操作标识')
    _require(native['procedureId'] == identity['procedureId'] == PROCEDURE
             and native['resourceId'] == identity['resourceId'] == job['target'] == 'Q11', '测量归属')
    axis, = summary['axes']
    values = axis['values']
    _require(axis['name'] == 'drive_amplitude' and axis['binding'] == AXIS
             and all(number(value) and 0 <= value <= 1 for value in values)
             and len(values) == len(set(values)) == len(compiled), '驱动幅度轴')
    _require(all(row['base_index'] == index and row['axes'] == {AXIS: point}
                 for index, (row, point) in enumerate(zip(compiled, values))), '编译行坐标')
    compiled_xy = [p for p in compiled[0]['pulse_timing'] if "PulseType.XY" in p['pulse']]
    xy = [p for p in summary['segments'] if p['channel'] == 'XY']
    _require(len(xy) == job['gate_repeats'] == len(compiled_xy) > 0
             and all(p['label'] == 'X' and p['envelopeDurationS'] == xy[0]['envelopeDurationS']
                     and math.isclose(p['durationS'], c['duration_s'], abs_tol=1e-15)
                     for p, c in zip(xy, compiled_xy)), 'X 门、重复数和有效时长')
    _require(all(row['pulse_timing'] == compiled[0]['pulse_timing'] for row in compiled), '幅度扫锁定时序')
    captures = job['captures']
    blocks = job['acquisitions_per_point']
    shots = job['spec']['meta']['shots']
    _require(captures * len(values) == native['totalRows']
             and all(type(n) is int and n > 0 for n in (captures, blocks, shots)), '计划采样数')
    gate = job['config']['Q1']['gate']['U_gates']
    parameters = job['config']['Q1']['para']
    first = xy[0]
    ro = next(p for p in summary['segments'] if p['channel'] == 'Read in')
    block_starts = [p['start_s'] for p in compiled_xy]
    envelope_starts = [p['envelopeStartS'] for p in xy]
    controls = {
        'durationS': first['envelopeDurationS'], 'shape': first['shape'], 'bufferS': first['bufferS'],
        'repeats': len(xy), 'pulseStartsS': block_starts, 'envelopeStartsS': envelope_starts,
        'phaseRad': first['phaseRad'], 'phasesRad': [p['phaseRad'] for p in xy],
        'driveHz': first['frequencyHz'], 'readoutHz': ro['frequencyHz'],
        'readoutStartS': ro['startS'], 'readoutAmplitude': summary['readoutAmplitude'],
        'readoutWidthS': summary['readoutDurationS'], 'controlReadoutGapS': summary['controlReadoutGapS'],
        'xyTriggerDelayS': summary['xyTriggerDelayS'], 'anharmonicityConfigHz': gate.get('Delta2'),
        'acquisitionPhaseRad': parameters['demodPhase'],
        'demodPointStart': parameters['demodPointStart'], 'demodPointLen': parameters['demodPointLen'],
        'captures': captures, 'blocksPerCapture': blocks, 'shotsPerBlock': shots,
        'readoutSegments': [p for p in summary['segments'] if p['channel'] in ('Read in', 'Read out')],
    }
    control_hashes = {name: ASSETS[stage][name] for name in ('plan.json', 'compiled_plan.json')}
    artifacts = [{'name': name, 'sha256': sha} for name, sha in ASSETS[stage].items()]
    return {
        'id': source_id, 'label': 'Q11 幅度 Rabi · ' + ('首测' if stage == 'measure' else '独立复测'),
        'stage': stage, 'workflowId': identity['runId'], 'attemptId': identity['attemptId'],
        'operationId': operation, 'nodeId': identity['nodeId'], 'orderedQubits': ['Q11'],
        'procedureId': PROCEDURE, 'acquiredAt': _date(ACQUISITION_TIMES[stage][1]),
        'startedAt': _date(ACQUISITION_TIMES[stage][0]),
        'chipId': job['config']['Chip']['name'], 'chipVersionId': None,
        'chipVersionStatus': '交付归档未记录芯片版本 ID',
        'planHash': digest(control_hashes), 'artifacts': artifacts, 'controls': controls,
        'quantity': 'iq_mean', 'unit': 'a.u.', 'source': 'Q11 1126 交付归档',
        'axes': [{'name': 'drive_amplitude', 'label': '驱动幅度', 'unit': 'a.u.', 'values': values}],
    }


def sources(root: Path) -> list[dict]:
    from . import qutip_extended_sources
    available = [plan(root, PREFIX + stage) for stage in ASSETS] if _archive(root).exists() else []
    return available + qutip_extended_sources.sources(root)


def validate_pair(calibration: dict, target: dict) -> None:
    if (calibration.get('stage') != 'measure' or target.get('stage') != 'verify'
            or calibration.get('operationId') == target.get('operationId')
            or calibration.get('procedureId') != target.get('procedureId')
            or calibration.get('orderedQubits') != target.get('orderedQubits')
            or calibration.get('chipId') != target.get('chipId')
            or calibration.get('chipVersionId') != target.get('chipVersionId')
            or (not target.get('chipVersionId') and calibration.get('workflowId') != target.get('workflowId'))):
        raise APIError('QUTIP_SOURCE_PAIR_INVALID', '校准须使用首测，独立预测须使用同一芯片和实验的复测操作', 422)


def observations(root: Path, source_id: str, expected_plan: dict) -> dict:
    """Read the observation vault after the caller has registered prediction."""
    if isinstance(source_id, str) and not source_id.startswith(PREFIX):
        from . import qutip_extended_sources
        return qutip_extended_sources.observations(root, source_id, expected_plan)
    current = plan(root, source_id)
    if current != expected_plan:
        raise APIError('QUTIP_EVIDENCE_CHANGED', '采集控制或证据摘要已改变', 409)
    stage = _stage(source_id)
    archive = _archive(root)
    status = json.loads(_read(archive, stage, 'status.json'))
    coords = json.loads(_read(archive, stage, 'axes.json'))
    binary = _read(archive, stage, 'raw_scan.npz')
    scan_values = current['axes'][0]['values']
    points = observed_rows(current, status, coords, binary, [{AXIS: value} for value in scan_values])
    for value, row in zip(scan_values, points, strict=True):
        row['x'] = value
    return {'id': source_id, 'operationId': current['operationId'], 'rawSha256': ASSETS[stage]['raw_scan.npz'],
            'quantity': current['quantity'], 'unit': current['unit'], 'points': points}


def observed_rows(plan, status, coords, binary, expected_coords):
    """Rebuild capture and block identities from the immutable randomized acquisition."""
    import numpy as np

    if (status['mode'] != 'real_hardware' or status['state'] != 'acquired'
            or status['target'] != plan['orderedQubits'][0]
            or _date(status['started']) != plan['startedAt'] or _date(status['ended']) != plan['acquiredAt']):
        raise APIError('QUTIP_OBSERVATION_INVALID', '采集状态与归档登记不一致', 422)
    try:
        with np.load(BytesIO(binary), allow_pickle=False) as raw:
            i, q, block_ids = raw['i'], raw['q'], raw['acquisition_block_index']
    except (OSError, KeyError, ValueError) as exc:
        raise APIError('QUTIP_OBSERVATION_INVALID', '原始 I/Q 数据或分块不完整', 422) from exc
    selected = plan['controls']
    n_blocks = selected['blocksPerCapture']
    n_shots = selected['shotsPerBlock']
    n_captures = selected['captures']
    if (status['points_completed'] != len(coords)
            or status['points_expected'] != n_captures * len(expected_coords)
            or status['shots_per_acquisition'] != n_shots or status['acquisitions_per_point'] != n_blocks
            or i.shape != q.shape or i.shape != (len(coords), 1, n_blocks * n_shots)
            or block_ids.shape != (n_blocks * n_shots,)
            or not np.array_equal(np.unique(block_ids), np.arange(n_blocks))
            or i.dtype.kind not in 'fi' or q.dtype.kind not in 'fi'):
        raise APIError('QUTIP_OBSERVATION_INVALID', 'I/Q 样本与采集块维度不一致', 422)
    masks = [block_ids == j for j in range(n_blocks)]
    if any(np.count_nonzero(mask) != n_shots for mask in masks):
        raise APIError('QUTIP_OBSERVATION_INVALID', '采集块 shot 数与计划不符', 422)
    points = [{'i': None, 'q': None, 'captures': []} for _ in expected_coords]
    seen = set()
    for row, coordinate in enumerate(coords):
        capture, index = coordinate['capture'], coordinate['base_index']
        if (type(capture) is not int or not 0 <= capture < n_captures
                or type(index) is not int or not 0 <= index < len(expected_coords)
                or (capture, index) in seen or coordinate['axes'] != expected_coords[index]):
            raise APIError('QUTIP_OBSERVATION_INVALID', '原始采集坐标与冻结的扫描点不匹配', 422)
        seen.add((capture, index))
        blocks = []
        for block, mask in enumerate(masks):
            ii, qq = i[row, 0, mask], q[row, 0, mask]
            live = np.isfinite(ii) & np.isfinite(qq)
            count = int(live.sum())
            blocks.append({'block': block, 'shots': count, 'plannedShots': n_shots,
                           'i': float(ii[live].mean()) if count else None,
                           'q': float(qq[live].mean()) if count else None})
        points[index]['captures'].append({'capture': capture, 'baseIndex': index,
                                          'archiveRow': row, 'blocks': blocks})
    for point in points:
        point['captures'].sort(key=lambda record: record['capture'])
        valid = [b for c in point['captures'] for b in c['blocks'] if b['shots']]
        shots = sum(b['shots'] for b in valid)
        if shots:
            point.update(i=sum(b['i'] * b['shots'] for b in valid) / shots,
                         q=sum(b['q'] * b['shots'] for b in valid) / shots)
    return points
