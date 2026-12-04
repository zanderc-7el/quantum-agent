"""物理模型、概率映射、故障列与输出列；不执行实验或绘图。"""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Callable
import numpy as np
import pandas as pd


def parameter_vector(p, parameter_names):
    """统一概率格式：list/tuple/1D ndarray 按名称顺序；dict/Series 按参数名对齐。

    字典可多存其他项，只选 parameter_names；Series 索引必须是唯一参数名。
    不自动把二维矩阵展平，也不猜测缺失项。返回独立的一维 float 数组。
    示例：parameter_vector({'p_Z': .03, 'p_X': .02}, ['p_X', 'p_Z'])。
    """
    names = tuple(parameter_names)
    if isinstance(p, pd.Series):
        if not p.index.is_unique:
            raise ValueError('Series 的参数名不能重复')
        p = p.to_dict()
    if isinstance(p, Mapping):
        missing = [name for name in names if name not in p]
        if missing:
            raise ValueError(f'缺少概率参数：{missing}')
        p = [p[name] for name in names]
    p = np.array(p, dtype=float, copy=True)
    if p.shape != (len(names),) or not np.isfinite(p).all():
        raise ValueError(f'概率需要长度为 {len(names)} 的一维有限数值向量')
    return p


def fault_array(model, faults):
    """故障输入：二维 list/tuple/ndarray 或 DataFrame，形状 [shots, events]。

    数组按 model.events 行顺序；DataFrame 必须用 event 名作列名，可任意排列，自动对齐。
    接受布尔值或数值 0/1；拒绝缺失、重复、多余列和其他数值，避免猜错物理含义。
    """
    if isinstance(faults, pd.DataFrame):
        names = list(model.events['event'])
        if not faults.columns.is_unique or set(faults.columns) != set(names):
            raise ValueError('DataFrame 列名必须恰好对应模型的全部 event 名，且不能重复')
        faults = faults.loc[:, names].to_numpy()
    faults = as_binary(faults, 'faults')
    if faults.shape[1] != len(model.events):
        raise ValueError('故障记录列数与模型不匹配')
    return faults


def bits_to_int(bits):
    a = np.asarray(bits, dtype=np.int64)
    return a @ (1 << np.arange(a.shape[1], dtype=np.int64))


def int_to_bits(ids, width):
    a = np.atleast_1d(ids).astype(np.int64)
    return ((a[:, None] >> np.arange(width)) & 1).astype(np.uint8)


def all_bits(width, max_bits=None):
    """显式列出二进制组合；按预计内存保护，不限制模型事件数。

    大模型的解码和精确参考使用 joint_distribution，不需要调用本函数。
    max_bits 保留为调用者可选的枚举范围约束。
    """
    if isinstance(width, (bool, np.bool_)) or not isinstance(width, (int, np.integer)) or width < 1:
        raise ValueError('width 必须为正整数')
    if max_bits is not None and width > max_bits:
        raise ValueError(f'超过调用者指定的枚举范围 {max_bits}')
    if (1 << int(width)) * (int(width) + 24) > 256 * 1024**2:
        raise ValueError('显式故障枚举预计临时内存超过 256 MiB；请使用 joint_distribution 计算精确输出分布。')
    ids = np.arange(1 << width)
    result = np.empty((len(ids), width), dtype=np.uint8)
    for column in range(width):
        result[:, column] = (ids >> column) & 1
    return result


def as_binary(a, name):
    a = np.asarray(a)
    if a.ndim != 2 or not np.isin(a, [0, 1]).all():
        raise ValueError(f'{name} 必须是二维 0/1 数组')
    return a.astype(np.uint8)


def independent_probability_law(parameter_index, n_parameters):
    index = np.asarray(parameter_index, dtype=int)
    J = np.eye(n_parameters)[index]
    def law(p):
        p = np.asarray(p, dtype=float)
        if p.shape != (n_parameters,):
            raise ValueError('参数数量不匹配')
        return p[index], J.copy()
    return law


