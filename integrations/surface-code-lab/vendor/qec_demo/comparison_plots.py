"""只读取 Comparison 数据并生成 Figure；不采样、不保存、不调用 show。"""
import numpy as np
import matplotlib.pyplot as plt


def plot_rates(comparison):
    """逻辑失败率和 Wilson 95% 区间；纵轴线性，因此可显示零计数。"""
    table = comparison.rates
    x = np.arange(len(table))
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.errorbar(x, table.rate, yerr=[table.rate-table.ci95_low, table.ci95_high-table.rate],
                fmt='o', capsize=5, color='#225ea8', markersize=7)
    ax.set_xticks(x, table.name)
    ax.set(xlabel='Circuit', ylabel='Logical failure probability per memory experiment',
           title='Same noise profile and measurement rounds; Wilson 95% intervals')
    ax.set_ylim(bottom=0)
    ax.grid(axis='y', alpha=.25)
    fig.tight_layout()
    return fig


def plot_sensitivities(comparison):
    """按参数分面比较 Diff/FD，误差线为近似 95% 区间。"""
    table = comparison.sensitivities
    if table.empty:
        raise ValueError('没有导数结果；请运行 diff 或 fd')
    parameters = list(dict.fromkeys(table.parameter))
    cases = list(comparison.rates.name)
    fig, axes = plt.subplots(1, len(parameters), figsize=(max(6, 4.2*len(parameters)), 4), squeeze=False)
    for ax, parameter in zip(axes[0], parameters):
        for method, offset, color in [('Diff', -.12, '#225ea8'), ('FD', .12, '#d95f0e')]:
            selected = table[(table.parameter == parameter) & (table.method == method)]
            if selected.empty:
                continue
            x = [cases.index(name)+offset for name in selected.experiment]
            ax.errorbar(x, selected.estimate, yerr=1.96*selected.se, fmt='o', capsize=3,
                        color=color, label=method)
        ax.axhline(0, color='gray', linewidth=.7)
        ax.set_xticks(range(len(cases)), cases, rotation=25, ha='right')
        ax.set(title=parameter, ylabel='Derivative of logical failure probability')
        ax.grid(axis='y', alpha=.2)
        ax.legend()
    fig.suptitle('Fixed baseline decoder; approximate 95% intervals', y=1.02)
    fig.tight_layout()
    return fig
