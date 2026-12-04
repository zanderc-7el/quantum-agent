"""从同一份理想 Stim 电路插入噪声，并记录每个等价独立事件的参数来源。

去极化采用精确的独立 Pauli 产品表示，不把 p/3、p/15 当作独立概率。
native 是用于展示/直接采样的紧凑电路；event_circuit 是由同一次插入生成的等价电路。
"""
from dataclasses import dataclass, field, asdict
from itertools import product
import numpy as np
import pandas as pd
import stim
from .hardware import load_hardware, read_object


@dataclass
class NoiseRules:
    """四类操作的参数名；None 表示该类操作理想。gate_parameters 可按门名覆盖。

    示例 NoiseRules(gate_parameters={'CZ': 'p_cz', 'H': 'p_h'})。
    默认 p_2q 是有效双比特通道概率，不自动把硬件 CZ 的指标套到 CX 上。
    """
    one_qubit: str | None = 'p_1q'
    two_qubit: str | None = 'p_2q'
    measure: str | None = 'p_measure'
    reset: str | None = 'p_reset'
    gate_parameters: dict = field(default_factory=dict)
    idle: str | None = None
    idle_durations: list | None = None
    measurement_idle: str | None = None



    def to_dict(self):
        return asdict(self)


def load_rules(source=None):
    if source is None:
        return NoiseRules()
    if isinstance(source, NoiseRules):
        return NoiseRules(**source.to_dict())
    return NoiseRules(**read_object(source))


def operation_identity(op):
    return op.tag.removeprefix('editor:').split('|', 1)[0]


def wait_duration(op):
    marker = 'qec_wait_duration='
    if marker not in op.tag:
        return None
    value = float(op.tag.split(marker, 1)[1])
    if op.name != 'I' or not np.isfinite(value) or value <= 0:
        raise ValueError('显式等待必须为带有限正时长的 I 操作')
    return value


def validate_schedule(ideal, rules):
    # Unticked legacy circuits with no idle rules are sequential Stim programs.
    # Once ticks or idle timing are used, each slice must be a parallel layer.
    flat = ideal.flattened()
    if not flat.num_ticks and rules.idle is None and rules.measurement_idle is None:
        return
    busy = set()
    annotations = {'QUBIT_COORDS','DETECTOR','OBSERVABLE_INCLUDE','SHIFT_COORDS'}
    for op in flat:
        if op.name == 'TICK':
            busy.clear()
        elif op.name not in annotations:
            qs = [t.value for t in op.targets_copy() if t.is_qubit_target]
            if len(qs) != len(set(qs)) or busy.intersection(qs):
                raise ValueError('同一时间片重复操作比特；请加入 TICK 或用 new_tick=True')
            busy.update(qs)


