"""纯统计计算：Diff、FD、精确参考；不绘图、不保存文件。"""
import warnings
from collections.abc import Mapping
import numpy as np
import pandas as pd
from .models import fault_array, parameter_vector, enumerate_model, configuration_probabilities, joint_distribution, joint_distribution_shape, int_to_bits
from .sampling import simulate, any_target_failure


def binary_rate(values):
    '接收一维布尔值或 0/1 列表/数组/Series，返回比例、计数和 Wilson 区间。'
    a = np.asarray(values, dtype=bool)
    n, k = len(a), int(a.sum())
    if n < 1:
        raise ValueError('统计样本不能为空')
    p, z = k/n, 1.959963984540054
    denom = 1 + z*z/n
    centre = (p + z*z/(2*n))/denom
    half = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n))/denom
    return {'shots': n, 'count': k, 'rate': p,
            'ci95_low': max(0., centre-half), 'ci95_high': min(1., centre+half)}


def score_matrix(model, p, faults):
    """返回 [shots, parameters] score；p 为向量/dict/Series，faults 为二维数组或 event 列名 DataFrame。"""
    w, J = model.probabilities(p)
    return ((fault_array(model, faults).astype(float) - w) / (w*(1-w))) @ J


def estimate_diff(model, p, batch):
    '计算 score 均值及方差；p 支持向量/dict/Series，batch 为 simulate 或 evaluate_faults 返回的 ShotBatch；返回包含 table/covariance/contributions 的字典。'
    scores = score_matrix(model, p, batch.faults)
    contributions = batch.fail[:, None] * scores
    n = len(contributions)
    mean = contributions.mean(axis=0)
    covariance = np.atleast_2d(np.cov(contributions, rowvar=False, ddof=1))/n
    se = np.sqrt(np.maximum(0, np.diag(covariance)))
    if batch.fail.sum() < 30:
        warnings.warn('失败样本少于30；渐近梯度误差条可能不可靠，建议增加shots。')
    table = pd.DataFrame({'parameter': model.parameter_names, 'estimate': mean, 'se': se,
                          'ci95_low': mean-1.96*se, 'ci95_high': mean+1.96*se})
    return {'table': table, 'covariance': covariance, 'contributions': contributions,
            'score_mean': scores.mean(axis=0), 'shots': n}


def estimate_fd(model, p, decoder, total_shots, step_fraction, seed,
                failure_rule=any_target_failure, *, backend):
    '中心差分。p 支持向量/dict/Series；预算为整数，步长为正数，seed 可为整数/SeedSequence/None；backend 必须显式指定。返回表及实际使用预算。'
    p = parameter_vector(p, model.parameter_names)
    s, n = len(p), total_shots // (2*len(p))
    if n < 2 or step_fraction <= 0:
        raise ValueError('每个扰动点至少2次采样，步长比例必须为正')
    sequence = seed if isinstance(seed, np.random.SeedSequence) else np.random.SeedSequence(seed)
    streams = sequence.spawn(2*s)
    rows = []
    for i, name in enumerate(model.parameter_names):
        h = float(step_fraction*p[i])
        plus, minus = p.copy(), p.copy()
        plus[i] += h; minus[i] -= h
        bp = simulate(model, plus, decoder, n, streams[2*i], failure_rule, backend=backend)
        bm = simulate(model, minus, decoder, n, streams[2*i+1], failure_rule, backend=backend)
        estimate = (bp.fail.mean()-bm.fail.mean())/(2*h)
        se = np.sqrt((bp.fail.var(ddof=1)+bm.fail.var(ddof=1))/n)/(2*h)
        rows.append(dict(parameter=name, estimate=estimate, se=se,
                         ci95_low=estimate-1.96*se, ci95_high=estimate+1.96*se,
                         h=h, parameter_plus=plus[i], parameter_minus=minus[i],
                         failure_rate_plus=bp.fail.mean(), failure_rate_minus=bm.fail.mean(),
                         shots_per_point=n))
    return {'table': pd.DataFrame(rows), 'shots': 2*s*n,
            'unused_shots': total_shots-2*s*n}


def exact_reference(model, decoder, configurations=None, failure_rule=any_target_failure):
    '返回精确值函数 at(p)；默认按输出状态累积，显式 configurations 保留逐故障枚举对照。'
    if configurations is None:
        ns, nt = joint_distribution_shape(model)
        syndrome = np.repeat(int_to_bits(np.arange(ns), len(model.syndrome_names)), nt, axis=0)
        truth = np.tile(int_to_bits(np.arange(nt), len(model.target_names)), (ns, 1))
        labels = np.asarray(failure_rule(truth, decoder(syndrome)), dtype=bool)
        if labels.shape != (ns*nt,):
            raise ValueError('failure_rule 必须为每个输出状态返回一个布尔值')
        labels = labels.reshape(ns, nt)
        def at(p):
            probability, derivative = joint_distribution(model, p)
            return {'rate': float(probability[labels].sum()),
                    'gradient': derivative[labels].sum(axis=0),
                    'mass': float(probability.sum()), 'score_mean': derivative.sum(axis=(0, 1))}
        at.parameter_names = model.parameter_names
        return at
    f, syndrome, truth = enumerate_model(model) if configurations is None else configurations
    labels = failure_rule(truth, decoder(syndrome)).astype(float)
    def at(p):
        w, _ = model.probabilities(p)
        weights = configuration_probabilities(f, w)
        score = score_matrix(model, p, f)
        weighted_failure = weights * labels
        return {'rate': float(weighted_failure.sum()),
                'gradient': weighted_failure @ score, 'mass': float(weights.sum()),
                'score_mean': weights @ score}
    at.parameter_names = model.parameter_names
    return at


def numerical_exact_gradient(exact_at, p, fraction=1e-5, parameter_names=None):
    """精确失败率的中心差分。p 可为列表、元组、数组、字典或命名 Series。

    exact_reference 返回的函数携带参数顺序；自定义 exact_at 配合命名 p 时须传 parameter_names。
    """
    names = parameter_names if parameter_names is not None else getattr(exact_at, 'parameter_names', None)
    if names is None and isinstance(p, (Mapping, pd.Series)):
        raise ValueError('自定义 exact_at 配合命名概率时，请提供 parameter_names')
    p = parameter_vector(p, range(len(p)) if names is None else names)
    if fraction <= 0:
        raise ValueError('fraction 必须为正')
    values = []
    for i in range(len(p)):
        h = p[i]*fraction
        plus, minus = p.copy(), p.copy()
        plus[i] += h; minus[i] -= h
        values.append((exact_at(plus)['rate']-exact_at(minus)['rate'])/(2*h))
    return np.array(values)
