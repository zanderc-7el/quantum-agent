"""Specified local probability interventions, evaluated with a fixed decoder."""
from dataclasses import dataclass, replace
from copy import deepcopy
from pathlib import Path
from datetime import datetime
import json
import platform
import uuid

import numpy as np
import pandas as pd

from .circuit_editor import prepare_experiment
from .experiments import run_experiment, experiment_fingerprint


@dataclass
class LocalNoisePlan:
    original: object
    before: object
    after: object
    changes: pd.DataFrame


def prepare_local_noise(base, targets):
    """Targets have a selector and either scale or new_reference_p.

    Changes apply to parameter probabilities (ordinary idle may apply a duration
    transform). The returned table includes actual site probabilities as well.
    Each selected site gets its own parameter, preserving heterogeneous inputs.
    """
    if not targets:
        raise ValueError('至少指定一个目标')
    draft = prepare_experiment(base)
    original = draft.noise_sites().set_index('site_id')
    seen, records = set(), []
    for target in targets:
        if set(target) - {'selector', 'scale', 'new_reference_p'}:
            raise ValueError('目标只支持 selector、scale、new_reference_p')
        if ('scale' in target) == ('new_reference_p' in target):
            raise ValueError('scale 和 new_reference_p 二选一')
        selector = dict(target['selector'])
        for identity in draft.select_noise(**selector):
            if identity in seen:
                raise ValueError('目标位置重复：'+identity)
            seen.add(identity)
            row = original.loc[identity]
            if not row.enabled or pd.isna(row.parameter):
                raise ValueError('第一版仅支持已启用、绑定可调参数的位置')
            old = float(row.reference_p)
            new = float(target['new_reference_p'] if 'new_reference_p' in target else old*target['scale'])
            if not np.isfinite(new) or not 0 <= new <= 1:
                raise ValueError('新概率必须在 [0, 1]')
            parameter = 'p_local_'+identity
            if parameter in draft.document['hardware']['parameters']:
                raise ValueError('局部参数名已存在，请从原始基准重新建立方案')
            draft.noise.set(site_ids=[identity], parameter=parameter, value=old)
            records.append(dict(site_id=identity, round=int(row['round']), tick=int(row.tick),
                                qubits=row.qubits, role=row.role, parameter=parameter,
                                original_parameter=row.parameter, old_reference_p=old,
                                new_reference_p=new, old_p=float(row.p)))
    before = draft.compile()
    # The original decoder, not a newly fitted one, defines both experiments.
    before = replace(before, decoder=base.decoder, decoder_dem=base.decoder_dem)
    after = before.with_parameters(**{r['parameter']:r['new_reference_p'] for r in records})
    after = replace(after, decoder=base.decoder, decoder_dem=base.decoder_dem)
    a = before.noise_sites().set_index('site_id')
    b = after.noise_sites().set_index('site_id')
    pd.testing.assert_series_equal(original.p.sort_index(), a.p.sort_index())
    untouched = original.index.difference(list(seen))
    pd.testing.assert_series_equal(original.loc[untouched, 'p'], b.loc[untouched, 'p'])
    if str(before.ideal_circuit) != str(after.ideal_circuit):
        raise ValueError('此分析不允许改变电路结构')
    for r in records:
        r['new_p'] = float(b.loc[r['site_id'], 'p'])
    return LocalNoisePlan(base, before, after, pd.DataFrame(records))


def difference_summary(before, after):
    """Independent samples: Wilson-based Newcombe difference interval.

    Positive drop means improvement. Relative drop is a point estimate only.
    The interval avoids zero-width conclusions when no failures are observed.
    """
    p, q = before['rate'], after['rate']
    drop = p-q
    low = drop-np.hypot(p-before['ci95_low'], after['ci95_high']-q)
    high = drop+np.hypot(before['ci95_high']-p, q-after['ci95_low'])
    return dict(drop=drop, drop_ci95_low=max(-1., low), drop_ci95_high=min(1., high),
                relative_drop=drop/p if p else np.nan,
                conclusion=('检测到改善' if low > 0 else '检测到恶化' if high < 0 else '暂不能分辨收益'),
                interval='independent Wilson-Newcombe approx. 95%')


def _settings(shots, diff_shots, scan_shots, seed, scan_fractions, run_diff, diff_estimator='auto'):
    for name, value in [('shots',shots),('diff_shots',diff_shots),('scan_shots',scan_shots)]:
        if isinstance(value, bool) or not isinstance(value, int) or value < 2:
            raise ValueError(name+' 必须为至少 2 的整数')
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError('seed 必须为非负整数')
    fractions = [float(v) for v in scan_fractions]
    if len(set(fractions)) != len(fractions) or any(not np.isfinite(v) or not 0 <= v <= 1 for v in fractions):
        raise ValueError('扫描进度必须为 [0,1] 内不重复的数')
    if diff_estimator not in ('auto','legacy','conditional','score'):
        raise ValueError('diff_estimator 为 auto、legacy、conditional 或 score')
    return dict(shots=shots, diff_shots=diff_shots, scan_shots=scan_shots, seed=seed,
                run_diff=bool(run_diff), scan_fractions=fractions, diff_estimator=diff_estimator)