def inclusive_probability(p, channel_bits):
    p = np.asarray(p, dtype=float)
    if channel_bits not in (1, 2, 4):
        raise ValueError('channel_bits 必须为 1、2 或 4')
    if channel_bits == 1:
        return p, np.ones_like(p)
    count = 2**channel_bits - 1
    u = 1 - (count + 1) * p / count
    if np.any((p < 0) | (u <= 0)):
        raise ValueError('去极化概率超出本 inclusive 参数化的实数、非奇异范围')
    exponent = 2.0**(1 - channel_bits)
    w = (1 - u**exponent) / 2
    dw = u**(exponent - 1) / count
    return w, dw


@dataclass
class FaultModel:
    '独立故障模型；参数名允许 list/tuple，响应矩阵允许二维列表或数组。probabilities(p) 支持向量、字典或命名 Series。'
    name: str
    parameter_names: tuple
    events: pd.DataFrame
    syndrome_response: np.ndarray
    target_response: np.ndarray
    probability_law: Callable
    syndrome_names: tuple
    target_names: tuple

    def __post_init__(self):
        self.parameter_names = tuple(self.parameter_names)
        self.events = self.events.reset_index(drop=True).copy()
        self.syndrome_response = as_binary(self.syndrome_response, 'syndrome_response')
        self.target_response = as_binary(self.target_response, 'target_response')
        if not self.events['event'].is_unique or len(set(self.parameter_names)) != len(self.parameter_names):
            raise ValueError('故障名称和参数名称各自必须唯一')
        for response, names in [(self.syndrome_response, self.syndrome_names),
                                (self.target_response, self.target_names)]:
            if response.shape != (len(self.events), len(names)):
                raise ValueError('响应矩阵必须与故障行数、输出名称数一致')

    def probabilities(self, p):
        w, J = self.probability_law(parameter_vector(p, self.parameter_names))
        w, J = np.asarray(w, float), np.asarray(J, float)
        if w.shape != (len(self.events),) or J.shape != (len(w), len(self.parameter_names)):
            raise ValueError('概率函数输出维度错误')
        if not np.isfinite(w).all() or not np.isfinite(J).all() or np.any((w <= 0) | (w >= 1)):
            raise ValueError('score 需要有限 Jacobian 和严格位于 (0,1) 的故障概率')
        return w, J


def propagate_faults(model, faults):
    '传播故障，返回 syndrome、truth 两个数组。faults 支持 fault_array 说明的数组或带 event 列名的 DataFrame。'
    faults = fault_array(model, faults)
    if faults.shape[1] != len(model.events):
        raise ValueError('故障记录列数与模型不匹配')
    syndrome = (faults @ model.syndrome_response) % 2
    truth = (faults @ model.target_response) % 2
    return syndrome, truth


def make_bell_model(rounds, parameter_names):
    '构建 Bell 故障模型。rounds 为正整数；parameter_names 为名称序列（list/tuple/一维数组）。'
    parameter_names = tuple(parameter_names)
    if not isinstance(rounds, (int, np.integer)) or rounds < 1:
        raise ValueError('rounds 必须是正整数')
    rows, D, O = [], [], []
    for r in range(rounds):
        for pauli, channel, parameter in [('X', 0, 'p_X'), ('Z', 1, 'p_Z')]:
            for q in range(2):
                d = np.zeros(2 * rounds, dtype=np.uint8)
                d[2*r + channel::2] = 1
                o = np.eye(2, dtype=np.uint8)[channel]
                rows.append(dict(event=f'r{r+1}_{pauli}_q{q}', parameter=parameter,
                                 kind=pauli, round=r+1, qubit=q))
                D.append(d); O.append(o)
        for channel, parameter in [(0, 'p_mZZ'), (1, 'p_mXX')]:
            d = np.zeros(2 * rounds, dtype=np.uint8)
            d[2*r + channel] = 1
            rows.append(dict(event=f'r{r+1}_{parameter}', parameter=parameter,
                             kind='readout', round=r+1, qubit=-1))
            D.append(d); O.append(np.zeros(2, dtype=np.uint8))
    events = pd.DataFrame(rows)
    index = [parameter_names.index(k) for k in events['parameter']]
    return FaultModel('Bell recovery', parameter_names, events, np.array(D), np.array(O),
                      independent_probability_law(index, len(parameter_names)),
                      tuple(f'r{r+1}_{check}' for r in range(rounds) for check in ('ZZ', 'XX')),
                      ('final_ZZ', 'final_XX'))


