"""Locally registered pair acquisitions. Control manifests contain no results."""
import hashlib
import json
import re

from .common import APIError, checked_path, digest, number
from .qutip_experiments import coordinate_key, exploratory_plan, grid


PREFIX = 'pair-archive-'


def _read(directory, name, sha=None):
    path = checked_path(directory / name, parent=directory)
    try:
        raw = path.read_bytes()
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError('file size')
        if sha is not None and hashlib.sha256(raw).hexdigest() != sha:
            raise APIError('QUTIP_EVIDENCE_CHANGED', f'双比特证据摘要改变 · {name}', 409)
        return json.loads(raw)
    except (OSError, ValueError) as exc:
        raise APIError('QUTIP_PAIR_ARCHIVE_INVALID', f'无法读取双比特归档 · {name}', 422) from exc


def _directory(root, source_id):
    suffix = source_id.removeprefix(PREFIX)
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', suffix):
        raise APIError('QUTIP_SOURCE_UNKNOWN','双比特来源编号无效',404)
    archive = checked_path(root / 'data/qutip-pair-archives', parent=root)
    return checked_path(archive / suffix, parent=archive)


def _sha(value):
    return isinstance(value,str) and bool(re.fullmatch('[0-9a-f]{64}', value))


def plan(root, source_id):
    directory = _directory(root,source_id)
    source = _read(directory,'plan.json')
    if not isinstance(source,dict) or source.get('schema') != 'qcal-qutip-pair-plan/1':
        raise APIError('QUTIP_PAIR_ARCHIVE_INVALID','双比特控制清单格式无效',422)
    verified_axes = exploratory_plan(source)
    required = ('chipId','chipVersionId','workflowId','attemptId','operationId','acquiredAt','routeId')
    if (source.get('stage') not in ('measure','verify') or len(verified_axes['orderedQubits']) != 2
            or not all(isinstance(source.get(name),str) and source[name] for name in required)
            or not all(_sha(source.get(name)) for name in ('rawSha256','readoutSha256'))
            or not isinstance(source.get('controls'),dict) or not isinstance(source.get('readoutContext'),dict)):
        raise APIError('QUTIP_PAIR_ARCHIVE_INVALID','缺少有序比特对、芯片版本、采集回执、控制配置或联合读出证据',422)
    clean = {key: source[key] for key in (*required,'stage','rawSha256','readoutSha256','readoutContext')}
    controls = source['controls']
    needed = {'pair_conditional_ramsey':('analysisPhaseRad','zzHz'),
              'pair_exchange':('couplingHz','pairDetuningHz'),
              'pair_cz':('couplingHz','pairDetuningHz','fluxHzPerAU')}[verified_axes['procedureId']]
    if not all(number(controls.get(key)) for key in needed):
        raise APIError('QUTIP_PAIR_ARCHIVE_INVALID','控制清单缺少对应方法的哈密顿量参数或分析相位',422)
    return {**verified_axes, **clean, 'controls':controls,'id':source_id,'planHash':digest(source),
            'source':'local_pair_archive','missingData':[],'artifacts':[
                {'name':'raw.json','sha256':source['rawSha256']},
                {'name':'joint-readout.json','sha256':source['readoutSha256']}]}


