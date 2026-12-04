"""绘图只读已有结果，不采样、不改变表、不自动 show/save。返回 matplotlib Figure。"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def _table(data):
    """DataFrame、列字典或记录字典列表；返回副本。"""
    return pd.DataFrame(data).copy()


def plot_comparison(parameter_names, diff, fd, exact):
    """名称用 list/tuple；diff/fd/exact 为估计器结果字典。返回敏感度比较 Figure。"""
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(len(parameter_names))
    for offset, method, result in [(-.12, 'Diff', diff), (.12, 'FD', fd)]:
        t = _table(result['table'])
        ax.errorbar(x+offset, t['estimate'], yerr=1.96*t['se'], fmt='o', capsize=4, label=method+' 95%')
    ax.scatter(x, exact['gradient'], marker='_', s=230, color='black', label='Exact')
    ax.set(xticks=x, xticklabels=parameter_names, ylabel='d p_fail / d p_i',
           title='Bell recovery: equal total shot budget')
    ax.legend()
    fig.tight_layout()
    return fig


def plot_step_study(data, parameter='p_X'):
    """data 支持 DataFrame/列字典/记录列表；需要 parameter、step_fraction、estimate、se、exact_finite_difference、exact_derivative 列。"""
    t = _table(data)
    t = t.loc[t['parameter'] == parameter]
    if t.empty:
        raise ValueError(f'步长表中没有参数 {parameter}')
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.errorbar(t.step_fraction, t.estimate, yerr=1.96*t.se, fmt='o', capsize=4, label='FD Monte Carlo 95%')
    ax.plot(t.step_fraction, t.exact_finite_difference, '-s', label='FD without sampling noise')
    ax.axhline(t.exact_derivative.iloc[0], color='black', ls='--', label='Exact derivative')
    ax.set(xlabel='Step fraction h / p_i', ylabel='Sensitivity', title=f'FD step size: {parameter}')
    ax.legend()
    fig.tight_layout()
    return fig


def plot_benchmark(data):
    """DataFrame/列字典/记录列表，需要 parameter、method、rmse、repeats 列；返回 RMSE Figure。"""
    table = _table(data)
    fig, ax = plt.subplots(figsize=(8, 4))
    table.pivot(index='parameter', columns='method', values='rmse').plot.bar(ax=ax, rot=0)
    repeats = int(table['repeats'].iloc[0])
    ax.set(yscale='log', ylabel='RMSE vs exact derivative', title=f'{repeats} independent repeats; equal shot budget')
    fig.tight_layout()
    return fig


def plot_noise_scan(data):
    """DataFrame/列字典/记录列表，需要 scale、p_fail、ci95_low、ci95_high、exact_p_fail 列。"""
    t = _table(data)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.errorbar(t.scale, t.p_fail, yerr=[t.p_fail-t.ci95_low, t.ci95_high-t.p_fail],
                fmt='o', capsize=4, label='Monte Carlo 95% Wilson')
    ax.plot(t.scale, t.exact_p_fail, '-', label='Exact')
    ax.set(xlabel='Noise scale (p = scale * p0)', ylabel='Bell recovery failure probability',
           title='Fixed MAP decoder across the sweep')
    ax.legend()
    fig.tight_layout()
    return fig
