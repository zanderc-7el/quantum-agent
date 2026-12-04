"""局部 error budget：只加工已有灵敏度；不采样，不重新训练解码器。"""
import numpy as np
import pandas as pd
from .models import parameter_vector
from .run_store import ACTIVE_RUN


def error_budget_table(sensitivities, p, parameter_names, p_fail):
    """已有比较表 → 局部影响表。输入表支持 DataFrame/列字典/记录列表。

    表需有 parameter/method/estimate/se；exact 可选，缺失记 NaN；p 支持向量/dict/Series，
    parameter_names 决定向量顺序，p_fail 是同一基准点的采样失败率。
    impact=p*gradient，elasticity=impact/p_fail；后者仅报告点估计。
    默认展示相对改善 1% 的一阶预测；p_fail=0 时比值记 NaN，仍保留影响系数。
    不将结果归一化成“失败原因占比”，不截断负值，不修改输入。
    """
    table = pd.DataFrame(sensitivities).copy()
    required = ['parameter', 'method', 'estimate', 'se']
    if not set(required).issubset(table):
        raise ValueError(f'灵敏度表需要列：{required}')
    names = tuple(parameter_names)
    probabilities = parameter_vector(p, names)
    if not np.isfinite(p_fail) or not 0 <= p_fail <= 1:
        raise ValueError('p_fail 必须为 [0,1] 内的有限值')
    if np.any((probabilities <= 0) | (probabilities >= 1)):
        raise ValueError('此 score 实验的基准概率须在 (0,1)')
    if not set(table.parameter).issubset(names):
        raise ValueError('灵敏度表含未知参数')
    if 'exact' not in table: table['exact'] = np.nan
    table['p'] = table.parameter.map(dict(zip(names, probabilities)))
    table['p_fail'] = p_fail
    table['impact'] = table.p * table.estimate
    table['impact_se'] = table.p * table.se
    table['impact_ci95_low'] = table.impact - 1.96 * table.impact_se
    table['impact_ci95_high'] = table.impact + 1.96 * table.impact_se
    table['exact_impact'] = table.p * table.exact
    table['elasticity'] = table.impact / p_fail if p_fail > 0 else np.nan
    table['predicted_drop_at_1pct'] = 0.01 * table.impact
    table['predicted_drop_se_at_1pct'] = 0.01 * table.impact_se
    table['predicted_p_fail_at_1pct'] = p_fail - table.predicted_drop_at_1pct
    return table


def circuit_result_budget(result):
    """单个 ExperimentResult -> 有符号局部预算；不采样。

    B_i=p_i*g_i，SE(B_i)=p_i*SE(g_i)。概率按参数名称从实际模型读取，
    不能用扫描倍率替代 p_i。保留输入列、Diff/FD 方法、负值和旧 impact 别名。
    elasticity 只给点估计；其误差需要 failure/gradient 联合协方差，不能
    直接用 budget_se / p_L 代替。总预算也不能假设参数独立后拼接误差条。
    """
    if result.sensitivity.empty: return pd.DataFrame()
    names = tuple(dict.fromkeys(result.sensitivity.parameter))
    table = error_budget_table(result.sensitivity, result.experiment.hardware.values,
                               names, result.rate['rate'])
    table['experiment'] = result.experiment.name
    for suffix in ('', '_se', '_ci95_low', '_ci95_high'):
        table['budget'+suffix] = table['impact'+suffix]
    table['predicted_drop_1pct'] = table['predicted_drop_at_1pct']
    return table


def circuit_budget_table(comparison, *, cases=None):
    """多个电路实验 -> 统一预算表；提供 cases 可检查当前模型是否已修改。

    分层入口：本函数只拼表 -> circuit_result_budget 读模型概率 ->
    error_budget_table 实施公式。无文件写入、无绘图、无额外采样。
    """
    from .experiments import assert_current_results
    assert_current_results(cases if cases is not None else [r.experiment for r in comparison.results], comparison)
    tables = [circuit_result_budget(r) for r in comparison.results if not r.sensitivity.empty]
    return pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()


def plot_circuit_budget(table):
    """预算表 -> 每个案例一张 Diff/FD 图；只绘图，由调用者显示和关闭。"""
    import matplotlib.pyplot as plt
    figures = []
    if table.empty: return figures
    for name, group in table.groupby('experiment', sort=False):
        parameters = list(dict.fromkeys(group.parameter))
        x = np.arange(len(parameters))
        fig, ax = plt.subplots(figsize=(9, 4))
        for method, offset in [('Diff', -.12), ('FD', .12)]:
            selected = group[group.method == method].set_index('parameter').reindex(parameters)
            ax.errorbar(x+offset, selected.budget, yerr=1.96*selected.budget_se,
                        fmt='o', capsize=4, label=method)
        ax.set_xticks(x, parameters)
        ax.set_ylabel('Local budget: p_i * d(p_L)/d(p_i)')
        ax.set_title(f'{name}: error budget (approx. 95% intervals)')
        ax.axhline(0, color='gray', linewidth=.8)
        ax.grid(axis='y', alpha=.25); ax.legend(); fig.tight_layout()
        figures.append(fig)
    return figures


def save_circuit_budget(comparison, table, figures=()):
    """显式保存到正在执行的正式归档；交互无归档时返回 None。

    拒绝向已封存归档补写文件；需要另存报告时使用 StudySession.report。
    只保存已有表与图，不重新计算，也不关闭调用者的 Figure。
    """
    output = _active_output(comparison)
    if output is not None:
        table.to_csv(output/'data/error_budget.csv', index=False)
        for i, figure in enumerate(figures, 1):
            figure.savefig(output/'figures'/f'error_budget_{i:02d}.png', dpi=160, bbox_inches='tight')
    return output


def _active_output(result):
    if result.output_dir is None:
        return None
    archive = ACTIVE_RUN.get()
    if archive is None or archive.path != result.output_dir or archive.manifest['status'] != 'running':
        raise ValueError('记录已封存；请在新运行中保存 error budget')
    return result.output_dir


def add_error_budget(result):
    """给已有 FaultResult 添加表；正式执行时写入当前 data/error_budget.csv。

    交互调用仅更新 result.tables。返回同一 result，供配置复跑与 notebook 共用。
    """
    output = _active_output(result)
    rates = result.rates.set_index('target')
    table = error_budget_table(result.sensitivities, result.experiment.p,
                              result.experiment.model.parameter_names, float(rates.loc['any_target', 'rate']))
    if output is not None:
        table.to_csv(output/'data/error_budget.csv', index=False)
    result.tables['error_budget'] = table
    return result


def save_error_budget_figure(result):
    """只绘制 error_budget 表；交互返回图，正式执行另存 figures/error_budget.png。"""
    from .fault_plots import plot_error_budget
    output = _active_output(result)
    figure = plot_error_budget(result.tables['error_budget'])
    if output is not None:
        figure.savefig(output/'figures/error_budget.png', dpi=160, bbox_inches='tight')
    return figure