def schedule_idle(ideal, rules):
    """TICK 分隔并行时间片；未操作的已启用比特在片末经历 idle。

    durations 按展开后的非空操作片排列，单位是 idle 概率的参考时长。
    当前操作占据整个时间片；不会从门名称猜测硬件持续时间。
    measurement_idle 为整个测量/MR 窗口的独立等效概率，替代该片普通 idle，
    不再乘 idle_durations；最终读出后不对不再使用的比特加测量等待噪声。
    """
    validate_schedule(ideal, rules)
    if rules.idle is None:
        if rules.idle_durations is not None:
            raise ValueError('idle_durations 需要启用 idle 参数')
        if rules.measurement_idle is None:
            return ideal
    pieces, current = [], []
    for op in ideal.flattened():
        if op.name == 'TICK':
            pieces.append((current, op)); current = []
        else:
            current.append(op)
    pieces.append((current, False))
    annotations = {'QUBIT_COORDS','DETECTOR','OBSERVABLE_INCLUDE','SHIFT_COORDS'}
    occupied = [{t.value for op in ops if op.name not in annotations
                 for t in op.targets_copy() if t.is_qubit_target} for ops, _ in pieces]
    count = sum(bool(q) for q in occupied)
    durations = [1.] * count if rules.idle_durations is None else list(rules.idle_durations)
    if len(durations) != count or any(isinstance(t, bool) or not np.isfinite(t) or t < 0 for t in durations):
        raise ValueError(f'idle_durations 需要 {count} 个非负有限时长，每个非空操作片一项')
    # 测量等待只施加给后面还参与操作的等待比特；最终读出后不人为增加尾部噪声。
    future, later = [set() for _ in pieces], set()
    for j in reversed(range(len(pieces))):
        future[j] = later.copy()
        later.update(occupied[j])
    result, enabled, index = stim.Circuit(), set(), 0
    for piece_index, ((ops, tick), busy) in enumerate(zip(pieces, occupied)):
        for op in ops:
            result.append(op)
        if busy:
            enabled.update(busy)
            duration = float(durations[index]); index += 1
            waits = [wait_duration(op) for op in ops if wait_duration(op) is not None]
            if waits:
                physical = [op for op in ops if op.name not in annotations]
                if len(waits) != len(physical) or len(set(waits)) != 1:
                    raise ValueError('显式等待需要独占时间片且时长一致')
                duration = waits[0]
            waiting = sorted(enabled-busy)
            measuring = any(op.name in ('M', 'MX', 'MY', 'MR', 'MRX', 'MRY') for op in ops)
            if measuring and rules.measurement_idle is not None:
                waiting = sorted(set(waiting) & future[piece_index])
                if waiting:
                    result.append('I', waiting, tag='qec_measurement_idle')
            elif rules.idle is not None and duration and waiting:
                result.append('I', waiting, tag=f'qec_idle_duration={duration}')
        if tick:
            result.append(tick)
    return result


def event_probability(p, channel):
    """返回独立事件概率 w 与 dw/dp；用于独立 Pauli 表示，非图分解近似。"""
    if channel == 'flip':
        return p, 1.0
    k = 1 if channel == 'depolarize1' else 2
    count = 4**k - 1
    a = 4**k / count
    exponent = 1 / (4**k / 2)
    u = 1 - a*p
    if u <= 0:
        raise ValueError(f'{channel} 的 Diff 精确独立表示要求概率 < {1/a:g}')
    # expm1/log1p 对很小的 p 比直接相减稳定。
    w = -np.expm1(exponent * np.log1p(-a*p)) / 2
    return float(w), float(exponent*a/2 * u**(exponent-1))


@dataclass
class NoisyCircuit:
    circuit: object
    event_circuit: object | None
    events: pd.DataFrame
    hardware: object
    rules: NoiseRules
    diff_unavailable: str | None = None
    sites: object | None = None


