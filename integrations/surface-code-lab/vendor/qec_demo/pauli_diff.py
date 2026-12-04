"""Categorical Pauli gradients at a fixed decoder, including boundary probabilities.

Stim extracts linear fault responses; it does NOT choose the categorical faults.
The probe's independent events are used only for response extraction. Physical
sampling selects exactly one outcome per site. Different sites are independent.
"""
from dataclasses import dataclass
from copy import deepcopy
import hashlib
import json
import math
import numpy as np
import pandas as pd

from .circuit_editor import prepare_experiment
from .circuit_model import compile_score_model
from .custom_noise import _site_channel
from .experiments import _decode, experiment_fingerprint
from .noise import add_noise
from .streaming import OnlineMoments, rate_from_counts


def _distribution(row):
    if row['placement'] == 'record':
        p = float(row['p']) if row['enabled'] else 0.
        return ('no_flip', 'record_flip'), np.array([1-p, p])
    channel = _site_channel(row)
    return tuple(channel.probabilities), np.array(list(channel.probabilities.values()))


@dataclass
class CategoricalModel:
    experiment: object
    sites: list
    outcomes: list
    probabilities: list
    responses: list

    def for_experiment(self, experiment):
        draft = prepare_experiment(experiment)
        if str(draft.ideal_circuit()) != str(prepare_experiment(self.experiment).ideal_circuit()):
            raise ValueError('传播映射不能跨电路结构复用')
        rows = draft.noise_sites().to_dict('records')
        if [r['site_id'] for r in rows] != [r['site_id'] for r in self.sites]:
            raise ValueError('传播映射的位置集合或顺序已改变')
        probabilities = []
        for old, row, outcomes in zip(self.sites, rows, self.outcomes):
            names, probs = _distribution(row)
            if names != outcomes or any(old[k] != row[k] for k in ('qubits','placement','operation_id')):
                raise ValueError('传播映射的结果空间或位置已改变')
            probabilities.append(probs)
        return CategoricalModel(experiment, rows, self.outcomes, probabilities, self.responses)

    def sample(self, rng, shots, selected=()):
        width = self.experiment.circuit.num_detectors+self.experiment.circuit.num_observables
        response = np.zeros((shots,width), dtype=bool)
        selected = set(selected)
        draws, uniforms = {}, {}
        for i,(p, mapping) in enumerate(zip(self.probabilities,self.responses)):
            u = rng.random(shots)
            cdf = np.cumsum(p); cdf[-1] = 1.
            category = np.searchsorted(cdf,u,side='right')
            response ^= mapping[category]
            if i in selected:
                draws[i], uniforms[i] = category, u
        return response, draws, uniforms


def compile_categorical_model(experiment):
    """Compile all 3/15 Pauli responses, even outcomes currently at zero probability."""
    draft = prepare_experiment(experiment)
    draft.ideal_circuit().detector_error_model()  # deterministic reference checks
    rows = draft.noise_sites().to_dict('records')
    if not rows:
        raise ValueError('电路没有可分析的噪声位置')
    outcomes, probabilities = zip(*[_distribution(r) for r in rows])
    probe = draft.copy()
    for row in rows:
        patch = probe.document['noise_overrides'].setdefault(row['site_id'], {})
        patch.update(enabled=True, parameter=None, constant=.01)
        if row['placement'] != 'record':
            width = len(row['qubits'].split(','))
            patch.update(channel=f'depolarize{width}', axis='X')
            patch.pop('pauli_probabilities', None)
    noisy = add_noise(probe.ideal_circuit(), probe.document['hardware'],
                      probe.document['rules'], edit_plan=probe.document)
    # This model is only a labeled structural probe, never the sampling law.
    extracted = compile_score_model(noisy)
    nd = experiment.circuit.num_detectors
    width = nd+experiment.circuit.num_observables
    tagged = {}
    for instruction in extracted.dem.flattened():
        if instruction.type != 'error': continue
        vector = np.zeros(width,dtype=bool)
        for target in instruction.targets_copy():
            if target.is_relative_detector_id(): vector[target.val] ^= True
            elif target.is_logical_observable_id(): vector[nd+target.val] ^= True
            else: raise ValueError('传播探针包含未知目标')
        tagged[instruction.tag] = vector
    lookup = {(r.site_id,r.pauli):tagged[r.event] for r in noisy.events.itertuples()}
    responses = []
    for row, names in zip(rows,outcomes):
        mapping = np.zeros((len(names),width),dtype=bool)
        for a,name in enumerate(names[1:],1):
            key = row['site_id'],name
            if key not in lookup:
                raise ValueError(f'传播探针缺少 {key}')
            mapping[a] = lookup[key]
        responses.append(mapping)
    return CategoricalModel(experiment, rows, list(outcomes), list(probabilities), responses)


