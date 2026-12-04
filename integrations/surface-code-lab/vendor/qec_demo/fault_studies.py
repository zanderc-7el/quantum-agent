"""复用旧 Bell 示例的步长、重复实验、噪声扫描；只计算表格，不绘图/保存。"""
import numpy as np
import pandas as pd
from . import sampling, estimators


def step_study(exp, exact):
    """FaultExperiment + 基准精确结果 → 每个步长/方向的 FD、解析中心差分及截断偏差。"""
    run, rows = exp.config['run'], []
    for j, fraction in enumerate(exp.config['studies']['step_fractions']):
        fd = estimators.estimate_fd(exp.model, exp.p, exp.decoder, run['shots'], fraction,
                                    run['seed']+100+j, backend=run['backend'])
        finite = estimators.numerical_exact_gradient(exp.exact_at, exp.p, fraction=fraction)
        frame = fd['table'].copy()
        frame['step_fraction'] = fraction
        frame['exact_finite_difference'] = finite
        frame['exact_derivative'] = exact['gradient']
        frame['truncation_bias'] = finite-exact['gradient']
        rows.append(frame)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def repeat_study(exp, exact):
    """独立重复主比较，返回 (逐次估计, 偏差/方差/RMSE 汇总)。配置 repeats=0 时返回空表。"""
    run, settings, rows = exp.config['run'], exp.config['studies'], []
    for rep in range(settings['repeats']):
        n, seed = settings['repeat_shots'], run['seed']+1000+2*rep
        batch = sampling.simulate(exp.model, exp.p, exp.decoder, n, seed, backend=run['backend'])
        results = {'DIFF': estimators.estimate_diff(exp.model, exp.p, batch),
            'FD': estimators.estimate_fd(exp.model, exp.p, exp.decoder, n,
                run['fd_step_fraction'], seed+1, backend=run['backend'])}
        for method, result in results.items():
            rows.append(result['table'].assign(repeat=rep, method=method, exact=exact['gradient']))
    if not rows:
        return pd.DataFrame(), pd.DataFrame()
    repeats = pd.concat(rows, ignore_index=True)
    summary = []
    for (method, parameter), group in repeats.groupby(['method', 'parameter'], sort=False):
        error = group.estimate-group.exact
        summary.append(dict(method=method, parameter=parameter, repeats=len(group),
            mean_estimate=group.estimate.mean(), empirical_bias=error.mean(),
            empirical_variance=group.estimate.var(ddof=1), mean_reported_variance=(group.se**2).mean(),
            rmse=np.sqrt(np.mean(error**2))))
    return repeats, pd.DataFrame(summary)


def noise_scan(exp):
    """共同缩放 p=scale*p0；固定原解码器，返回失败率、精确值、沿缩放方向导数/SE。"""
    run, settings, rows = exp.config['run'], exp.config['studies'], []
    for i, scale in enumerate(settings['scan_scales']):
        p = scale*exp.p
        batch = sampling.simulate(exp.model, p, exp.decoder, settings['scan_shots'],
                                  run['seed']+2000+i, backend=run['backend'])
        diff, exact = estimators.estimate_diff(exp.model, p, batch), exp.exact_at(p)
        rate = estimators.binary_rate(batch.fail)
        rows.append(dict(scale=scale, p_fail=rate['rate'], ci95_low=rate['ci95_low'],
            ci95_high=rate['ci95_high'], exact_p_fail=exact['rate'],
            dpfail_dscale=diff['table']['estimate'].to_numpy() @ exp.p,
            derivative_se=np.sqrt(max(0., exp.p @ diff['covariance'] @ exp.p))))
    return pd.DataFrame(rows)


def run_studies(exp, exact):
    """批量入口供配置复跑；notebook 也可分别调用上面三个函数。"""
    repeats, benchmark = repeat_study(exp, exact)
    return dict(step_study=step_study(exp, exact), repeats=repeats,
                benchmark=benchmark, noise_scan=noise_scan(exp))