def sources(root):
    archive = checked_path(root / 'data/qutip-pair-archives', parent=root)
    if not archive.is_dir():
        return [], []
    registered, issues = [], []
    for folder in sorted(archive.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            continue
        source_id = PREFIX+folder.name
        try:
            missing = [name for name in ('plan.json','raw.json','joint-readout.json') if not (folder/name).is_file()]
            if missing:
                raise APIError('QUTIP_PAIR_ARCHIVE_INCOMPLETE','缺少 '+ '、'.join(missing),422)
            registered.append(plan(root,source_id))
        except APIError as error:
            issues.append({'id':source_id,'code':error.code,'reason':str(error)})
    return registered, issues


def observations(root, frozen):
    import numpy as np
    from .science_comparison import timestamp

    directory = _directory(root,frozen['id'])
    if frozen != plan(root,frozen['id']):
        raise APIError('QUTIP_EVIDENCE_CHANGED','已冻结双比特执行计划发生改变',409)
    calibration = _read(directory,'joint-readout.json',frozen['readoutSha256'])
    if (calibration.get('schema') != 'qcal-qutip-joint-readout/1'
            or calibration.get('readoutContext') != frozen['readoutContext']
            or calibration.get('orderedQubits') != frozen['orderedQubits']
            or calibration.get('chipVersionId') != frozen['chipVersionId']
            or not calibration.get('evidence') or calibration.get('operationId') in (None, frozen['operationId'])
            or not timestamp(calibration.get('validFrom')) <= timestamp(frozen['acquiredAt']) <= timestamp(calibration.get('validUntil'))):
        raise APIError('QUTIP_PAIR_READOUT_INVALID','独立联合读出的有序比特、有效期、设备配置或证据不匹配',422)
    labels = calibration.get('stateLabels')
    matrix = np.array(calibration.get('confusionMatrix'), dtype=float)
    if (labels not in (['00','01','10','11'], [f'{a}{b}' for a in range(3) for b in range(3)])
            or matrix.shape != (len(labels),len(labels)) or not np.isfinite(matrix).all()
            or np.min(matrix) < 0 or not np.allclose(matrix.sum(axis=0),1) or np.linalg.cond(matrix) > 100):
        raise APIError('QUTIP_PAIR_READOUT_INVALID','联合读出矩阵的位序、归一化或条件数无效',422)
    raw = _read(directory,'raw.json',frozen['rawSha256'])
    if not isinstance(raw,dict) or raw.get('operationId') != frozen['operationId'] or not isinstance(raw.get('points'),list):
        raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','原始采集缺少匹配的操作编号或网格点',422)
    valid = set(map(coordinate_key,grid(frozen)))
    points = {}
    method = frozen['procedureId']
    quantity = {'pair_exchange':'p01','pair_conditional_ramsey':'p1Control1','pair_cz':'conditionalPhaseRad'}[method]
    unit = 'rad' if method == 'pair_cz' else 'probability'
    for row in raw['points']:
        x = row.get('coordinate')
        key = coordinate_key(x)
        if key not in valid or key in points or not isinstance(row.get('captures'),list) or not row['captures']:
            raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','坐标、采集身份或重复点与冻结网格不一致',422)
        values = []
        ids = set()
        for capture in row['captures']:
            capture_id = capture.get('capture')
            if type(capture_id) is not int or capture_id < 0 or capture_id in ids:
                raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','重复采集缺少唯一编号',422)
            ids.add(capture_id)
            if method == 'pair_cz':
                phase = capture.get('conditionalPhaseRad')
                if not number(phase) or not capture.get('phaseFitEvidence'):
                    raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','CZ 条件相位缺少相位拟合来源',422)
                values.append(phase)
                continue
            counts = capture.get('counts')
            if (not isinstance(counts,list) or len(counts) != len(labels) or
                    not all(type(n) is int and n >= 0 for n in counts) or not sum(counts)):
                raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','联合读出计数不完整',422)
            populations = np.linalg.solve(matrix,np.asarray(counts)/sum(counts))
            if np.min(populations) < -0.05 or np.max(populations) > 1.05:
                raise APIError('QUTIP_PAIR_READOUT_INVALID','联合读出修正超出有效范围',422)
            if method == 'pair_exchange':
                values.append(float(populations[labels.index('01')]))
            else:
                if capture.get('controlState') != 1:
                    raise APIError('QUTIP_PAIR_OBSERVATION_INVALID','目标观测缺少控制位 |1⟩ 的准备记录',422)
                values.append(float(sum(populations[labels.index(state)] for state in labels if state[1] == '1')))
        value = float(np.angle(np.mean(np.exp(1j*np.asarray(values))))) if method == 'pair_cz' else float(np.mean(values))
        points[key] = {'x':x,'value':value,'unit':unit,'quantity':quantity,'captures':row['captures']}
    return {'id':frozen['id'],'rawSha256':frozen['rawSha256'],'quantity':quantity,'unit':unit,'points':list(points.values())}