def _validate(shots, batch_size, seed, estimator):
    for name,value,minimum in [('shots',shots,2),('batch_size',batch_size,1),('seed',seed,0)]:
        if isinstance(value,bool) or not isinstance(value,int) or value < minimum:
            raise ValueError(f'{name} 必须为至少 {minimum} 的整数')
    if estimator not in ('conditional','score'):
        raise ValueError('estimator 为 conditional 或 score')


def _summary(mean, variance, n, low, high):
    se = math.sqrt(max(0.,float(variance)))
    # Maurer & Pontil (2009), Theorem 4, applied to Z and -Z with alpha/2
    # each: log(4/alpha)=log(80). variance is sample_variance / n.
    # https://arxiv.org/abs/0907.3740
    radius = math.sqrt(2*math.log(80))*se + 7*(high-low)*math.log(80)/(3*(n-1))
    return dict(estimate=float(mean), se=se,
                ci95_low=max(low,float(mean)-radius), ci95_high=min(high,float(mean)+radius),
                normal95_low=float(mean)-1.96*se, normal95_high=float(mean)+1.96*se,
                interval='pointwise empirical Bernstein 95%; normal95 is an additional approximation')


def plan_component_counts(plan):
    """每个目标位置的保守非恒等结果数（4**宽−1，含结构零）。

    预算用它计算解码上界；实际解码时结构零会被跳过，所以真实值不超过该上界。
    """
    counts = []
    for qubits in plan.changes['qubits']:
        width = len(str(qubits).split(','))
        counts.append(4 ** width - 1)
    return counts


def decoder_cost_per_background(*, estimator='conditional', component_counts, compare=False):
    """每个背景样本的解码次数上界，与 run_noise_diff 的实际执行逻辑同源。

    conditional：原始失败 1 次 + 每个目标位置 I 一次 + 每个非恒等成分一次；
    score：每个背景只解原始失败一次（成分用分类概率权重，不再逐成分解码）；
    compare_to 额外解联合干预一次；恰好两个目标位置时再解两次单位置干预。
    结构零不扣减，因此这是上界；真实执行次数另由 run_noise_diff 的 metadata 给出。
    """
    if estimator not in ('conditional', 'score'):
        raise ValueError('estimator 为 conditional 或 score')
    counts = [int(value) for value in component_counts]
    if any(value < 0 for value in counts):
        raise ValueError('component_counts 不能为负')
    cost = 1
    if estimator == 'conditional':
        cost += len(counts) + sum(counts)
    if compare:
        cost += 1 + (2 if len(counts) == 2 else 0)
    return cost