def configuration_probabilities(faults, w):
    # 所有 w 严格在 (0,1)，避免 0*log(0)。对小系统使用 log 形式更稳定。
    logp = faults @ (np.log(w) - np.log1p(-w)) + np.log1p(-w).sum()
    return np.exp(logp)


def enumerate_model(model):
    faults = all_bits(len(model.events))
    syndrome, truth = propagate_faults(model, faults)
    return faults, syndrome, truth


def joint_distribution_shape(model):
    """联合输出分布的维度；先检查预计内存，避免构造过大的状态表。"""
    ns, nt = 1 << len(model.syndrome_names), 1 << len(model.target_names)
    footprint = 6*(1 + len(model.parameter_names)) + 2*(len(model.syndrome_names) + len(model.target_names))
    if ns * nt * footprint * 8 > 256 * 1024**2:
        raise ValueError('精确输出分布预计临时内存超过 256 MiB；输出位数过多，请使用可扩展解码/采样方法。')
    return ns, nt


def _merged_responses(w, J, masks, derivatives):
    """重复响应足够多时合并；小模型保留直接更新，避免分组开销。"""
    unique, inverse = np.unique(masks, return_inverse=True)
    if len(w) < 2*len(unique):
        yield from zip(masks, w, J)
        return
    order = np.argsort(inverse, kind='stable')
    groups = np.split(order, np.cumsum(np.bincount(inverse))[:-1])
    for mask, group in zip(unique, groups):
        if mask == 0:
            continue
        weights = w[group]
        factors = 1 - 2*weights
        # log1p/expm1 避免小概率的 1-prod(1-2w) 相减损失精度。
        if np.any(factors == 0):
            weight = .5
        else:
            log_product = np.log1p(-2*np.minimum(weights, 1-weights)).sum()
            weight = (-np.expm1(log_product)/2 if np.count_nonzero(factors < 0) % 2 == 0
                      else (1+np.exp(log_product))/2)
        if derivatives:
            # 排除自身的乘积，不做除法，允许 w=.5、非线性映射和跨参数共享响应。
            prefix = np.r_[1., np.cumprod(factors[:-1])]
            suffix = np.r_[np.cumprod(factors[:0:-1])[::-1], 1.]
            jacobian = (prefix*suffix) @ J[group]
        else:
            jacobian = None
        yield mask, weight, jacobian


def joint_distribution(model, p, *, derivatives=True):
    """精确累积 syndrome/target 联合概率及参数导数，不枚举故障组合。

    相同输出响应的独立事件先按奇偶概率合并，再更新状态表；不改变原始事件。
    返回 [syndrome, target] 概率及 [..., parameter] 导数。
    derivatives=False 时省略导数计算，第二个返回值为 None，供 MAP 训练使用。
    """
    w, J = model.probabilities(p)
    ns, nt = joint_distribution_shape(model)
    states, parameters = ns * nt, len(model.parameter_names)
    probability = np.zeros(states)
    probability[0] = 1.
    derivative = np.zeros((states, parameters)) if derivatives else None
    ids = np.arange(states)
    masks = bits_to_int(model.syndrome_response) * nt + bits_to_int(model.target_response)
    for mask, weight, jacobian in _merged_responses(w, J, masks, derivatives):
        if mask == 0:
            continue
        flipped = ids ^ mask
        delta = probability[flipped] - probability
        if derivatives:
            derivative = ((1-weight)*derivative + weight*derivative[flipped]
                          + delta[:, None]*jacobian)
        probability = probability + weight*delta
    return probability.reshape(ns, nt), derivative.reshape(ns, nt, parameters) if derivatives else None


