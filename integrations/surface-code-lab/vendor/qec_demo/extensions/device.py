"""Barrier-preserving timing and waiting-noise adapter for editable circuits.

No pulse scheduling or automatic reordering is performed. All physical gates
within a TICK layer start together. Short gates acquire a trailing idle gap.
"""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import math
import pandas as pd
from ..circuit_editor import ANNOTATIONS, MEASUREMENTS, prepare_experiment, one_instruction
from ..noise import load_rules, validate_schedule, wait_duration


def positive(value, label, *, zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (value == 0 and not zero):
        raise ValueError(f'{label} 必须为有限{"非负" if zero else "正"}数')
    return float(value)


@dataclass
class DeviceSpec:
    """All physical times are nanoseconds; probability references are explicit."""
    document: dict

    @classmethod
    def from_dict(cls, value):
        doc = deepcopy(value)
        allowed = {'schema', 'name', 'mode', 'gate_durations_ns', 'operation_durations_ns',
                   'idle_reference_ns', 'measurement_idle_reference_ns', 'couplings', 'source'}
        if set(doc) - allowed:
            raise ValueError(f'未知设备字段 {sorted(set(doc)-allowed)}')
        if doc.get('schema') != 'qec_device_v1' or doc.get('mode') not in ('legacy', 'timed'):
            raise ValueError('设备需要 schema=qec_device_v1 和 mode=legacy/timed')
        for key in ('idle_reference_ns', 'measurement_idle_reference_ns'):
            positive(doc[key], key)
        if not doc.get('source'):
            raise ValueError('device.source 需要说明设备参数来源')
        for key in ('gate_durations_ns', 'operation_durations_ns'):
            for name, value in doc.get(key, {}).items():
                positive(value, f'{key}.{name}', zero=True)
        couplings = doc.get('couplings')
        if couplings is not None:
            for pair in couplings:
                if len(pair) != 2 or len(set(pair)) != 2 or any(isinstance(q,bool) or not isinstance(q,int) or q < 0 for q in pair):
                    raise ValueError('couplings 需要不同非负整数比特组成的边')
        return cls(doc)

    def duration(self, operation):
        overrides = self.document.get('operation_durations_ns', {})
        if operation['operation_id'] in overrides:
            return float(overrides[operation['operation_id']])
        wait = wait_duration(one_instruction(operation['text']))
        if wait is not None:
            return wait * self.document['idle_reference_ns']
        name = operation['name']
        if name not in self.document['gate_durations_ns']:
            raise ValueError(f'未提供 {name} 的持续时间；不能从其他门推测')
        return float(self.document['gate_durations_ns'][name])


@dataclass
class Schedule:
    operations: pd.DataFrame
    waits: pd.DataFrame
    layers: pd.DataFrame


def build_schedule(source, device):
    """Construct explicit timing without changing operation IDs or barriers.

    Active lifetimes end at the last physical operation on each qubit. A
    measurement layer uses the separate measurement-window idle reference for
    all surviving wait gaps. MR duration includes the entire measurement/reset.
    """
    draft = prepare_experiment(source)
    device = DeviceSpec.from_dict(device.document if isinstance(device, DeviceSpec) else device)
    rules = load_rules(draft.document['rules'])
    validate_schedule(draft.ideal_circuit(), rules)
    pieces, physical, tick = [], [], 0
    for row in draft.document['operations']:
        if row['name'] == 'TICK':
            pieces.append((tick, physical)); physical = []; tick += 1
        elif row['name'] not in ANNOTATIONS:
            physical.append(row)
    pieces.append((tick, physical))
    known = {r['operation_id'] for _, rows in pieces for r in rows}
    stale = set(device.document.get('operation_durations_ns', {})) - known
    if stale:
        raise ValueError(f'时长覆盖引用已失效的操作 ID：{sorted(stale)}')
    edges = device.document.get('couplings')
    edges = None if edges is None else {tuple(sorted(pair)) for pair in edges}
    last_use = {q: t for t, rows in pieces for r in rows for q in r['qubits']}
    active, elapsed, ops, gaps, layers = set(), 0., [], [], []
    for t, rows in pieces:
        if not rows:
            continue
        busy = set()
        for r in rows:
            qs = set(r['qubits'])
            if busy & qs:
                raise ValueError('设备时序要求每个 TICK 内比特占用不重叠')
            busy.update(qs)
            if len(qs) == 2 and edges is not None and tuple(sorted(qs)) not in edges:
                raise ValueError(f'设备不支持 {r["name"]} 的连接 {sorted(qs)}')
        active.update(busy)
        durations = {r['operation_id']: device.duration(r) for r in rows}
        span = max(durations.values())
        measuring = any(r['name'] in MEASUREMENTS for r in rows)
        category = 'measurement_idle' if measuring else 'idle'
        reference = device.document['measurement_idle_reference_ns' if measuring else 'idle_reference_ns']
        owner = {q: r for r in rows for q in r['qubits']}
        for r in rows:
            duration = durations[r['operation_id']]
            ops.append(dict(operation_id=r['operation_id'], name=r['name'], qubits=','.join(map(str,r['qubits'])),
                tick=t, round=r['round'], start_ns=elapsed, end_ns=elapsed+duration, duration_ns=duration))
        for q in sorted(active):
            if last_use[q] <= t:
                continue  # No artificial post-final-measurement storage noise.
            r = owner.get(q)
            explicit = r is not None and wait_duration(one_instruction(r['text'])) is not None
            offset = 0. if r is None or explicit else durations[r['operation_id']]
            gap = span-offset
            if gap > 0:
                anchor = (r or rows[-1])['operation_id']
                gaps.append(dict(tick=t, round=(r or rows[-1])['round'], qubit=q,
                    operation_id=anchor, start_ns=elapsed+offset, end_ns=elapsed+span,
                    duration_ns=gap, reference_ns=reference, duration=gap/reference, category=category))
        layers.append(dict(tick=t,start_ns=elapsed,end_ns=elapsed+span,duration_ns=span,measurement_window=measuring))
        elapsed += span
    return Schedule(pd.DataFrame(ops, columns=['operation_id','name','qubits','tick','round','start_ns','end_ns','duration_ns']),
        pd.DataFrame(gaps, columns=['tick','round','qubit','operation_id','start_ns','end_ns','duration_ns','reference_ns','duration','category']),
        pd.DataFrame(layers, columns=['tick','start_ns','end_ns','duration_ns','measurement_window']))


def apply_device_timing(source, device):
    """Return a detached draft plus timing tables. Never mutate the input.

    The legacy compiler still owns sampling/Jacobians. Only site bindings and
    reference durations change. Existing idle site IDs survive where applicable.
    New shorter-gate waits get deterministic IDs. Reapply to the original draft,
    not to an already timed draft, to avoid stale timing metadata.
    """
    draft = prepare_experiment(source)
    device = DeviceSpec.from_dict(device.document if isinstance(device, DeviceSpec) else device)
    if 'device_timing' in draft.document:
        raise ValueError('请从未应用设备时序的草稿重新构建，避免叠加或过期时序')
    schedule = build_schedule(draft, device)
    if device.document['mode'] == 'legacy':
        return draft, schedule
    sites = draft.noise_sites()
    waiting = sites[sites.role.isin(['idle','measurement_idle'])]
    # Local waiting edits must be applied after timing so their interpretation is explicit.
    if waiting.modified.any():
        raise ValueError('请先应用设备时序，再修改局部等待噪声')
    by_position = {(int(r.tick),int(r.qubits)):r.site_id for r in waiting.itertuples()}
    for sid in waiting.site_id:
        draft.document['noise_overrides'].setdefault(sid,{})['enabled'] = False
    bindings = []
    for row in schedule.waits.to_dict('records'):
        category = row['category']
        parameter = draft.document['rules']['measurement_idle' if category=='measurement_idle' else 'idle']
        if parameter is None:
            raise ValueError(f'设备时序存在 {category} 等待区间，需要显式提供该噪声参数（可设为 0）')
        sid = by_position.get((row['tick'],row['qubit']))
        patch = dict(enabled=True, parameter=parameter, constant=None, duration=row['duration'],
                     role='idle', category=category)
        if sid is None:
            key = f'{row["operation_id"]}|device_wait|{row["qubit"]}|{category}'
            sid = 'ns_'+hashlib.sha256(key.encode()).hexdigest()[:12]
            draft.document['noise_additions'].append(dict(site_id=sid,operation_id=row['operation_id'],
                qubits=[row['qubit']],channel='depolarize1',axis='X',placement='after',**patch))
        else:
            draft.document['noise_overrides'].setdefault(sid,{}).update(patch)
        bindings.append(dict(row,site_id=sid,parameter=parameter))
    schedule.waits = pd.DataFrame(bindings, columns=list(schedule.waits.columns)+['site_id','parameter'])
    draft.document['device_timing'] = dict(schema='qec_timing_v1',device=deepcopy(device.document),
        operations=schedule.operations.to_dict('records'),waits=schedule.waits.to_dict('records'),
        convention='barrier_aligned; gates start together; Pauli waiting noise at interval end; no gate-duration derivatives')
    hardware = draft.document['hardware']
    hardware['device_timing'] = deepcopy(device.document)
    notes = hardware.setdefault('noise_notes',{})
    notes['timing'] = 'Explicit barrier-aligned device timing; shorter gates have trailing waits; probabilities use the declared reference durations.'
    for rule, key in [('idle','idle_reference_ns'),('measurement_idle','measurement_idle_reference_ns')]:
        parameter = draft.document['rules'][rule]
        if parameter is not None:
            notes[parameter] = f'Effective depolarizing probability per {device.document[key]:g} ns reference interval; not exact amplitude damping.'
    if 'paper_alignment' in hardware:
        hardware['paper_alignment']['implementation_choices'] = 'Local H/CZ circuit with explicit device timing and position bindings; see device_timing and calibration provenance.'
        hardware['paper_alignment']['limitation'] = 'Device-aware local extension, not a pointwise reproduction of the paper or an exact T1 model.'
    return draft, schedule