def decoder_signature(experiment):
    """固定解码器的内容签名：类型、DEM 文本、维度及影响解码行为的配置。

    与 experiment_fingerprint 不同，这里绑定 decoder_dem（含权重），用于 P2/P4
    防止把另一噪声工作点训练出的解码器结果混入当前研究；不改动旧归档协议。
    """
    decoder = getattr(experiment, 'decoder', None)
    dem = getattr(experiment, 'decoder_dem', None)
    if decoder is None or dem is None:
        raise ValueError('需要带固定解码器的 Experiment')
    kind = getattr(decoder, 'kind', None)
    payload = dict(kind=kind, dem=str(dem),
                   num_detectors=getattr(decoder, 'num_detectors', None),
                   num_observables=getattr(decoder, 'num_observables', None),
                   correlated=kind == 'pymatching_correlated')
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def run_noise_diff(experiment, *, site_ids=None, selector=None, shots=100_000, seed=20261028,
                   batch_size=2000, estimator='conditional', compare_to=None, _model=None):
    """Analyze actual site probabilities, relative to the identity outcome.

    conditional: E[F(force a)-F(force I)], valid at all simplex boundaries.
    score: E[F*(1[a]/q_a-1[I]/q_I)], requires strictly positive selected entries.
    compare_to optionally evaluates finite edits using common categorical uniforms;
    unselected sites must remain unchanged and the exact same decoder is required.
    Results retain signs and covariance; budgets are not failure-cause fractions.
    """
    _validate(shots,batch_size,seed,estimator)
    if site_ids is not None and selector is not None:
        raise ValueError('site_ids 与 selector 二选一')
    draft = prepare_experiment(experiment)
    if selector is not None: site_ids = draft.select_noise(**selector)
    if site_ids is None:
        raise ValueError('请明确指定 site_ids 或 selector；全局分析可显式传入全部位置编号')
    ids = [site_ids] if isinstance(site_ids,str) else list(site_ids)
    model = compile_categorical_model(experiment) if _model is None else _model.for_experiment(experiment)
    index = {r['site_id']:i for i,r in enumerate(model.sites)}
    if not ids or len(set(ids)) != len(ids) or set(ids)-set(index):
        raise ValueError('目标位置必须有效、非空且不重复')
    selected = [index[k] for k in ids]
    other = None
    if compare_to is not None:
        if compare_to.decoder is not experiment.decoder:
            raise ValueError('干预比较必须固定同一个解码器对象')
        other = model.for_experiment(compare_to)
        for i in range(len(model.sites)):
            if i not in selected and not np.array_equal(model.probabilities[i],other.probabilities[i]):
                raise ValueError('compare_to 修改了未选中的位置')
    components, slices, bounds = [], {}, []
    for i in selected:
        p, names, row = model.probabilities[i],model.outcomes[i],model.sites[i]
        if estimator == 'score' and np.any(p <= 0):
            raise ValueError(f'{row["site_id"]} 含零概率；请使用 conditional，不能用 epsilon 修改真实分布')
        start = len(components)
        for a,name in enumerate(names[1:],1):
            structural_zero = not np.any(model.responses[i][a])
            bounds.append((0.,0.) if structural_zero else (-1.,1.) if estimator=='conditional' else (-1/p[0],1/p[a]))
            components.append(dict(site_id=row['site_id'],outcome=name,parameter=row['site_id']+':'+name,
                qubits=row['qubits'],round=row['round'],tick=row['tick'],role=row['role'],category=row['category'],
                probability=float(p[a]),identity_probability=float(p[0]),structural_zero=structural_zero,
                boundary=bool(p[a]==0 or p[0]==0),estimator=estimator))
            if other:
                components[-1]['comparison_probability'] = float(other.probabilities[i][a])
        slices[i] = slice(start,len(components))
    width = len(components)
    joint_names = ['paired_drop'] if other else []
    if other and len(selected)==2:
        joint_names += ['only_A_drop','only_B_drop','interaction','shapley_A','shapley_B']
    moments = OnlineMoments(1+width+len(joint_names))
    rng = np.random.default_rng(seed)
    nd = experiment.circuit.num_detectors
    decode_evaluations = 0

    def decode(response):
        nonlocal decode_evaluations
        decode_evaluations += len(response)
        return _decode(experiment,response[:,:nd],response[:,nd:]).astype(float)

    for offset in range(0,shots,batch_size):
        n = min(batch_size,shots-offset)
        response, draws, uniforms = model.sample(rng,n,selected)
        failure = decode(response)
        values = np.zeros((n,1+width+len(joint_names)))
        values[:,0] = failure
        for i in selected:
            sl = slices[i]; p = model.probabilities[i]
            if estimator=='conditional':
                background = response ^ model.responses[i][draws[i]]
                f_identity = decode(background)
                for a in range(1,len(p)):
                    if components[sl.start+a-1]['structural_zero']: continue
                    values[:,1+sl.start+a-1] = decode(background ^ model.responses[i][a])-f_identity
            else:
                for a in range(1,len(p)):
                    if components[sl.start+a-1]['structural_zero']: continue
                    values[:,1+sl.start+a-1] = failure*((draws[i]==a)/p[a]-(draws[i]==0)/p[0])
        if other:
            altered = response.copy(); single = []
            for i in selected:
                cdf = np.cumsum(other.probabilities[i]); cdf[-1] = 1.
                new_draw = np.searchsorted(cdf,uniforms[i],side='right')
                change = model.responses[i][draws[i]] ^ model.responses[i][new_draw]
                altered ^= change
                if len(selected)==2: single.append(failure-decode(response ^ change))
            drop = failure-decode(altered)
            extra = [drop]
            if len(selected)==2:
                a,b = single
                extra += [a,b,drop-a-b,(a+drop-b)/2,(b+drop-a)/2]
            values[:,1+width:] = np.column_stack(extra)
        moments.update(values)
    covariance = moments.covariance
    records = []
    for j,component in enumerate(components):
        row = dict(component, **_summary(moments.mean[j+1],covariance[j+1,j+1],shots,*bounds[j]))
        p = component['probability']
        row.update(budget=p*row['estimate'],budget_se=p*row['se'],
                   budget_ci95_low=p*row['ci95_low'],budget_ci95_high=p*row['ci95_high'])
        if other:
            change = p-component['comparison_probability']
            ends = [change*row['ci95_low'],change*row['ci95_high']]
            row.update(edit_benefit=change*row['estimate'],edit_benefit_se=abs(change)*row['se'],
                       edit_benefit_ci95_low=min(ends),edit_benefit_ci95_high=max(ends))
        records.append(row)
    table = pd.DataFrame(records)
    names = table.parameter.tolist()
    tables = dict(component_sensitivity=table,
                  component_covariance=pd.DataFrame(covariance[1:1+width,1:1+width],index=names,columns=names))

    def linear(weights):
        lo = sum(w*bounds[j][0] if w>=0 else w*bounds[j][1] for j,w in enumerate(weights))
        hi = sum(w*bounds[j][1] if w>=0 else w*bounds[j][0] for j,w in enumerate(weights))
        return _summary(weights @ moments.mean[1:1+width],
                        weights @ covariance[1:1+width,1:1+width] @ weights,shots,lo,hi)

    budgets, changes = [], []
    total_weights = np.zeros(width)
    for i in selected:
        row, sl = model.sites[i],slices[i]
        weights = np.zeros(width); weights[sl] = model.probabilities[i][1:]
        budgets.append(dict(site_id=row['site_id'],qubits=row['qubits'],round=row['round'],role=row['role'],
                            actual_error_probability=float(sum(weights)),**linear(weights)))
        if other:
            weights[sl] = model.probabilities[i][1:]-other.probabilities[i][1:]
            total_weights += weights
            changes.append(dict(site_id=row['site_id'],**linear(weights),
                                 meaning='finite single-site edit benefit with all other sites fixed'))
    tables['site_budget'] = pd.DataFrame(budgets)
    if other:
        tables['single_site_benefit'] = pd.DataFrame(changes)
        prediction = linear(total_weights)
        tables['prediction'] = pd.DataFrame([dict(predicted_drop=prediction.pop('estimate'),**prediction,
            exact_single_site=len(selected)==1,
            note='single-site exact in actual probabilities; multiple-site sum omits interactions')])
        # Four configurations are paired, so calculate all intervals from per-shot
        # contrasts. Never apply an independent-rate CI to these paired samples.
        limits = {'paired_drop':(-1,1),'only_A_drop':(-1,1),'only_B_drop':(-1,1),
                  'interaction':(-2,2),'shapley_A':(-1,1),'shapley_B':(-1,1)}
        tables['paired_effects'] = pd.DataFrame([dict(metric=name,
            **_summary(moments.mean[1+width+j],covariance[1+width+j,1+width+j],shots,*limits[name]))
            for j,name in enumerate(joint_names)])
    full_names = ['failure']+names+joint_names
    tables['joint_covariance'] = pd.DataFrame(covariance,index=full_names,columns=full_names)
    failures = int(round(moments.mean[0]*shots))
    tables['gradient_rate'] = pd.DataFrame([rate_from_counts(shots,failures)])
    metadata = dict(estimator=estimator,shots=shots,seed=seed,batch_size=batch_size,
        decoder_evaluations=decode_evaluations,selected_sites=ids,decoder_policy='fixed',
        coordinates='actual nonidentity outcome probabilities; identity compensates; boundary directions must be feasible',
        sampling='independent categorical sites; shared background within a shot',
        budget_semantics='signed single-site removal benefit; not additive failure-cause shares',
        confidence='pointwise empirical Bernstein 95%; normal95 auxiliary; no simultaneous coverage guarantee',
        fingerprint=experiment_fingerprint(experiment),
        comparison_fingerprint=experiment_fingerprint(compare_to) if other else None,
        experiment_plan=deepcopy(draft.document))
    return dict(tables=tables,metadata=metadata)


