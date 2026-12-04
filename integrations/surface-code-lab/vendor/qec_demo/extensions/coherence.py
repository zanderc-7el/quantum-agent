"""Markov T1/T2 Pauli-twirled waiting noise, expressed as independent flips.

This adapter replaces timed waiting depolarization, not gate errors. It preserves
the independent-event estimator; its adjustable parameters are reference-interval
flip probabilities, NOT T1/T2 themselves.
"""
from copy import deepcopy
import hashlib
import math
import pandas as pd
from .device import positive
from ..circuit_editor import prepare_experiment


def coherence_config(value):
    doc = deepcopy(value)
    if not isinstance(doc, dict) or set(doc) - {'enabled', 'source', 'reference_ns', 'default', 'qubits'}:
        raise ValueError('coherence 只接受 enabled/source/reference_ns/default/qubits')
    if not isinstance(doc.get('enabled'), bool):
        raise ValueError('coherence.enabled 必须为布尔值')
    if not doc['enabled']:
        return doc
    if not isinstance(doc.get('source'), str) or not doc['source'].strip():
        raise ValueError('coherence.source 需要说明标定来源')
    positive(doc.get('reference_ns'), 'coherence.reference_ns')
    if 'default' not in doc:
        raise ValueError('coherence.default 需要 T1_ns 和 T2_ns')
    if not isinstance(doc.get('qubits', {}), dict):
        raise ValueError('coherence.qubits 必须是按比特编号索引的对象')
    for values in [doc['default'], *doc.get('qubits', {}).values()]:
        if not isinstance(values, dict) or set(values) != {'T1_ns', 'T2_ns'}:
            raise ValueError('每组 coherence 参数必须恰好包含 T1_ns/T2_ns')
        reference_flips(values['T1_ns'], values['T2_ns'], doc['reference_ns'])
    for q in doc.get('qubits', {}):
        if not isinstance(q, str) or not q.isdecimal() or str(int(q)) != q:
            raise ValueError('coherence.qubits 的键必须为非负整数的标准字符串，例如 "4"')
    return doc


def reference_flips(t1_ns, t2_ns, reference_ns):
    """Independent X/Y rate 1/(4 T1), independent Z rate 1/(2 Tphi).

    Convolving these channels gives Pauli weights
    PX=PY=(1-exp(-t/T1))/4; PZ=(1-2exp(-t/T2)+exp(-t/T1))/4.
    """
    t1 = positive(t1_ns, 'T1_ns')
    t2 = positive(t2_ns, 'T2_ns')
    t = positive(reference_ns, 'reference_ns')
    if t2 > 2*t1:
        raise ValueError('Markov 模型要求 T2 <= 2*T1；请检查标定或模型适用性')
    gamma_phi = max(0., 1/t2 - 1/(2*t1))
    xy = -math.expm1(-t/(2*t1))/2
    z = -math.expm1(-t*gamma_phi)/2
    if xy >= .5 or z >= .5 or xy == 0:
        raise ValueError('参考时长造成概率数值饱和或下溢，请调整 reference_ns')
    return xy, z


def apply_coherence(source, schedule, settings):
    """Replace each timed wait by X/Y/Z flips at the same circuit location.

    X keeps the old site ID; Y/Z are appended deterministically at that same
    insertion point (including synthetic idle instructions). All three use the
    original wait duration exactly once. Gate and readout channels are untouched.
    """
    draft = prepare_experiment(source)
    cfg = coherence_config(settings)
    if not cfg['enabled']:
        return draft, pd.DataFrame()
    if draft.document.get('coherence'):
        raise ValueError('请从未应用 coherence 的草稿重新构建')
    if draft.document.get('device_timing', {}).get('device', {}).get('mode') != 'timed':
        raise ValueError('coherence 需要 device.mode=timed')
    known = {q for row in draft.document['operations'] for q in row['qubits']}
    if set(map(int, cfg.get('qubits', {}))) - known:
        raise ValueError('coherence.qubits 含电路不存在的比特')
    sites = draft.noise_sites().set_index('site_id')
    parameters = draft.document['hardware']['parameters']
    rows, generated = [], set()
    for wait in schedule.waits.to_dict('records'):
        sid, q = wait['site_id'], wait['qubit']
        site = sites.loc[sid]
        values = cfg.get('qubits', {}).get(str(q), cfg['default'])
        xy, z = reference_flips(values['T1_ns'], values['T2_ns'], cfg['reference_ns'])
        names = [f'p_coherence_xy_q{q}', f'p_coherence_z_q{q}']
        for name, value in zip(names, [xy, z]):
            if name in parameters and name not in generated:
                raise ValueError(f'保留的 coherence 参数名已存在：{name}')
            if value:
                parameters[name] = dict(value=value,
                    meaning=f'{cfg["reference_ns"]:g} ns 内独立翻转概率；xy 同时控制 X/Y；不是 T1/T2 导数')
                generated.add(name)
        duration = wait['duration_ns']/cfg['reference_ns']
        patch = dict(channel='flip', axis='X', parameter=names[0], constant=None,
                     duration=duration, role='idle', enabled=True)
        draft.document['noise_overrides'].setdefault(sid, {}).update(patch)
        companions = []
        for axis, name, value in [('Y', names[0], xy), ('Z', names[1], z)]:
            identity = 'ns_'+hashlib.sha256(f'{sid}|coherence|{axis}'.encode()).hexdigest()[:12]
            # extra_after_site is deliberately different from an operation anchor:
            # old idle sites can be generated at a synthetic I, not a physical op.
            draft.document['noise_additions'].append(dict(site_id=identity,
                operation_id=site.operation_id, after_site_id=sid, qubits=[q],
                channel='flip', axis=axis, role='idle', category=site.category,
                parameter=name if value else None, constant=None if value else 0.,
                placement=site.placement, duration=duration))
            companions.append(identity)
        effective_xy = -math.expm1(-wait['duration_ns']/(2*values['T1_ns']))/2
        effective_z = -math.expm1(-wait['duration_ns']*(1/values['T2_ns']-1/(2*values['T1_ns'])))/2
        rows.append(dict(site_id=sid, y_site_id=companions[0], z_site_id=companions[1],
            qubit=q, category=site.category, duration_ns=wait['duration_ns'],
            reference_ns=cfg['reference_ns'], **values, parameter_xy=names[0],
            parameter_z=names[1] if z else None, reference_xy=xy, reference_z=z,
            event_xy=effective_xy, event_z=effective_z, source=cfg['source']))
    draft.document['coherence'] = cfg
    draft.document['hardware']['coherence'] = deepcopy(cfg)
    draft.document['hardware'].setdefault('noise_notes', {})['coherence'] = (
        'Waiting only: Pauli-twirled exponential Markov T1/T2. Independent X/Y share '
        'p_coherence_xy; Z uses p_coherence_z. Derivatives are reference probabilities, '
        'not T1/T2. No heating, leakage, measurement-induced excess dephasing or gate damping added.')
    return draft, pd.DataFrame(rows)
