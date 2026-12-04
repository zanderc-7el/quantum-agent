"""新实验主入口：build_experiment → run_experiment / run_experiments。

统计和文件保存分离；只有 run_experiments 指定 output_dir 时自动导出。
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from importlib import metadata
from pathlib import Path
import hashlib
import json
import re
import time
import warnings
import numpy as np
import pandas as pd
import stim
from .hardware import load_hardware
from .noise import add_noise, load_rules
from .circuit_model import compile_score_model
from .estimators import binary_rate


DEFAULT_CASES = [
    {'name': 'rotated_d3', 'layout': 'rotated', 'distance': 3, 'rounds': 5, 'basis': 'Z'},
    {'name': 'unrotated_d3', 'layout': 'unrotated', 'distance': 3, 'rounds': 5, 'basis': 'Z'},
    {'name': 'rotated_d5', 'layout': 'rotated', 'distance': 5, 'rounds': 5, 'basis': 'Z'},
]


def _integer(value, name, minimum=1):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)) or value < minimum:
        raise ValueError(f'{name} 必须是 >= {minimum} 的整数')
    return int(value)


def _number_rotated_qubits(circuit):
    """数据比特在前、辅助比特在后；各组按 (y, x) 连续编号。

    仅用于 Stim 生成的理想表面码电路。保持坐标、门序、重复块和测量记录引用。
    """
    coords = circuit.get_final_qubit_coordinates()
    data = {t.value for op in circuit.flattened() if op.name in ('M', 'MX')
            for t in op.targets_copy() if t.is_qubit_target}
    order = lambda q: (coords[q][1], coords[q][0])
    ordered = sorted(data, key=order) + sorted(set(coords)-data, key=order)
    mapping = {old: new for new, old in enumerate(ordered)}

    def remap(body):
        result = stim.Circuit()
        for op in body:
            if isinstance(op, stim.CircuitRepeatBlock):
                result.append(stim.CircuitRepeatBlock(op.repeat_count, remap(op.body_copy())))
                continue
            targets = [
                (stim.target_inv(mapping[t.value]) if t.is_inverted_result_target else mapping[t.value])
                if t.is_qubit_target else t for t in op.targets_copy()
            ]
            result.append(op.name, targets, op.gate_args_copy(), tag=op.tag)
        return result

    return remap(circuit)


def decompose_cx_to_cz(circuit):
    """将理想 CX 层变为 H(target) / CZ / H(target) 三个时间片。

    保留重复块、测量顺序及 detector 引用。不消去相邻 H；噪声在分解后注入。
    每条 CX 指令必须是无反馈且比特不重叠的并行门组。
    """
    result = stim.Circuit()
    for op in circuit:
        if isinstance(op, stim.CircuitRepeatBlock):
            result.append(stim.CircuitRepeatBlock(op.repeat_count, decompose_cx_to_cz(op.body_copy())))
        elif op.name == 'CX':
            targets = op.targets_copy()
            if any(not t.is_qubit_target for t in targets):
                raise ValueError('CX→CZ 分解不支持经典反馈目标')
            qubits = [t.value for t in targets]
            if len(set(qubits)) != len(qubits):
                raise ValueError('CX→CZ 分解要求每条 CX 指令内的门不共享比特，请先划分时间片')
            result.append('H', qubits[1::2])
            result.append('TICK')
            result.append('CZ', qubits, tag=op.tag)
            result.append('TICK')
            result.append('H', qubits[1::2])
        elif op.name in ('M', 'MX', 'MY'):
            # Stim 的末轮 MR 与最终数据读出之间未必带 TICK；物理测量窗口必须分开。
            if len(result) and result[-1].name != 'TICK':
                result.append('TICK')
            result.append(op)
        else:
            result.append(op)
    return result


def _h_slices(circuit):
    """把电路按 TICK 切成时间片，每片是该片内的指令列表（不含 TICK 本身）。

    只看展开后的序列：重复块会先展开，保证每个时间片都有唯一位置。
    """
    slices, current = [], []
    for op in circuit.flattened():
        if op.name == 'TICK':
            slices.append(current)
            current = []
        else:
            current.append(op)
    slices.append(current)
    return slices


def _is_h_only(slice_ops):
    """该时间片是否只含 H 指令（空片不算）。"""
    return bool(slice_ops) and all(op.name == 'H' for op in slice_ops)


def merge_adjacent_h(circuit):
    """合并相邻、只含 H 的时间片；同一比特上的两个 H 视为相互抵消。

    CX→CZ 分解会为每个 CX 单独插入 ``H(target)``，当相邻两层 CX 共享目标比特时，
    前一层的「后 H」与后一层的「前 H」紧挨着但没有门隔开，构成 ``H·H = I``。
    本函数把连续 H 片按比特统计 H 次数并取模 2：

    - 计数为 1 → 该比特保留一个 H；
    - 计数为 2 → 抵消，该比特在这一层不操作；
    - 计数为 0 → 整个时间片删除。

    调用顺序很重要：必须在 :func:`add_noise` **之前**合并。噪声是在理想电路上注入的，
    ``schedule_idle`` 会按合并后的时间片重新计算 idle 与 ``measurement_idle``；
    先加噪声再合并，会按旧时间片多算一批已经消失的空闲噪声。

    合并只改变电路深度与门数，不改变逻辑：DETECTOR 数量、OBSERVABLE 引用和
    无噪声下的检测器取值都不变。代价是重复块被展开，输出为逐轮展开的电路。

    参数：circuit 为 Stim Circuit（允许含重复块）。
    返回：合并后的新 Circuit；输入不被修改。
    """
    slices = _h_slices(circuit)
    merged_slices = []
    index = 0
    removed = 0
    while index < len(slices):
        if _is_h_only(slices[index]):
            counts, cursor = {}, index
            while cursor < len(slices) and _is_h_only(slices[cursor]):
                for op in slices[cursor]:
                    for target in op.targets_copy():
                        counts[target.value] = counts.get(target.value, 0) + 1
                cursor += 1
            removed += cursor - 1 - index
            keep = sorted(q for q, c in counts.items() if c % 2 == 1)
            merged_slices.append([('H', keep)] if keep else [])
            index = cursor
        else:
            merged_slices.append(list(slices[index]))
            index += 1
    result = stim.Circuit()
    emitted = False
    for ops in merged_slices:
        if not ops:
            continue
        if emitted:
            result.append('TICK')
        for item in ops:
            if isinstance(item, tuple) and item[0] == 'H':
                result.append('H', item[1])
            else:
                result.append(item)
        emitted = True
    return result


def surface_circuit(*, layout='rotated', distance=3, rounds=5, basis='Z', entangling_gate='CX',
                    merge_h=False):
    """返回理想 Stim 表面码存储电路，含 DETECTOR/OBSERVABLE_INCLUDE。

    layout: rotated/旋转 或 unrotated/非旋转；basis: Z/X（大小写均可）。
    distance >=2，rounds >=1。默认所有比较使用相同轮数，不自动令 rounds=distance。
    旋转布局采用连续编号：数据比特优先，各组按 y、x 坐标递增排列。
    entangling_gate='CZ' 使用 H(target)-CZ-H(target) 实现每层 CX。
    merge_h: 仅对 CZ 分解有意义。为 True 时调用 :func:`merge_adjacent_h`，
        消去相邻 CX 之间互相抵消的 H，压缩时间片并减少后续 idle 噪声。
        默认 False，保持与历史实验完全一致的电路；打开后重复块会被展开。
    """
    layout = {'旋转': 'rotated', '非旋转': 'unrotated'}.get(layout, layout)
    basis = str(basis).upper()
    if layout not in ('rotated', 'unrotated') or basis not in ('X', 'Z'):
        raise ValueError('layout 为 rotated/unrotated，basis 为 X/Z')
    entangling_gate = str(entangling_gate).upper()
    if entangling_gate not in ('CX', 'CZ'):
        raise ValueError('entangling_gate 必须为 CX 或 CZ')
    circuit = stim.Circuit.generated(f'surface_code:{layout}_memory_{basis.lower()}',
                                    distance=_integer(distance, 'distance', 2),
                                    rounds=_integer(rounds, 'rounds'))
    circuit = _number_rotated_qubits(circuit) if layout == 'rotated' else circuit
    if entangling_gate == 'CZ':
        circuit = decompose_cx_to_cz(circuit)
        if merge_h:
            circuit = merge_adjacent_h(circuit)
    elif merge_h:
        raise ValueError('merge_h 只对 entangling_gate="CZ" 的 H-CZ-H 分解有意义')
    return circuit


@dataclass
class Experiment:
    name: str
    spec: dict
    ideal_circuit: object
    noisy: object
    score_model: object | None
    decoder: object
    decoder_dem: object
    diff_status: str
    edit_plan: dict | None = None

    @property
    def circuit(self):
        return self.noisy.circuit

    @property
    def hardware(self):
        return self.noisy.hardware

    @property
    def used_parameters(self):
        return tuple(dict.fromkeys(self.noisy.events.parameter.dropna()))

    def rebuild_noisy(self, hardware=None):
        return add_noise(self.ideal_circuit, hardware or self.hardware, self.noisy.rules, edit_plan=self.edit_plan)

    def with_parameters(self, **values):
        """New baseline with preserved edits and a decoder rebuilt at the new point."""
        from copy import deepcopy
        hw = self.hardware.updated(**values)
        plan = deepcopy(self.edit_plan)
        if plan is not None: plan['hardware'] = deepcopy(hw.document)
        result = build_experiment(self.ideal_circuit,hardware=hw,rules=self.noisy.rules,
                                  name=self.name,decoder=self.decoder.kind,edit_plan=plan)
        result.spec = deepcopy(self.spec)
        return result

    def noise_sites(self):
        from .circuit_editor import prepare_experiment
        return self.noisy.sites.copy(deep=True) if self.noisy.sites is not None else prepare_experiment(self).noise_sites()

    def describe_site(self, site_id):
        from .circuit_editor import prepare_experiment
        return prepare_experiment(self).describe_site(site_id)

    def describe(self):
        """返回单行摘要。physical_qubits 是实际出现的比特数，不是最大编号+1。"""
        physical = set()
        data = set()
        for op in self.ideal_circuit.flattened():
            if op.name not in ('DETECTOR', 'OBSERVABLE_INCLUDE', 'SHIFT_COORDS', 'TICK'):
                physical.update(t.value for t in op.targets_copy() if t.is_qubit_target)
            if op.name in ('M', 'MX', 'MY'):
                data.update(t.value for t in op.targets_copy() if t.is_qubit_target)
        return pd.DataFrame([dict(name=self.name, **self.spec, physical_qubits=len(physical),
                                 data_qubits=len(data) if self.spec.get('family') == 'surface_code' else None,
                                 detectors=self.circuit.num_detectors, observables=self.circuit.num_observables,
                                 independent_events=len(self.noisy.events), diff_status=self.diff_status)])

    def parameter_table(self):
        return self.hardware.table(self.used_parameters)


def build_experiment(source=None, *, hardware=None, rules=None, name=None, decoder='pymatching', edit_plan=None):
    """构建完整实验；不采样。

    source 允许：表面码设置字典、预设名 rotated_d3/unrotated_d3/rotated_d5、
    理想 stim.Circuit、.stim 路径、Stim 文本，或返回理想电路的无参函数。
    hardware 允许硬件 JSON 路径/字典/JSON 文本/Hardware；rules 允许 NoiseRules/字典/JSON 路径。
    原生电路与 Diff 事件电路来自同一次噪声注入；解码器在此基准参数下构建后固定。
    """
    if source is None:
        source = dict(DEFAULT_CASES[0])
    if isinstance(source, str) and source in {c['name'] for c in DEFAULT_CASES}:
        source = dict(next(c for c in DEFAULT_CASES if c['name'] == source))
    if callable(source):
        source = source()
    if isinstance(source, Mapping):
        settings = dict(source)
        case_name = settings.pop('name', None)
        ideal = surface_circuit(**settings)
        spec = {'family': 'surface_code', 'layout': settings.get('layout', 'rotated'),
                'distance': settings.get('distance', 3), 'rounds': settings.get('rounds', 5),
                'basis': str(settings.get('basis', 'Z')).upper()}
        if 'entangling_gate' in settings:
            spec['entangling_gate'] = str(settings['entangling_gate']).upper()
        if settings.get('merge_h'):
            # 记录到 spec，便于结果文件区分「展开版」与「合并版」电路。
            spec['merge_h'] = True
        name = name or case_name or f"{spec['layout']}_d{spec['distance']}_{spec['basis']}"
    else:
        if isinstance(source, Path):
            source = stim.Circuit(source.read_text(encoding='utf-8-sig'))
        elif isinstance(source, str):
            source = stim.Circuit(source) if '\n' in source or not source.endswith('.stim') else stim.Circuit(Path(source).read_text(encoding='utf-8-sig'))
        if not isinstance(source, stim.Circuit):
            raise TypeError('source 需要实验设置字典、预设名称、Stim Circuit、Stim 文本或 .stim 路径')
        ideal = source.copy()
        spec = {'family': 'custom'}
        name = name or 'custom_circuit'
    if not ideal.num_detectors or not ideal.num_observables:
        raise ValueError('纠错实验需要 DETECTOR 和 OBSERVABLE_INCLUDE；单纯画图可直接用 circuits.show_circuit')
    from copy import deepcopy
    edit_plan = deepcopy(edit_plan)
    if edit_plan is not None:
        from .circuit_editor import CircuitDraft
        if CircuitDraft(edit_plan).ideal_circuit() != ideal:
            raise ValueError('编辑档案与输入理想电路不一致，请使用 draft.compile() 或匹配的归档输入')
    noisy = add_noise(ideal, hardware, rules, edit_plan=edit_plan)
    if edit_plan is not None: edit_plan['hardware'] = deepcopy(noisy.hardware.document)
    # 只为匹配解码器生成图分解；score 采样使用未图分解、保留事件身份的另一份 DEM。
    if noisy.diff_unavailable:
        score_model, status = None, noisy.diff_unavailable
    else:
        score_model, status = compile_score_model(noisy), 'supported'
    from .circuit_decoders import build_decoder
    decoder, decoder_dem = build_decoder(noisy, score_model, decoder)
    if edit_plan is not None:
        edit_plan.update(rules=noisy.rules.to_dict(), decoder=decoder.kind, name=str(name))
    return Experiment(str(name), spec, ideal, noisy, score_model, decoder, decoder_dem, status, edit_plan)


def experiment_fingerprint(exp):
    """Identity of the actual sampled model, independent of plotting/editor state."""
    payload = dict(ideal=str(exp.ideal_circuit), noisy=str(exp.circuit), hardware=exp.hardware.values,
                   rules=exp.noisy.rules.to_dict(), decoder=exp.decoder.kind, spec=exp.spec)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def assert_current_results(cases, comparison):
    if len(cases) != len(comparison.results):
        raise ValueError('案例数量已变化，请重跑主实验')
    for case, result in zip(cases, comparison.results):
        expected = result.settings.get('model_fingerprint')
        if expected is None or experiment_fingerprint(case) != expected or experiment_fingerprint(result.experiment) != expected:
            raise ValueError('电路或噪声设置已变化，请重跑主实验，不能使用旧结果')


def circuit_audit(exp, *, couplings=None):
    """Report structural checks; graphlike distance is not a logical-equivalence proof."""
    exp.ideal_circuit.detector_error_model()
    allowed = None if couplings is None else {frozenset(pair) for pair in couplings}
    initialized, uninitialized, unsupported_edges = set(), set(), set()
    for op in exp.ideal_circuit.flattened():
        if op.name in {'TICK','QUBIT_COORDS','SHIFT_COORDS','DETECTOR','OBSERVABLE_INCLUDE'}:
            continue
        qs = [t.value for t in op.targets_copy() if t.is_qubit_target]
        if op.name in {'R','RX','RY'}:
            initialized.update(qs)
        else:
            uninitialized.update(set(qs)-initialized)
            if op.name in {'MR','MRX','MRY'}: initialized.update(qs)
        if allowed is not None and stim.gate_data(op.name).is_two_qubit_gate:
            unsupported_edges.update(tuple(qs[i:i+2]) for i in range(0,len(qs),2) if frozenset(qs[i:i+2]) not in allowed)
    try:
        distance = len(exp.circuit.shortest_graphlike_error(ignore_ungraphlike_errors=True))
        distance_note = 'graphlike 错误距离；不是逻辑等价或完整电路码距证明'
    except ValueError as exc:
        distance, distance_note = None, str(exc)
    return dict(deterministic_checks=True, declared_distance=exp.spec.get('distance'),
                graphlike_distance=distance, logical_equivalence_verified=False,
                qubits_without_explicit_reset=sorted(uninitialized),
                topology_checked=allowed is not None, unsupported_edges=sorted(unsupported_edges), note=distance_note)


def validate_fd_points(exp, parameters, relative_step):
    if not np.isfinite(relative_step) or relative_step <= 0:
        raise ValueError('FD 步长必须为有限正数')
    for name in parameters:
        p = exp.hardware.values[name]
        if not 0 <= p*(1-relative_step) < p*(1+relative_step) <= 1:
            raise ValueError(f'{name} 的 FD 扰动越界')
        for sign in (-1,1):
            exp.rebuild_noisy(exp.hardware.updated(**{name:p*(1+sign*relative_step)}))


def _decode(experiment, detectors, observables):
    if experiment.decoder.num_detectors == 0:
        if np.any(detectors):
            raise ValueError('基准解码图没有检测边，无法解码非零 syndrome；请使用非零基准噪声')
        predictions = np.zeros_like(observables)
    else:
        predictions = experiment.decoder.decode_batch(detectors)
        if predictions.ndim == 1:
            predictions = predictions[:, None]
        if predictions.shape[1] < observables.shape[1]:
            predictions = np.pad(predictions, ((0, 0), (0, observables.shape[1]-predictions.shape[1])))
    if predictions.shape != observables.shape:
        raise ValueError('解码器输出与逻辑读出维度不匹配')
    return np.any(predictions != observables, axis=1)


def _seed(sequence):
    return int(sequence.generate_state(1, dtype=np.uint64)[0])


def _sample(experiment, shots, seed, batch_size, *, diff=False, parameters=(), circuit=None):
    sampler = (experiment.score_model.dem.compile_sampler(seed=seed) if diff else
               (circuit or experiment.circuit).compile_detector_sampler(seed=seed))
    fails, contributions = [], []
    for offset in range(0, shots, batch_size):
        n = min(batch_size, shots-offset)
        if diff:
            detectors, observables, errors = sampler.sample(shots=n, return_errors=True)
        else:
            detectors, observables = sampler.sample(shots=n, separate_observables=True)
        failed = _decode(experiment, detectors, observables)
        fails.append(failed)
        if diff:
            contributions.append(failed[:, None]*experiment.score_model.scores(errors, parameters))
    return np.concatenate(fails), np.concatenate(contributions) if diff else None


@dataclass
class ExperimentResult:
    experiment: Experiment
    rate: dict
    sensitivity: pd.DataFrame
    contributions: np.ndarray | None
    settings: dict
    seconds: float
    covariance: np.ndarray | None = None


def run_experiment(experiment, *, shots=100_000, parameters=None, fd_parameters=None, methods=('diff', 'fd'),
                   fd_relative_step=0.2, seed=20261026, batch_size=2000, store_contributions=True, save_raw_shots=False):
    """采样一个实验，返回数据，不绘图/不保存。

    shots 是每种方法的总预算，不要求整除。methods 可为 'rate'/'diff'/'fd' 或列表。
    parameters 是要对其求导的名称/名称列表；None 使用全部实际引用参数。
    FD 在基准点固定解码器，重新构建带噪声电路；不修改硬件配置文件。
    若包含 Diff，失败率复用 Diff 的基准样本；只有 FD 时另采 shots 条基准失败率样本。
    """
    if not isinstance(experiment, Experiment):
        raise TypeError('请先用 build_experiment 构建实验')
    shots, batch_size = _integer(shots, 'shots', 2), _integer(batch_size, 'batch_size')
    methods = (methods,) if isinstance(methods, str) else tuple(methods)
    if not methods or len(set(methods)) != len(methods) or set(methods)-{'rate', 'diff', 'fd'}:
        raise ValueError('methods 只接受 rate、diff、fd，且不重复')
    parameters = experiment.used_parameters if parameters is None else ((parameters,) if isinstance(parameters, str) else tuple(parameters))
    if len(set(parameters)) != len(parameters) or set(parameters)-set(experiment.used_parameters):
        raise ValueError(f'求导参数需从实际使用项中选择：{experiment.used_parameters}')
    fd_parameters = parameters if fd_parameters is None else tuple(fd_parameters)
    if 'fd' in methods and (not fd_parameters or len(set(fd_parameters)) != len(fd_parameters) or set(fd_parameters)-set(parameters)):
        raise ValueError('FD 参数需为求导参数的非空子集')
    derivative_methods = set(methods) & {'diff', 'fd'}
    if derivative_methods and not parameters:
        raise ValueError('没有可求导参数')
    if 'diff' in methods and experiment.score_model is None:
        hint = ('分类 Pauli 梯度请使用 run_noise_diff 或 run_local_noise(run_diff=True)'
                if experiment.edit_plan is not None and any(
                    r.get('channel') in ('pauli1','pauli2') for r in experiment.edit_plan.get('noise_overrides',{}).values())
                else '可以显式选择 methods="fd"')
        raise ValueError(f'独立事件 Diff 不支持本实验：{experiment.diff_status}；{hint}')
    if derivative_methods:
        for parameter in (parameters if 'diff' in methods else fd_parameters):
            if not 0 < experiment.hardware.values[parameter] < 1:
                raise ValueError(f'{parameter} 位于边界；当前导数比较要求 (0,1)，零噪声验证请 methods="rate"')
    if 'fd' in methods:
        if not np.isfinite(fd_relative_step) or fd_relative_step <= 0:
            raise ValueError('fd_relative_step 必须是有限正数')
        if shots < 4*len(fd_parameters):
            raise ValueError('FD 每个正负扰动点至少需要 2 个样本')
        for parameter in fd_parameters:
            p = experiment.hardware.values[parameter]
            if not 0 <= p-p*fd_relative_step < p+p*fd_relative_step <= 1:
                raise ValueError(f'{parameter} 的 FD 扰动超出 [0,1]；请缩小步长')
    if not isinstance(store_contributions, bool):
        raise ValueError('store_contributions 必须是布尔值')
    if 'fd' in methods:
        validate_fd_points(experiment, fd_parameters, fd_relative_step)
    if not isinstance(save_raw_shots, bool) or (save_raw_shots and store_contributions):
        raise ValueError('save_raw_shots 必须为布尔值；保存原始批次需要 store_contributions=false')
    if not store_contributions:
        from .streaming import run_streaming
        result = run_streaming(experiment, shots, parameters, methods, fd_relative_step, seed, batch_size, save_raw_shots, fd_parameters=fd_parameters)
        result.settings['model_fingerprint'] = experiment_fingerprint(experiment)
        return result
    start = time.perf_counter()
    streams = np.random.SeedSequence(seed).spawn(1+2*len(parameters))
    failed, contributions = _sample(experiment, shots, _seed(streams[0]), batch_size,
                                     diff='diff' in methods, parameters=parameters)
    rate = binary_rate(failed)
    rate['sampling'] = 'equivalent_event_dem' if 'diff' in methods else 'stim_circuit'
    rows = []
    if contributions is not None:
        means, se = contributions.mean(axis=0), contributions.std(axis=0, ddof=1)/np.sqrt(shots)
        for j, parameter in enumerate(parameters):
            rows.append(dict(method='Diff', parameter=parameter, estimate=means[j], se=se[j],
                             ci95_low=means[j]-1.96*se[j], ci95_high=means[j]+1.96*se[j],
                             shots=shots, failures=int(failed.sum()), h=np.nan))
    if 'fd' in methods:
        counts = np.full(2*len(fd_parameters), shots//(2*len(fd_parameters)), dtype=int)
        counts[:shots % len(counts)] += 1
        for j, parameter in enumerate(fd_parameters):
            p = experiment.hardware.values[parameter]
            h = p*fd_relative_step
            rates, variances, failures = [], [], []
            for sign, k in ((1, 2*j), (-1, 2*j+1)):
                hw = experiment.hardware.updated(**{parameter: p+sign*h})
                circuit = experiment.rebuild_noisy(hw).circuit
                f, _ = _sample(experiment, int(counts[k]), _seed(streams[k+1]), batch_size, circuit=circuit)
                rates.append(f.mean())
                variances.append(f.var(ddof=1)/len(f))
                failures.append(int(f.sum()))
            estimate, se = (rates[0]-rates[1])/(2*h), np.sqrt(sum(variances))/(2*h)
            rows.append(dict(method='FD', parameter=parameter, estimate=estimate, se=se,
                             ci95_low=estimate-1.96*se, ci95_high=estimate+1.96*se,
                             shots=int(counts[2*j:2*j+2].sum()), failures=sum(failures), h=h,
                             shots_plus=int(counts[2*j]), shots_minus=int(counts[2*j+1]),
                             rate_plus=rates[0], rate_minus=rates[1],
                             failures_plus=failures[0], failures_minus=failures[1]))
    table = pd.DataFrame(rows)
    if len(table):
        table['low_counts'] = table.apply(lambda r: bool(min(r.failures, r.shots-r.failures) < 30) if r.method == 'Diff'
                                         else bool(min(r.failures_plus, r.failures_minus,
                                                       r.shots_plus-r.failures_plus,
                                                       r.shots_minus-r.failures_minus) < 30), axis=1)
        if table.low_counts.any():
            warnings.warn(f'{experiment.name}: 部分导数估计的成功或失败计数少于 30；渐近误差条可能不可靠，请增加 shots。')
    settings = dict(shots=shots, parameters=list(parameters), fd_parameters=list(fd_parameters), methods=list(methods),
                    fd_relative_step=fd_relative_step, seed=int(seed), batch_size=batch_size,
                    decoder=experiment.decoder.kind, store_contributions=True,
                    baseline_shots=shots, fd_total_shots=shots if 'fd' in methods else 0,
                    total_simulated_shots=shots*(1+int('fd' in methods)))
    settings['model_fingerprint'] = experiment_fingerprint(experiment)
    covariance = np.atleast_2d(np.cov(contributions, rowvar=False, ddof=1))/shots if contributions is not None else None
    return ExperimentResult(experiment, rate, table, contributions, settings, time.perf_counter()-start, covariance)


def _versions():
    names = ['numpy', 'pandas', 'stim', 'pymatching', 'scipy', 'matplotlib']
    return {name: metadata.version(name) for name in names}


def _source_hash():
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.rglob('*.py')):
        digest.update(path.relative_to(Path(__file__).parent).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def save_result(result, directory):
    """写入全新目录；拒绝覆盖。保存实际配置、电路、事件、结果、版本和代码摘要。"""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    exp = result.experiment
    # Stim 的原生文件接口在部分 Windows 构建中不支持 Unicode 路径。
    # 用 pathlib 负责 UTF-8 文件读写，Stim 只负责解析/生成内容。
    (directory/'ideal.stim').write_text(str(exp.ideal_circuit), encoding='utf-8')
    (directory/'noisy.stim').write_text(str(exp.circuit), encoding='utf-8')
    (directory/'decoder.dem').write_text(str(exp.decoder_dem), encoding='utf-8')
    if exp.score_model is not None:
        (directory/'equivalent_events.stim').write_text(str(exp.noisy.event_circuit), encoding='utf-8')
        (directory/'score.dem').write_text(str(exp.score_model.dem), encoding='utf-8')
    exp.noisy.events.to_csv(directory/'events.csv', index=False, encoding='utf-8-sig')
    if exp.edit_plan is not None:
        from .circuit_editor import CircuitDraft
        from .circuit_ids import circuit_ids_svg
        CircuitDraft(exp.edit_plan).save(directory/'edit_plan.json')
        exp.noise_sites().to_csv(directory/'noise_sites.csv',index=False,encoding='utf-8-sig')
        (directory/'circuit_ids.svg').write_text(circuit_ids_svg(exp,tick=range(0,8)),encoding='utf8')
    exp.parameter_table().to_csv(directory/'parameters.csv', index=False, encoding='utf-8-sig')
    pd.DataFrame([result.rate]).to_csv(directory/'rate.csv', index=False, encoding='utf-8-sig')
    result.sensitivity.to_csv(directory/'sensitivity.csv', index=False, encoding='utf-8-sig')
    if result.contributions is not None:
        np.savez_compressed(directory/'diff_contributions.npz', contributions=result.contributions,
                            parameters=np.array(result.settings['parameters']))
    if result.covariance is not None:
        np.savez_compressed(directory/'diff_covariance.npz', covariance=result.covariance,
                            parameters=np.array(result.settings['parameters']))
    if exp.decoder.kind == 'exact_map':
        np.savez_compressed(directory/'decoder_table.npz', table=exp.decoder.implementation.table)
    from .circuits import circuit_svg
    (directory/'circuit_preview.svg').write_text(
        circuit_svg(exp.circuit, tick=range(0, min(exp.circuit.num_ticks+1, 8))), encoding='utf-8')
    from . import __version__
    document = dict(name=exp.name, spec=exp.spec, hardware=exp.hardware.document, package_version=__version__,
                    noise_rules=exp.noisy.rules.to_dict(), settings=result.settings,
                    elapsed_seconds=result.seconds, versions=_versions(), package_source_sha256=_source_hash(),
                    circuit_sha256=hashlib.sha256(str(exp.circuit).encode()).hexdigest(),
                    diff_status=exp.diff_status,
                    generated_at=datetime.now(timezone(timedelta(hours=8))).isoformat())
    if exp.edit_plan is not None:
        from .circuit_editor import CircuitDraft
        document['edit_plan_fingerprint'] = CircuitDraft(exp.edit_plan).fingerprint()
    from .run_store import dump
    dump(directory/'run.json', document)
    return directory


@dataclass
class Comparison:
    results: list
    rates: pd.DataFrame
    sensitivities: pd.DataFrame
    output_dir: Path | None


# 已弃用（兼容保留）：新代码请使用 run_experiments；保留原实现和调用方式。
def compare_experiments(cases=None, *, hardware=None, rules=None, output_dir=None,
                        experiment_name='comparison', notebook_path=None, case_options=None, **run_options):
    """计算一组案例；output_dir 为 history 目标目录，None 表示仅计算。

    提供 output_dir 时直接生成 output_dir/时间_编号，不额外追加实验名。

    case_options 可为与 cases 等长的字典列表，逐案例覆盖运行设置（含 seed）。
    notebook_path 接受已保存 ipynb 的路径；交互调用只保存源文件，不冒充完整执行记录。
    正式 notebook 运行由 qec_demo.run 管理归档，绘图结束后一起封存。
    """
    import inspect
    from .run_store import ACTIVE_RUN, RunArchive, slug
    cases = DEFAULT_CASES if cases is None else cases
    if isinstance(cases, (str, Mapping, Experiment)):
        cases = [cases]
    cases = list(cases)
    if not cases:
        raise ValueError('至少提供一个实验')
    archive = ACTIVE_RUN.get()
    owned = archive is None and output_dir is not None
    if owned:
        notebook = Path(notebook_path).resolve() if notebook_path is not None else None
        archive = RunArchive(output_dir, experiment_name, notebook=notebook,
                             experiment_dir=notebook.parent if notebook else None)
    try:
        built = [case if isinstance(case, Experiment) else build_experiment(case, hardware=hardware, rules=rules) for case in cases]
        if len({e.name for e in built}) != len(built):
            raise ValueError('同组比较中的实验名称必须唯一')
        if case_options is not None and len(case_options) != len(built):
            raise ValueError('case_options 必须与案例数量一致')
        base_seed = _integer(run_options.get('seed', 20261026), 'seed', 0)
        options = []
        for index, experiment in enumerate(built):
            selected = dict(run_options, seed=base_seed+index)
            selected.update(case_options[index] if case_options is not None else {})
            bound = inspect.signature(run_experiment).bind(experiment, **selected)
            bound.apply_defaults()
            resolved = dict(bound.arguments)
            resolved.pop('experiment')
            import os
            if archive and os.environ.get('QEC_SHOTS_OVERRIDE'):
                resolved['shots'] = int(os.environ['QEC_SHOTS_OVERRIDE'])
            parameters = resolved['parameters']
            resolved['parameters'] = list(experiment.used_parameters if parameters is None else
                ([parameters] if isinstance(parameters, str) else parameters))
            methods = resolved['methods']
            resolved['methods'] = [methods] if isinstance(methods, str) else list(methods)
            options.append(resolved)
        if archive:
            archive.capture_inputs(built, options)
        results, rates, sensitivities = [], [], []
        for index, (experiment, selected) in enumerate(zip(built, options)):
            result = run_experiment(experiment, **selected)
            results.append(result)
            row = experiment.describe().iloc[0].to_dict()
            row.update(result.rate)
            row['seconds'] = result.seconds
            rates.append(row)
            if len(result.sensitivity):
                table = result.sensitivity.copy()
                table.insert(0, 'experiment', experiment.name)
                sensitivities.append(table)
            if archive:
                save_result(result, archive.path/'data'/f'{index+1:02d}_{slug(experiment.name)}')
        rates = pd.DataFrame(rates)
        sensitivity = pd.concat(sensitivities, ignore_index=True) if sensitivities else pd.DataFrame()
        if archive:
            rates.to_csv(archive.path/'data/comparison_rates.csv', index=False, encoding='utf-8-sig')
            sensitivity.to_csv(archive.path/'data/comparison_sensitivities.csv', index=False, encoding='utf-8-sig')
        comparison = Comparison(results, rates, sensitivity, archive.path if archive else None)
        if owned:
            archive.finish()
        return comparison
    except BaseException as exc:
        if owned:
            archive.finish('failed', exc)
        raise


def run_experiments(cases=None, *, hardware=None, rules=None, output_dir=None,
                        experiment_name='comparison', notebook_path=None, case_options=None, **run_options):
    """计算一组案例；output_dir 为 history 目标目录，None 表示仅计算。

    提供 output_dir 时直接生成 output_dir/时间_编号，不额外追加实验名。

    case_options 可为与 cases 等长的字典列表，逐案例覆盖运行设置（含 seed）。
    notebook_path 接受已保存 ipynb 的路径；交互调用只保存源文件，不冒充完整执行记录。
    正式 notebook 运行由 qec_demo.run 管理归档，绘图结束后一起封存。
    """
    import inspect
    from .run_store import ACTIVE_RUN, RunArchive, slug
    cases = DEFAULT_CASES if cases is None else cases
    if isinstance(cases, (str, Mapping, Experiment)):
        cases = [cases]
    cases = list(cases)
    if not cases:
        raise ValueError('至少提供一个实验')
    archive = ACTIVE_RUN.get()
    owned = archive is None and output_dir is not None
    if owned:
        notebook = Path(notebook_path).resolve() if notebook_path is not None else None
        archive = RunArchive(output_dir, experiment_name, notebook=notebook,
                             experiment_dir=notebook.parent if notebook else None)
    try:
        built = [case if isinstance(case, Experiment) else build_experiment(case, hardware=hardware, rules=rules) for case in cases]
        if len({e.name for e in built}) != len(built):
            raise ValueError('同组比较中的实验名称必须唯一')
        if case_options is not None and len(case_options) != len(built):
            raise ValueError('case_options 必须与案例数量一致')
        base_seed = _integer(run_options.get('seed', 20261026), 'seed', 0)
        options = []
        for index, experiment in enumerate(built):
            selected = dict(run_options, seed=base_seed+index)
            selected.update(case_options[index] if case_options is not None else {})
            bound = inspect.signature(run_experiment).bind(experiment, **selected)
            bound.apply_defaults()
            resolved = dict(bound.arguments)
            resolved.pop('experiment')
            import os
            if archive and os.environ.get('QEC_SHOTS_OVERRIDE'):
                resolved['shots'] = int(os.environ['QEC_SHOTS_OVERRIDE'])
            parameters = resolved['parameters']
            resolved['parameters'] = list(experiment.used_parameters if parameters is None else
                ([parameters] if isinstance(parameters, str) else parameters))
            methods = resolved['methods']
            resolved['methods'] = [methods] if isinstance(methods, str) else list(methods)
            options.append(resolved)
        if archive:
            archive.capture_inputs(built, options)
        results, rates, sensitivities = [], [], []
        for index, (experiment, selected) in enumerate(zip(built, options)):
            result = run_experiment(experiment, **selected)
            results.append(result)
            row = experiment.describe().iloc[0].to_dict()
            row.update(result.rate)
            row['seconds'] = result.seconds
            rates.append(row)
            if len(result.sensitivity):
                table = result.sensitivity.copy()
                table.insert(0, 'experiment', experiment.name)
                sensitivities.append(table)
            if archive:
                save_result(result, archive.path/'data'/f'{index+1:02d}_{slug(experiment.name)}')
        rates = pd.DataFrame(rates)
        sensitivity = pd.concat(sensitivities, ignore_index=True) if sensitivities else pd.DataFrame()
        if archive:
            rates.to_csv(archive.path/'data/comparison_rates.csv', index=False, encoding='utf-8-sig')
            sensitivity.to_csv(archive.path/'data/comparison_sensitivities.csv', index=False, encoding='utf-8-sig')
        comparison = Comparison(results, rates, sensitivity, archive.path if archive else None)
        if owned:
            archive.finish()
        return comparison
    except BaseException as exc:
        if owned:
            archive.finish('failed', exc)
        raise