def run_pauli_study(plan, *, shots=100_000, seed=20261028, estimator='conditional'):
    """Split one background-shot budget across before/after gradient workpoints."""
    _validate(shots,2000,seed,estimator)
    if shots < 4: raise ValueError('前后梯度分析合计至少需要 4 个背景样本')
    model = compile_categorical_model(plan.before)
    ids = plan.changes.site_id.tolist()
    if estimator=='score':
        for point in (model,model.for_experiment(plan.after)):
            for row,probs in zip(point.sites,point.probabilities):
                if row['site_id'] in ids and np.any(probs <= 0):
                    raise ValueError('前后工作点含零概率；请使用 conditional，不能用 epsilon 修改真实分布')
    seeds = [int(s.generate_state(1,dtype=np.uint64)[0]) for s in np.random.SeedSequence(seed).spawn(2)]
    before = run_noise_diff(plan.before,site_ids=ids,shots=shots//2,seed=seeds[0],estimator=estimator,
                            compare_to=plan.after,_model=model)
    after = run_noise_diff(plan.after,site_ids=ids,shots=shots-shots//2,seed=seeds[1],estimator=estimator,_model=model)
    tables = {name+'_'+label: table for label,result in [('before',before),('after',after)]
              for name,table in result['tables'].items()}
    tables['prediction'] = before['tables']['prediction']
    return dict(tables=tables,metadata=dict(before=before['metadata'],after=after['metadata'],
        total_background_shots=shots,total_decoder_evaluations=before['metadata']['decoder_evaluations']+after['metadata']['decoder_evaluations']))


def noise_analysis_matrices(result, *, stage='after', quantity='budget'):
    """Return site matrices for probability/sensitivity/budget/edit_benefit.

    Identity is a dependent coordinate, displayed as NaN (not an independent
    zero-sensitivity parameter). Probability matrices include its probability.
    Readout flips use a 1x2 classical probability table instead of Pauli axes.
    """
    if stage not in ('before','after'): raise ValueError('stage 为 before 或 after')
    column = {'sensitivity':'estimate'}.get(quantity,quantity)
    allowed = ('probability','estimate','budget','edit_benefit','se','ci95_low','ci95_high',
               'budget_se','budget_ci95_low','budget_ci95_high','edit_benefit_se',
               'edit_benefit_ci95_low','edit_benefit_ci95_high')
    if column not in allowed: raise ValueError(f'quantity 支持 {allowed} 或 sensitivity')
    tables = result['tables']
    table = tables.get('component_sensitivity_'+stage,tables.get('component_sensitivity'))
    if table is None or column not in table:
        raise ValueError('结果未包含所选工作点/指标；请运行分类梯度分析，编辑收益仅在比较工作点提供')
    matrices = {}
    for identity,group in table.groupby('site_id',sort=False):
        row = group.iloc[0]
        qs = row.qubits.split(',')
        if row.outcome == 'record_flip':
            frame = pd.DataFrame([[np.nan,np.nan]],index=[f'q{qs[0]} record'],columns=['no_flip','record_flip'])
            for r in group.itertuples(): frame.loc[frame.index[0],r.outcome] = getattr(r,column)
        elif len(qs)==1:
            frame = pd.DataFrame([[np.nan]*4],index=[f'q{qs[0]}'],columns=list('IXYZ'))
            for r in group.itertuples(): frame.loc[frame.index[0],r.outcome] = getattr(r,column)
        else:
            frame = pd.DataFrame(np.nan,index=pd.Index(list('IXYZ'),name=f'q{qs[0]}'),
                                  columns=pd.Index(list('IXYZ'),name=f'q{qs[1]}'))
            for r in group.itertuples(): frame.loc[r.outcome[0],r.outcome[1]] = getattr(r,column)
        if column=='probability': frame.iloc[0,0] = row.identity_probability
        frame.attrs.update(site_id=identity,stage=stage,quantity=quantity,estimator=row.estimator)
        matrices[identity] = frame
    return matrices


def show_noise_analysis(result, *, stage='after'):
    """Notebook probability, signed sensitivity and budget matrices, with bounds."""
    from html import escape
    from IPython.display import HTML, display
    quantities = ['probability','sensitivity','budget']
    table = result['tables'].get('component_sensitivity_'+stage,result['tables'].get('component_sensitivity'))
    if table is not None and 'edit_benefit' in table: quantities.append('edit_benefit')
    matrices = {q:noise_analysis_matrices(result,stage=stage,quantity=q) for q in quantities}
    labels = dict(probability='发生概率',sensitivity='敏感度（成分替代 I/II）',budget='局部预算 q × 梯度',
                  edit_benefit='本次单点修改收益（正值为改善）')
    out = ['<div style="font-family:sans-serif;">']
    for identity in matrices['probability']:
        out.append(f'<p><b>{escape(identity)} | {stage}</b></p><div style="display:flex;flex-wrap:wrap;gap:18px;">')
        for quantity in quantities:
            frame = matrices[quantity][identity]
            out.append('<div><b>'+labels[quantity]+'</b>')
            out.append(frame.to_html(float_format=lambda x:f'{x:.5g}',na_rep='—',border=1))
            out.append('</div>')
        out.append('</div>')
    out.append('<p>— 表示 I/II 为依赖坐标；预算不是失败原因百分比。负值保留。零样本变化不等于真实影响为零。</p></div>')
    display(HTML(''.join(out)))
    display(table[['site_id','outcome','estimate','se','ci95_low','ci95_high','budget','budget_ci95_low','budget_ci95_high']])
    return matrices


def aggregate_noise_budget(result, *, by='role', stage='after'):
    """Aggregate signed local budgets with joint covariance, without normalization.

    A multi-site total is a scaling-direction sensitivity, NOT the finite benefit
    of removing all those sites together. Only previously selected sites count.
    """
    if stage not in ('before','after'): raise ValueError('stage 为 before 或 after')
    columns = [by] if isinstance(by,str) else list(by)
    if not columns or set(columns)-{'site_id','round','role','category','qubits'}:
        raise ValueError('by 支持 site_id、round、role、category、qubits')
    tables = result['tables']
    suffix = '_'+stage if 'component_sensitivity_'+stage in tables else ''
    table = tables['component_sensitivity'+suffix]
    covariance = tables['component_covariance'+suffix].loc[table.parameter,table.parameter].to_numpy()
    meta = result['metadata'].get('gradient_analysis')
    if meta:
        meta = meta[stage]
    elif stage in result['metadata'] and 'shots' in result['metadata'][stage]:
        meta = result['metadata'][stage]
    else:
        meta = result['metadata']
    n = meta['shots']
    records = []
    for key,group in table.groupby(columns,sort=False):
        key = key if isinstance(key,tuple) else (key,)
        weights = np.where(table.parameter.isin(group.parameter),table.probability,0.)
        weights = np.where(table.structural_zero,0.,weights)
        if meta['estimator']=='conditional': low,high = -weights.sum(),weights.sum()
        else:
            low = -np.sum(weights/table.identity_probability.to_numpy())
            high = np.sum(weights/table.probability.to_numpy())
        row = dict(zip(columns,key))
        row.update(site_count=int(group.site_id.nunique()),
                   **_summary(weights@table.estimate.to_numpy(),weights@covariance@weights,n,low,high))
        row['meaning'] = 'sum of local scaling sensitivities over selected sites; not additive failure attribution'
        records.append(row)
    return pd.DataFrame(records)