def gf2_rank(matrix):
    a = np.asarray(matrix, dtype=np.uint8).copy()
    rank = 0
    for col in range(a.shape[1]):
        pivots = np.flatnonzero(a[rank:, col])
        if len(pivots) == 0:
            continue
        pivot = rank + pivots[0]
        a[[rank, pivot]] = a[[pivot, rank]]
        for row in range(len(a)):
            if row != rank and a[row, col]:
                a[row] ^= a[rank]
        rank += 1
        if rank == len(a):
            break
    return rank


def make_d3_model(parameter_names, hx, hz, logical_x, logical_z):
    '构建九数据比特模型。检查矩阵接受二维 list/tuple/ndarray/DataFrame；逻辑算符为一维 0/1 序列。'
    parameter_names = tuple(parameter_names)
    hx, hz = as_binary(hx, 'hx'), as_binary(hz, 'hz')
    logical_x, logical_z = np.asarray(logical_x), np.asarray(logical_z)
    if hx.shape[1] != 9 or hz.shape[1] != 9 or logical_x.shape != (9,) or logical_z.shape != (9,):
        raise ValueError('本例 d=3 使用 9 个数据比特；hx/hz 为二维矩阵，logical_x/z 为长度 9 的向量')
    if not np.isin(logical_x, [0, 1]).all() or not np.isin(logical_z, [0, 1]).all():
        raise ValueError('逻辑算符只能包含 0/1')
    rows, D, O = [], [], []
    for pauli, parameter in [('X', 'p_X'), ('Z', 'p_Z')]:
        for q in range(9):
            if pauli == 'X':
                d = np.r_[hz[:, q], np.zeros(len(hx), dtype=np.uint8)]
                o = [logical_z[q], 0]
            else:
                d = np.r_[np.zeros(len(hz), dtype=np.uint8), hx[:, q]]
                o = [0, logical_x[q]]
            rows.append(dict(event=f'{pauli}_q{q}', parameter=parameter, kind=pauli, round=1, qubit=q))
            D.append(d); O.append(o)
    names = parameter_names
    events = pd.DataFrame(rows)
    indices = [names.index(k) for k in events.parameter]
    return FaultModel('d3 rotated surface code, code capacity', names, events,
        np.array(D), np.array(O), independent_probability_law(indices, len(names)),
        tuple([f'Z_check_{j}' for j in range(len(hz))] +
              [f'X_check_{j}' for j in range(len(hx))]),
        ('logical_X_class', 'logical_Z_class'))


def event_mapping(model, p):
    w, J = model.probabilities(p)
    table = model.events.copy()
    table.insert(0, 'fault_column', np.arange(len(table)))
    table['probability'] = w
    table['stim_targets'] = [
        ' '.join([f'D{j}' for j in np.flatnonzero(d)] + [f'L{a}' for a in np.flatnonzero(o)])
        for d, o in zip(model.syndrome_response, model.target_response)]
    for i, name in enumerate(model.parameter_names):
        table[f'd_w/d_{name}'] = J[:, i]
    return table


def output_mapping(model):
    return pd.DataFrame([
        {'stim_column': f'D{j}', 'batch_field': 'syndrome', 'name': name}
        for j, name in enumerate(model.syndrome_names)] + [
        {'stim_column': f'L{a}', 'batch_field': 'truth', 'name': name}
        for a, name in enumerate(model.target_names)])


def d3_checks():
    """返回新的 HX、HZ、logical_X、logical_Z 数组；修改返回值不会影响其他实验。"""
    HX = np.array([
        [1,1,0,0,0,0,0,0,0], [0,1,1,0,1,1,0,0,0],
        [0,0,0,1,1,0,1,1,0], [0,0,0,0,0,0,0,1,1]], dtype=np.uint8)
    HZ = np.array([
        [1,1,0,1,1,0,0,0,0], [0,0,1,0,0,1,0,0,0],
        [0,0,0,1,0,0,1,0,0], [0,0,0,0,1,1,0,1,1]], dtype=np.uint8)
    logical_Z = np.array([1,1,1,0,0,0,0,0,0], dtype=np.uint8)
    logical_X = np.array([1,0,0,1,0,0,1,0,0], dtype=np.uint8)
    return HX, HZ, logical_X, logical_Z