def _categorical(plan, estimator):
    if getattr(plan, 'custom_pauli', False) and estimator=='legacy':
        raise ValueError('Pauli 概率表不能使用 legacy 独立事件估计器；请选择 conditional 或 score')
    return getattr(plan,'custom_pauli',False) or estimator in ('conditional','score')


def budget_table(*, shots=100_000, run_diff=False, diff_shots=100_000,
                 scan_fractions=(), scan_shots=100_000, seed=20261028, diff_estimator='auto', plan=None):
    s = _settings(shots, diff_shots, scan_shots, seed, scan_fractions, run_diff, diff_estimator)
    if run_diff and diff_estimator in ('conditional','score') and plan is None:
        raise ValueError('分类梯度预算需要 plan=plan，以计算目标结果数量和解码次数')
    rows = [('before',shots),('after',shots)]
    categorical = plan is not None and _categorical(plan,diff_estimator)
    if run_diff:
        if categorical:
            if diff_shots < 4: raise ValueError('前后梯度分析合计至少需要 4 个背景样本')
            rows += [('target_diff_before',diff_shots//2),('target_diff_after',diff_shots-diff_shots//2)]
        else: rows.append(('target_diff_at_before',diff_shots))
    rows += [(f'scan_{t:g}',scan_shots) for t in s['scan_fractions'] if t not in (0.,1.)]
    result = pd.DataFrame(rows, columns=['stage','shots'])
    if categorical and run_diff:
        from .pauli_diff import decoder_cost_per_background, plan_component_counts
        counts = plan_component_counts(plan)
        estimator = 'score' if diff_estimator == 'score' else 'conditional'
        factors = {'target_diff_before': decoder_cost_per_background(
                       estimator=estimator, component_counts=counts, compare=True),
                   'target_diff_after': decoder_cost_per_background(
                       estimator=estimator, component_counts=counts)}
        result['decoder_evaluations_upper'] = [n*factors.get(stage,1) for stage,n in rows]
    else:
        result['decoder_evaluations_upper'] = result.shots
    return result


def run_local_noise(plan, *, shots=100_000, run_diff=False, diff_shots=100_000,
                    scan_fractions=(), scan_shots=100_000, seed=20261028, diff_estimator='auto'):
    s = _settings(shots, diff_shots, scan_shots, seed, scan_fractions, run_diff, diff_estimator)
    categorical = _categorical(plan,diff_estimator)
    if run_diff and categorical and diff_shots < 4:
        raise ValueError('前后梯度分析合计至少需要 4 个背景样本')
    if run_diff and not categorical and any(not 0 < p < 1 for p in plan.changes.old_reference_p):
        raise ValueError('局部 Diff 要求修改前的目标参数在概率内部')
    streams = np.random.SeedSequence(seed).spawn(3+len(s['scan_fractions']))
    seeds = [int(x.generate_state(1, dtype=np.uint64)[0]) for x in streams]
    def rate(case, count, selected_seed):
        return run_experiment(case, shots=count, methods=('rate',), parameters=(),
                              seed=selected_seed, store_contributions=False).rate
    old = rate(plan.before, shots, seeds[0])
    new = rate(plan.after, shots, seeds[1])
    changes = plan.changes.copy()
    # Deep-copy nested probability dicts: a shallow DataFrame copy would keep
    # sharing them with the live plan, so later plan edits would rewrite this result.
    for column in ('old_probabilities', 'new_probabilities'):
        if column in changes:
            changes[column] = changes[column].map(
                lambda value: dict(value) if isinstance(value, dict) else value)
    tables = dict(changes=changes,
                  rates=pd.DataFrame([dict(stage='before', seed=seeds[0], **old), dict(stage='after', seed=seeds[1], **new)]),
                  effect=pd.DataFrame([difference_summary(old,new)]))
    gradient_metadata = None
    if run_diff and categorical:
        from .pauli_diff import run_pauli_study
        study = run_pauli_study(plan,shots=diff_shots,seed=seeds[2],
                                estimator='conditional' if diff_estimator=='auto' else diff_estimator)
        tables.update(study['tables'])
        gradient_metadata = study['metadata']
    elif run_diff:
        parameters = tuple(plan.changes.parameter)
        result = run_experiment(plan.before, shots=diff_shots, parameters=parameters,
                                methods=('diff',), seed=seeds[2], store_contributions=False)
        delta = (plan.changes.old_reference_p-plan.changes.new_reference_p).to_numpy()
        gradient = result.sensitivity.set_index('parameter').loc[list(parameters),'estimate'].to_numpy()
        predicted = float(delta @ gradient)
        se = float(np.sqrt(max(0., delta @ result.covariance @ delta)))
        tables['target_sensitivity'] = result.sensitivity
        tables['target_covariance'] = pd.DataFrame(result.covariance, index=parameters, columns=parameters)
        tables['prediction'] = pd.DataFrame([dict(predicted_drop=predicted, se=se,
            ci95_low=predicted-1.96*se, ci95_high=predicted+1.96*se,
            note='修改前工作点的一阶预测；区间不包含非线性截断误差')])
    scan = []
    for i,t in enumerate(s['scan_fractions']):
        if t in (0.,1.):
            rr = old if t == 0 else new
            selected_seed = seeds[0 if t == 0 else 1]
        else:
            if getattr(plan, 'custom_pauli', False):
                case = plan.at_fraction(t)
            else:
                values = {r.parameter: r.old_reference_p+t*(r.new_reference_p-r.old_reference_p)
                          for r in plan.changes.itertuples()}
                case = plan.before.with_parameters(**values)
                case = replace(case, decoder=plan.original.decoder, decoder_dem=plan.original.decoder_dem)
            selected_seed = seeds[3+i]
            rr = rate(case, scan_shots, selected_seed)
        effect = difference_summary(old,rr) if t != 0 else dict(drop=0.,drop_ci95_low=0.,drop_ci95_high=0.,relative_drop=0.,conclusion='基准复用')
        scan.append(dict(fraction=t, reused=t in (0.,1.), seed=selected_seed, **rr, **effect))
    if scan: tables['scan'] = pd.DataFrame(scan)
    tables['budget'] = budget_table(plan=plan,**s)
    # Freeze provenance now, so later notebook edits cannot relabel old results.
    from .pauli_diff import decoder_signature  # 局部导入：pauli_diff 依赖 custom_noise/local_noise_study
    metadata = dict(settings=s, decoder_policy='fixed_original_baseline',
        decoder_signature=decoder_signature(plan.original),
        sampling=('main/scan: independent streams; gradient interventions: paired within each background'
                  if gradient_metadata else 'independent streams; not paired'),
        total_simulated_shots=int(tables['budget'].shots.sum()), python=platform.python_version(),
        fingerprints={k:experiment_fingerprint(v) for k,v in [('original',plan.original),('before',plan.before),('after',plan.after)]},
        decoder_dem=str(plan.original.decoder_dem),
        before_plan=deepcopy(prepare_experiment(plan.before).document),
        after_plan=deepcopy(prepare_experiment(plan.after).document),
        original_plan=deepcopy(prepare_experiment(plan.original).document))
    metadata['gradient_analysis'] = gradient_metadata
    metadata['total_decoder_evaluations'] = (metadata['total_simulated_shots']-diff_shots+
        gradient_metadata['total_decoder_evaluations']) if gradient_metadata else metadata['total_simulated_shots']
    metadata['shots_definition'] = 'native shots plus independent gradient background samples; decoder work reported separately'
    return dict(tables=tables, metadata=metadata,
                circuits=dict(before=str(plan.before.circuit),after=str(plan.after.circuit)))


def plot_local_noise(result):
    import matplotlib.pyplot as plt
    tables = result['tables']
    fig, axes = plt.subplots(1,2,figsize=(10,3.5))
    r = tables['rates']
    axes[0].errorbar([0,1],r.rate,yerr=[r.rate-r.ci95_low,r.ci95_high-r.rate],fmt='o',capsize=4)
    axes[0].set(xticks=[0,1],xticklabels=['Before','After'],ylabel='Logical failure probability',title='Fixed baseline decoder')
    e = tables['effect'].iloc[0]
    axes[1].errorbar([0],[e['drop']],yerr=[[e['drop']-e.drop_ci95_low],[e.drop_ci95_high-e['drop']]],fmt='o',capsize=4)
    axes[1].axhline(0,color='gray',lw=.8)
    axes[1].set(xticks=[0],xticklabels=['Before - after'],ylabel='Absolute improvement',title='Approx. 95% interval')
    fig.tight_layout()
    figures=[fig]
    if 'scan' in tables:
        r=tables['scan'].sort_values('fraction')
        fig,ax=plt.subplots(figsize=(6,3.5))
        ax.errorbar(r.fraction,r.rate,yerr=[r.rate-r.ci95_low,r.ci95_high-r.rate],fmt='o-',capsize=4)
        ax.set(xlabel='Fraction of specified change (0=before, 1=after)',ylabel='Logical failure probability')
        fig.tight_layout(); figures.append(fig)
    return figures


def save_local_noise(result, directory, figures=()):
    """Analysis snapshot, not a full source/environment replay archive."""
    path=Path(directory)/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    path.mkdir(parents=True,exist_ok=False)
    for name,table in result['tables'].items():
        table.to_csv(path/(name+'.csv'),index='covariance' in name,encoding='utf-8-sig')
    (path/'metadata.json').write_text(json.dumps(result['metadata'],ensure_ascii=False,indent=2),encoding='utf8')
    for name,circuit in result['circuits'].items():
        (path/(name+'.stim')).write_text(circuit,encoding='utf8')
    for i,fig in enumerate(figures):fig.savefig(path/f'figure_{i+1}.png',dpi=160,bbox_inches='tight')
    return path
