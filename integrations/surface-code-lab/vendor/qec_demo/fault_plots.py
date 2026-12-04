"""故障实验绘图：只读已有表，返回 Figure；不采样、不保存、不修改数据。"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from . import plotting


def plot_sensitivity(data, title='Fixed decoder: DIFF / FD'):
    """DataFrame/列字典/记录列表；列 parameter, method, estimate, se, exact。"""
    table = pd.DataFrame(data).copy()
    names = table.parameter.drop_duplicates().tolist()
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(len(names))
    for offset, method in [(-.12, 'DIFF'), (.12, 'FD')]:
        t = table.loc[table.method == method].set_index('parameter').loc[names]
        ax.errorbar(x+offset, t.estimate, yerr=1.96*t.se, fmt='o', capsize=4, label=method+' 95% (normal)')
    reference = table.drop_duplicates('parameter').set_index('parameter').loc[names, 'exact']
    ax.scatter(x, reference, marker='_', s=230, color='black', label='Exact')
    ax.set(xticks=x, xticklabels=names, ylabel='d P(failure) / d parameter', title=title)
    ax.legend()
    fig.tight_layout()
    return fig


def plot_convergence(data):
    """已计算的前缀统计表；列 shots, parameter, estimate, se, exact。点之间不独立。"""
    table = pd.DataFrame(data).copy()
    names = table.parameter.unique()
    fig, axes = plt.subplots(len(names), 1, figsize=(8, 2.5*len(names)), squeeze=False)
    for name, ax in zip(names, axes[:, 0]):
        t = table.loc[table.parameter == name]
        ax.plot(t.shots, t.estimate, label='DIFF prefix mean')
        ax.fill_between(t.shots, t.estimate-1.96*t.se, t.estimate+1.96*t.se, alpha=.2, label='95% normal interval')
        ax.axhline(t.exact.iloc[0], color='black', ls='--', label='Exact')
        ax.set(xscale='log', xlabel='Shots in prefix', ylabel=name)
        ax.grid(alpha=.2)
    axes[0, 0].legend()
    fig.tight_layout()
    return fig


def plot_error_budget(data):
    """已有局部影响表 → DIFF/FD 误差条与精确参考；不采样、不保存、不裁剪负值。"""
    table = pd.DataFrame(data).copy()
    names = table.parameter.drop_duplicates().tolist()
    x = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for offset, method in [(-.12, 'DIFF'), (.12, 'FD')]:
        selected = table.loc[table.method == method].set_index('parameter').loc[names]
        ax.errorbar(x+offset, selected.impact, yerr=1.96*selected.impact_se,
                    fmt='o', capsize=4, label=method+' 95% (normal)')
    reference = table.drop_duplicates('parameter').set_index('parameter').loc[names, 'exact_impact']
    ax.scatter(x, reference, color='black', marker='_', s=240, label='Exact local impact')
    ax.axhline(0, color='gray', lw=.8)
    ax.set(xticks=x, xticklabels=names, ylabel='Local impact: p_i * dP(failure)/dp_i',
           title='Error budget for equal fractional noise reduction')
    ax.legend()
    ax.grid(axis='y', alpha=.2)
    fig.tight_layout()
    return fig


def make_figures(result):
    """FaultResult → {文件名: Figure}；调用者决定显示或保存。"""
    tables = result.tables
    figures = dict(sensitivity=plot_sensitivity(result.sensitivities, result.experiment.model.name),
                   diff_convergence=plot_convergence(tables['convergence']))
    if 'error_budget' in tables:
        figures['error_budget'] = plot_error_budget(tables['error_budget'])
    if not tables.get('step_study', pd.DataFrame()).empty:
        figures['fd_step'] = plotting.plot_step_study(tables['step_study'])
    if not tables.get('benchmark', pd.DataFrame()).empty:
        figures['rmse'] = plotting.plot_benchmark(tables['benchmark'])
    if not tables.get('noise_scan', pd.DataFrame()).empty:
        figures['noise_scan'] = plotting.plot_noise_scan(tables['noise_scan'])
        figures['noise_scan'].axes[0].set_ylabel('P(any target failure)')
    return figures


def save_fault_figures(result):
    """交互调用返回图；正式运行才写入当前未封存归档。"""
    from .run_store import ACTIVE_RUN
    archive = ACTIVE_RUN.get()
    if result.output_dir is not None and (archive is None or archive.path != result.output_dir
                                          or archive.manifest['status'] != 'running'):
        raise ValueError('该运行已封存，请把新图另存到新目录')
    figures = make_figures(result)
    if result.output_dir is not None:
        for name, fig in figures.items():
            fig.savefig(result.output_dir/'figures'/f'{name}.png', dpi=160, bbox_inches='tight')
    return list(figures.values())