def add_noise(ideal, hardware=None, rules=None, *, edit_plan=None):
    """给无噪声 Stim Circuit 添加噪声。支持单/双比特 Clifford 门及 R/RX/RY、M/MX/MY、MR 等。

    不猜测 MPP、反馈、已有噪声、空闲时长的语义；不支持的指令给出明确报错。
    重复块展开，以确保每个事件有稳定位置编号。原电路不被修改。
    """
    hardware, rules = load_hardware(hardware), load_rules(rules)
    native, expanded = stim.Circuit(), stim.Circuit()
    rows, unsupported = [], []
    from .noise_editor import NoiseContext
    context = NoiseContext(edit_plan) if edit_plan is not None else None
    measurements = {'M': 'Z', 'MX': 'X', 'MY': 'Y', 'MR': 'Z', 'MRX': 'X', 'MRY': 'Y'}
    resets = {'R': 'Z', 'RX': 'X', 'RY': 'Y'}
    annotations = {'TICK', 'QUBIT_COORDS', 'DETECTOR', 'OBSERVABLE_INCLUDE', 'SHIFT_COORDS'}

    def insert(parameter, channel, qubits, axis='X', location=0, duration=1., role='gate', placement='after', added=None):
        if parameter is None and added is None:
            return
        site = context.resolve(parameter, channel, qubits, axis, duration, role, placement, added=added) if context else None
        if site is not None:
            parameter, channel, axis, duration, role = [site[k] for k in ('parameter','channel','axis','duration','role')]
            if channel in ('pauli1', 'pauli2'):
                from .custom_noise import PauliChannel
                custom = PauliChannel(site['pauli_probabilities'])
                if custom.width != len(qubits):
                    raise ValueError('Pauli 通道与位置比特数不匹配')
                site['reference_p'] = custom.error_probability
                site['p'] = custom.error_probability if site['enabled'] else 0.
                if site['enabled']:
                    native.append(f'PAULI_CHANNEL_{custom.width}', qubits, custom.stim_arguments)
                    unsupported.append('自定义 Pauli 表不使用独立事件 score；分类梯度请使用 run_noise_diff/run_local_noise')
                for extra in context.after_site(site['site_id']):
                    if extra['site_id'] in context.seen:
                        raise ValueError('噪声位置依赖重复或循环')
                    insert(extra['parameter'], extra['channel'], extra['qubits'], extra['axis'],
                           location=location, role=extra['role'], placement=extra['placement'], added=extra)
                return
            if not site['enabled']:
                site['p'] = 0.
                site['reference_p'] = hardware.values[parameter] if parameter is not None else site['constant']
                return
        if parameter is not None and parameter not in hardware.values:
            raise ValueError(f'电路需要 {parameter}，但硬件配置未提供；请补充或明确禁用对应规则')
        p = hardware.values[parameter] if parameter is not None else site['constant']
        if site is not None: site['reference_p'] = p
        chain = 1.
        if role == 'idle' and parameter is not None:
            # Time composition of a Pauli flip differs from depolarization.
            factor = 2. if channel == 'flip' else 4./3. if channel == 'depolarize1' else 16./15.
            if not 0 <= p < 1/factor:
                raise ValueError(f'idle {channel} 参考概率必须在 [0, {1/factor:g})')
            chain = duration * (1-factor*p)**(duration-1)
            p = -np.expm1(duration*np.log1p(-factor*p))/factor
        native.append({'flip': axis+'_ERROR', 'depolarize1': 'DEPOLARIZE1',
                       'depolarize2': 'DEPOLARIZE2'}[channel], qubits, p)
        if site is not None: site['p'] = p
        try:
            w, derivative = event_probability(p, channel)
            derivative *= chain
            if parameter is None: derivative = 0.
        except ValueError as exc:
            unsupported.append(str(exc))
            w, derivative = 0.01, float('nan')
        paulis = [axis] if channel == 'flip' else [
            ''.join(chars) for chars in product('IXYZ', repeat=len(qubits)) if any(c != 'I' for c in chars)]
        for pauli in paulis:
            tag = f'e{len(rows):06d}'
            targets = [getattr(stim, 'target_'+a.lower())(int(q)) for a, q in zip(pauli, qubits) if a != 'I']
            expanded.append('E', targets, w, tag=tag)
            row = dict(event=tag, parameter=parameter, channel=channel, probability=w if np.isfinite(derivative) else float('nan'),
                             derivative=derivative, instruction=location, qubits=','.join(map(str, qubits)),
                             pauli=pauli, role=role, duration=duration)
            if site is not None:
                row.update({k:site[k] for k in ('site_id','operation_id','round','tick','category','placement','p','reference_p')})
            rows.append(row)

        if site is not None:
            for extra in context.after_site(site['site_id']):
                if extra['site_id'] in context.seen:
                    raise ValueError('噪声位置依赖重复或循环')
                insert(extra['parameter'], extra['channel'], extra['qubits'], extra['axis'],
                       location=location, role=extra['role'], placement=extra['placement'], added=extra)

    def extras(placement):
        if context:
            for extra in context.extras(placement):
                insert(extra['parameter'], extra['channel'], extra['qubits'], extra['axis'],
                       location=context.instruction, role='extra', placement=placement, added=extra)

    for location, instruction in enumerate(schedule_idle(ideal, rules).flattened()):
        if context: context.enter(instruction, location)
        name, targets = instruction.name, instruction.targets_copy()
        if name in annotations:
            native.append(instruction)
            expanded.append(instruction)
            continue
        if any(not t.is_qubit_target for t in targets):
            raise ValueError(f'暂不支持 {name} 的反馈/Pauli 组合目标；请使用无反馈的单/双比特操作')
        qubits = [t.value for t in targets]
        extras('before')
        explicit_wait = wait_duration(instruction)
        if explicit_wait is not None:
            if rules.idle is None:
                raise ValueError('显式等待需要启用 rules.idle')
            native.append(instruction)
            expanded.append(instruction)
            for q in qubits:
                insert(rules.idle, 'depolarize1', [q], location=location, duration=explicit_wait, role='idle')
            extras('after')
            continue
        if name == 'I' and instruction.tag == 'qec_measurement_idle':
            for target in targets:
                q = target.value
                insert(rules.measurement_idle, 'depolarize1', [q], location=location,
                       role='measurement_idle')
            continue
        if name == 'I' and instruction.tag.startswith('qec_idle_duration='):
            duration = float(instruction.tag.split('=', 1)[1])
            for q in qubits:
                insert(rules.idle, 'depolarize1', [q], location=location, duration=duration, role='idle')
            continue
        if name in measurements:
            if any(instruction.gate_args_copy()):
                raise ValueError('输入电路已经含测量噪声；请提供理想电路，避免重复加噪声')
            # M(p) 只翻转记录，保持测量后的量子态语义；中途再次测量也不会混同物理翻转。
            for target in targets:
                q = target.value
                parameter = rules.measure
                site = context.resolve(parameter, 'flip', [q], 'record_flip', 1., 'measure', 'record') if context and parameter is not None else None
                if site is not None: parameter = site['parameter']
                p = hardware.values[parameter] if parameter is not None else (site['constant'] if site else 0.)
                if site is not None:
                    site['reference_p'] = p
                    if not site['enabled']: p = 0.
                    site['p'] = p
                native.append(name, [target], p)
                if (parameter is None and site is None) or (site is not None and not site['enabled']):
                    expanded.append(name, [target], p)
                else:
                    tag = f'e{len(rows):06d}'
                    expanded.append(name, [target], p, tag=tag)
                    row = dict(event=tag, parameter=parameter, channel='flip', probability=p,
                               derivative=1.0 if parameter else 0., instruction=location, qubits=str(q), pauli='record_flip',
                               role='measure' if context else 'gate', duration=1.0)
                    if site is not None:
                        row.update({k:site[k] for k in ('site_id','operation_id','round','tick','category','placement','p','reference_p')})
                    rows.append(row)
                if name.startswith('MR'):
                    axis = 'Z' if measurements[name] == 'X' else 'X'
                    insert(rules.reset, 'flip', [q], axis, location, role='reset' if context else 'gate')
        elif name in resets:
            native.append(instruction)
            expanded.append(instruction)
            axis = 'Z' if resets[name] == 'X' else 'X'
            for q in qubits:
                insert(rules.reset, 'flip', [q], axis, location, role='reset' if context else 'gate')
        else:
            data = stim.gate_data(name)
            if not data.is_unitary or not (data.is_single_qubit_gate or data.is_two_qubit_gate):
                raise ValueError(f'暂不支持指令 {name}；已有噪声不能再次注入，MPP/空闲噪声需专门规则')
            native.append(instruction)
            expanded.append(instruction)
            width = 1 if data.is_single_qubit_gate else 2
            parameter = rules.gate_parameters.get(name, rules.one_qubit if width == 1 else rules.two_qubit)
            for offset in range(0, len(qubits), width):
                insert(parameter, f'depolarize{width}', qubits[offset:offset+width], location=location)
        extras('after')
    columns = ['event', 'parameter', 'channel', 'probability', 'derivative', 'instruction', 'qubits', 'pauli', 'role', 'duration']
    if context:
        columns += ['site_id','operation_id','round','tick','category','placement','p','reference_p']
    return NoisyCircuit(native, None if unsupported else expanded, pd.DataFrame(rows, columns=columns),
                        hardware, rules, '; '.join(sorted(set(unsupported))) or None,
                        context.finish() if context else None)
