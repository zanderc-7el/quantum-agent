"""Offline literature observations, with explicit provenance and comparison roles."""

from functools import lru_cache
import json
from pathlib import Path
from time import monotonic, perf_counter

from .common import APIError


def _model_kind(source, curve):
    if curve.get('model_kind'):
        return curve['model_kind']
    # Arnold Fig. 3 averages publish the detected excited-state probability and
    # an author fit. Their delay axes and observables also admit our Bloch model.
    if (source['id'] == 'arnold-optical-readout' and curve.get('author_simulation')
            and curve.get('x_label') == '延迟时间' and curve['x_unit'] in ('μs','µs')
            and curve.get('y_label') == '激发态检出概率' and curve['y_unit'] == '1'):
        return {'t1':'decay', 'ramsey':'damped_cosine'}.get(curve['experiment'])
    return None


def _observable_key(curve):
    # Only calibrated, identified quantities can share axes across devices.
    # The readout probability includes assignment errors and differs from P1.
    if curve['y_unit'] == '1':
        return {'激发态布居':'excited_state_population',
                '激发态检出概率':'detected_excited_probability'}.get(curve.get('y_label'))
    return None


@lru_cache(maxsize=4)
def _load(root):
    sources, curves = [], {}
    for manifest in sorted((Path(root) / 'data/published').glob('*/manifest.json')):
        for source in json.loads(manifest.read_text(encoding='utf-8'))['sources']:
            header = {key: value for key, value in source.items() if key != 'curves'}
            summaries = []
            for curve in source['curves']:
                key = curve['id']
                if key in curves:
                    raise ValueError(f'Duplicate literature curve: {key}')
                curves[key] = (header, curve)
                summaries.append({field: curve[field] for field in
                                  ('id', 'label', 'experiment', 'x_unit', 'y_unit')})
                summaries[-1].update(x_label=curve.get('x_label'), y_label=curve.get('y_label'),
                                     observableKey=_observable_key(curve))
                summaries[-1]['hasLocalModel'] = _model_kind(source, curve) in ('decay', 'damped_cosine')
                summaries[-1]['hasAuthorModel'] = bool(curve.get('author_simulation'))
                summaries[-1].update(points=len(curve['x']), comparisonType=(
                    'published' if curve.get('author_simulation') else
                    'repeat' if curve.get('calibration_curve_id') else
                    'model' if curve.get('model_kind') else 'measurement'))
            sources.append({**header, 'curves': summaries})
    # Put sources with a paired author model first, followed by other measured data.
    sources.sort(key=lambda s: (not any(c['comparisonType'] == 'published' for c in s['curves']),
                                not s['curves'], -int(s['year']), s['id']))
    return sources, curves


def catalog(root):
    sources, curves = _load(root)
    return {'sources': sources, 'counts': {'sources': len(sources), 'curves': len(curves),
            'points': sum(len(c['x']) for _, c in curves.values()),
            'numericSources': sum(bool(s['curves']) for s in sources)}}


@lru_cache(maxsize=12)
def measured_grid(root, grid_id):
    from math import isfinite
    members = [(source, c) for source, c in _load(root)[1].values() if c.get('grid_id')==grid_id]
    if not members:
        raise APIError('LITERATURE_GRID_UNKNOWN', '论文测量网格不存在', 404)
    members.sort(key=lambda entry:entry[1]['grid_coordinate'])
    source, first = members[0]
    axes = ('experiment','x','x_unit','x_label','y_unit','y_label','grid_axis_label','grid_axis_unit')
    rows = []
    for paper, curve in members:
        coord = curve['grid_coordinate']
        if (source['id']!=paper['id'] or any(first[k] != curve[k] for k in axes) or
                not isfinite(coord) or rows and coord<=rows[-1]['coordinate'] or
                len(curve['y'])!=len(first['x']) or not all(map(isfinite,curve['y']))):
            raise ValueError(f'Incompatible grid slices: {grid_id}')
        rows.append({'id':curve['id'], 'coordinate':coord, 'y':curve['y']})
    return {'id':grid_id, 'x':first['x'], 'x_label':first['x_label'], 'x_unit':first['x_unit'],
            'axis_label':first['grid_axis_label'], 'axis_unit':first['grid_axis_unit'],
            'y_label':first['y_label'],'y_unit':first['y_unit'], 'rows':rows}


def _unavailable(reason):
    return {'available': False, 'simulation': [], 'residual': [], 'role': [],
            'model': '', 'method': '', 'metrics': {}, 'reason': reason, 'engine':None}


@lru_cache(maxsize=8)
def _native_plans(root, minute):
    # Read checksummed control metadata only. Many curves share the same two
    # Q11 sources; recheck registrations at most once per minute per root.
    from .qutip_archive_overlays import catalog as archive_catalog
    return [{k:row[k] for k in ('id','label','stage','procedureId')} for row in archive_catalog(root)['items']
            if row['orderedQubits'] == ['Q11']]


def _device_method(root, source, curve):
    from .qutip_archive_overlays import EXPERIMENTS
    experiment = curve['experiment']
    if source['id'] == 'sett-cavity-transmission' or (source['id'] == 'gunyho-thermal-readout'
            and experiment == 'spectroscopy' and '读出' in curve['label']):
        experiment = 'resonator_spectroscopy'
    method = next((key for key, category in EXPERIMENTS.items() if experiment==category), None)
    labels = {'t1':'T₁', 'ramsey':'Ramsey', 'echo':'Echo', 'rabi_amplitude':'幅度 Rabi',
              'rabi_time':'时间 Rabi', 'spectroscopy':'比特谱', 'resonator_spectroscopy':'腔谱'}
    label = labels.get(experiment, curve['label'])
    try:
        sources = [s for s in _native_plans(root,int(monotonic()//60)) if method and s['procedureId']==method]
    except (APIError, OSError, ValueError):
        sources = []
    device = {'procedureId':method, 'label':label, 'sources':sources}
    if source['id'] == 'singh-fluxonium-coupler' and 'TMON6' in curve['label']:
        reason = ('该扫描驱动论文的 TMON6 耦合器。八号机 Q11 的同类归档来自比特驱动，'
                  '现有接线和控制计划未核实该耦合器的寻址与读出。')
    elif source['id']=='xiong-nonlocal-coupler' and experiment=='spectroscopy':
        reason = '这是论文总线的双音谱，八号机 Q11 比特谱归档未覆盖该总线的制备与读出。'
    elif not method:
        reason = '此实验未对应八号机 Q11 已核验的七种采集方法。'
    else:
        reason = ''
    if reason:
        return {**device, 'scope':'reference_only', 'note':reason}
    if {s['stage'] for s in sources} != {'measure','verify'}:
        return {**device, 'scope':'archive_missing', 'note':f'本机尚未核验 Q11 {label} 的首测及复测归档。'}
    observable = curve.get('y_label') or '实测信号'
    return {**device, 'scope':'same_method',
            'note':f'八号机 Q11 有{label}首测及独立复测。此曲线按论文条件校准{observable}'
                   f'（{curve["y_unit"]}），本机归档记录 ADC I/Q（a.u.）。'}


def publication_calculation_options(root, curve_id):
    """Check applicability from source metadata; never open a solver here."""
    curves = _load(root)[1]
    if curve_id not in curves:
        raise APIError('LITERATURE_CURVE_UNKNOWN', '论文曲线不存在', 404)
    source, curve = curves[curve_id]
    kind = _model_kind(source, curve)
    device = _device_method(root, source, curve)
    if device['scope'] != 'same_method':
        reason = device['note']
    elif kind in ('decay', 'damped_cosine'):
        return {'available': True, 'device':device}
    elif kind == 'rb_decay':
        reason = '这组随机基准测试用门序列长度拟合存活率指数；逐门动力学求解还需门序列、控制脉冲和噪声参数。'
    elif curve.get('author_simulation'):
        reason = '当前模型线来自作者发布的数值。现有数据未登记可在本机重建该观测量的动力学模型。'
    else:
        reason = curve.get('comparison_reason') or '当前曲线有实测样点，尚缺对应的动力学模型与观测量映射。'
    example = ('gunyho-bolometer-characterization-timetrace-74-0' if source['id']=='gunyho-thermal-readout'
               else 'arnold-converted-ramsey-mean')
    return {'available': False, 'reason': reason, 'device':device,
            **({'exampleId': example} if example in curves and example!=curve_id else {})}


def measured_detail(root, curve_id):
    """Read coordinates and observations without executing or interpolating any model."""
    options = publication_calculation_options(root, curve_id)
    source, curve = _load(root)[1][curve_id]
    return {**{k:v for k,v in curve.items() if k not in ('author_simulation','model_kind')},
            'source':source, 'phase':'measured', 'observableKey':_observable_key(curve),
            'calculation':options, 'comparison':_unavailable('')}


def _evolve(kind, x, u, rate, cycles, coefficients, axis_label, axis_unit, emit):
    """Solve on u=(x−x₀)/span and map expectations to the calibrated readout."""
    import numpy as np
    import qutip as qt

    decay = kind == 'decay'
    span = x[-1]-x[0]
    if emit:
        model = {
            '模型': '有效二能级指数衰减' if decay else '有效二能级阻尼振荡',
            '演化坐标': 'u = (x − x₀) / (x末 − x₀)，从 0 到 1',
            '哈密顿量（ℏ = 1）': 'H = 0' if decay else 'H = π N σz',
            '初态': 'ρ(0) = |1⟩⟨1|' if decay else 'ρ(0) = |+⟩⟨+|',
            '耗散算符': 'L = √κ |0⟩⟨1|' if decay else ('L = √(κ/2) σz' if rate else '无'),
            'κ（按 u 计）': float(rate),
            '观测量映射': 'y = b₀ + b₁ P₁' if decay else 'y = b₀ + b₁ ⟨σx⟩ + b₂ ⟨σy⟩',
            '读出系数': '，'.join(f'b{i} = {a:.7g}' for i,a in enumerate(coefficients)),
        }
        if rate > 0:
            model['包络衰减尺度'] = f'{span/rate:.7g} {axis_unit}'
        if not decay:
            model.update({'N（整窗振荡周期数）': float(cycles), '振荡周期': f'{span/cycles:.7g} {axis_unit}'})
        emit('model', '构建主方程和读出映射', model)
    if decay:
        hamiltonian = 0 * qt.sigmaz()
        initial = qt.fock_dm(2, 1)
        collapse = [np.sqrt(rate)*qt.destroy(2)]
        operators = [initial]
    else:
        hamiltonian = np.pi*cycles*qt.sigmaz()
        initial = ((qt.basis(2,0)+qt.basis(2,1)).unit()).proj()
        collapse = [np.sqrt(rate/2)*qt.sigmaz()] if rate else []
        operators = [qt.sigmax(), qt.sigmay()]
    options = {'atol':1e-10, 'rtol':1e-8}
    if emit:
        emit('solve', '积分 Lindblad 主方程', {
            '函数': 'qutip.mesolve', 'QuTiP 版本': qt.__version__, '输出坐标数': len(u),
            '绝对容差': options['atol'], '相对容差': options['rtol'],
        })
    started = perf_counter()
    result = qt.mesolve(hamiltonian, initial, u, collapse, e_ops=operators, options=options)
    elapsed = (perf_counter()-started)*1000
    summary = {'solver':'qutip.mesolve', 'version':qt.__version__, 'elapsedMs':elapsed,
               'points':len(result.times), 'modelKind':kind}
    if emit:
        operators_by_name = ['P₁'] if decay else ['⟨σx⟩', '⟨σy⟩']
        emit('solve', '积分 Lindblad 主方程', {
            '积分器': result.stats.get('method', result.solver), '返回坐标数': len(result.times),
            '期望值序列数': len(result.expect), '求解耗时': f'{elapsed:.3f} ms',
            '期望值（首点 → 末点）': '，'.join(
                f'{name}: {values[0]:.6g} → {values[-1]:.6g}'
                for name,values in zip(operators_by_name, result.expect)),
        })
        indices = np.linspace(0,len(x)-1,min(200,len(x)),dtype=int)
        summary['evolution'] = {'x':x[indices].tolist(), 'xLabel':axis_label, 'xUnit':axis_unit,
                'fullPointCount':len(x), 'sampled':len(indices)<len(x),
                'series':[{'label':name,'y':values[indices].tolist()} for name,values in zip(operators_by_name,result.expect)]}
    prediction = coefficients[0] + coefficients[1]*result.expect[0]
    if not decay:
        prediction += coefficients[2]*result.expect[1]
    return prediction, summary


def _within_trace(x, measured, kind, calibration=None, *, emit=None, axis_label='', axis_unit='', readout_unit=''):
    """Fit calibration points only. Evaluate a frozen response at all sampled x."""
    import numpy as np
    from scipy.optimize import minimize_scalar

    if len(x) < 12 or np.any(np.diff(x) <= 0):
        return _unavailable('需要至少 12 个严格递增的扫描坐标以分开校准和留出点。')
    # Interleave throughout the scan while keeping both endpoints for calibration.
    u = (x-x[0]) / (x[-1]-x[0])
    if calibration is None:
        test = (np.arange(len(x)) % 4 == 2) & (np.arange(len(x)) < len(x)-1)
        t, y = u[~test], measured[~test]
    else:
        test = np.ones(len(x), dtype=bool)
        t, y = u, calibration
    if emit:
        emit('calibration', '校准模型参数', {
            '校准数据': '同一曲线每四点留一，端点参与校准' if calibration is None else '同工况的独立首测曲线',
            '校准点数': len(y), '验证点数': int(test.sum()),
            '拟合方法': '指数尺度搜索和线性最小二乘' if kind=='decay' else '频率网格搜索、多起点优化及正交分量最小二乘',
        })
    variation = np.sum((y-y.mean())**2)
    if not variation > 0:
        return _unavailable('校准点未分辨出信号变化。')

    def linear_fit(design):
        coef = np.linalg.lstsq(design, y, rcond=None)[0]
        return float(np.sum((design @ coef - y)**2)), coef

    ones = np.ones_like(t)
    cycles = None
    if kind in ('decay', 'rb_decay'):
        def solve(rate):
            return linear_fit(np.column_stack((ones, np.exp(-rate*t))))

        fit = minimize_scalar(lambda r: solve(r)[0], bounds=(.02, 80.), method='bounded')
        rate = fit.x
        err, coef = solve(rate)
        if not fit.success or rate <= .021 or rate >= 79.99:
            return _unavailable('校准数据未能约束衰减尺度。')
        model = 'RB 平均存活率 · 单指数退极化模型' if kind=='rb_decay' else 'QuTiP · 有效二能级指数衰减包络'
    elif kind == 'damped_cosine':
        # For fixed damping and frequency the offset and quadratures are linear.
        # Profile several frequency minima before local refinement to avoid aliases.
        from scipy.optimize import minimize
        upper = min(32., .45/np.median(np.diff(t)))
        if upper <= .6:
            return _unavailable('振荡采样不足。')

        def solve(rate, cycles):
            angle = 2*np.pi*cycles*t
            env = np.exp(-rate*t)
            return linear_fit(np.column_stack((ones, env*np.cos(angle), env*np.sin(angle))))

        grid = np.linspace(.5, upper, max(32, int(upper*8)))
        costs = [solve(1., cycles)[0] for cycles in grid]
        seeds = [i for i in range(len(grid)) if costs[i] <= min(costs[max(0,i-1):i+2])]
        results = [minimize(lambda p: solve(*p)[0]/variation, [1.,grid[i]],
                            method='L-BFGS-B', bounds=[(0.,40.),(.5,upper)])
                   for i in sorted(seeds, key=costs.__getitem__)[:3]]
        best = min(results, key=lambda r:r.fun)
        rate, cycles = best.x
        err, coef = solve(rate, cycles)
        if not best.success or cycles <= .501 or cycles >= upper-.001 or rate >= 39.99:
            return _unavailable('现有采样未能约束振荡周期或包络。')
        model = 'QuTiP · 有效二能级阻尼振荡'
    else:
        return _unavailable('尚无适配该观测量的模型。')

    if 1-err/variation < .2:
        return _unavailable('校准点上的模型解释方差不足 20%，仅展示实测。')
    if emit:
        emit('calibration', '校准模型参数', {'校准解释方差 R²': float(1-err/variation)})
    if kind == 'rb_decay':
        prediction = coef[0] + coef[1]*np.exp(-rate*u)
    else:
        prediction, solver_run = _evolve(kind, x, u, rate, cycles, coef, axis_label, axis_unit, emit)
    if emit:
        emit('score', '对照实测并计算残差', {
            '验证数据': '同一扫描留出点' if calibration is None else '独立复测的全部样点',
            '评分坐标数': int(test.sum()), '残差': '实测 − 预测', '单位': readout_unit,
        })
    if calibration is not None:
        scored = _score(measured, prediction, ['repeat']*len(x), test, model,
                      '只用同一读出条件下首次采集的整条曲线校准。模型含读出偏置及对比度，全部参数冻结；误差统计使用另一采集时窗的所有实测点。')
    else:
        role = np.where(test,'holdout','calibration').tolist()
        scored = _score(measured, prediction, role, test, model,
                        '每四点留出一点，端点保留作校准。只用校准点拟合含读出偏置和对比度的有效模型。误差统计只用同一条扫描内的留出点。')
    if emit and scored['available']:
        metrics = scored['metrics']
        emit('score', '对照实测并计算残差', {'RMSE': f"{metrics['rmse']:.7g} {readout_unit}",
             '平均绝对误差': f"{metrics['mae']:.7g} {readout_unit}", '平均偏差': f"{metrics['meanBias']:.7g} {readout_unit}"})
        scored['solverRun'] = {**solver_run, 'calibrationCount':len(y), 'validationCount':metrics['count']}
    return scored


def _score(measured, prediction, role, score_mask, model, method):
    import numpy as np
    valid = np.isfinite(prediction)
    residual = measured-prediction
    errors = residual[valid & score_mask]
    if not len(errors):
        return _unavailable('实测和模型没有可比较的坐标。')
    return {'available': True, 'model':model, 'method':method, 'reason':'', 'role':role,
            'simulation':[float(v) if ok else None for v, ok in zip(prediction,valid)],
            'residual':[float(v) if ok else None for v, ok in zip(residual,valid)],
            'metrics':{'rmse':float(np.sqrt(np.mean(errors**2))), 'mae':float(np.mean(abs(errors))),
                       'meanBias':float(np.mean(errors)), 'count':len(errors)}}


@lru_cache(maxsize=96)
def detail(root, curve_id):
    return _detail(root, curve_id)


def run_calculation(root, curve_id, emit):
    options = publication_calculation_options(root, curve_id)
    if not options['available']:
        raise APIError('QUTIP_MODEL_UNAVAILABLE', options['reason'], 422)
    return _detail(root, curve_id, emit)


def _detail(root, curve_id, emit=None):
    import numpy as np
    entry = _load(root)[1].get(curve_id)
    if entry is None:
        raise APIError('LITERATURE_CURVE_UNKNOWN', '论文曲线不存在', 404)
    source, curve = entry
    if emit:
        emit('input', '读取实测曲线', {'数据集':source['title'], '曲线':curve['label'],
             '横轴': f"{curve.get('x_label','扫描坐标')} / {curve['x_unit']}",
             '纵轴': f"{curve.get('y_label','实测读数')} / {curve['y_unit']}",
             '样点数':len(curve['x']), '校准来源': curve.get('calibration_curve_id') or curve_id})
    x, measured = (np.asarray(curve[key], dtype=float) for key in ('x','y'))
    if x.ndim != 1 or x.shape != measured.shape or not len(x) or not (
            np.isfinite(x).all() and np.isfinite(measured).all()):
        raise ValueError(f'Invalid literature measurements: {curve_id}')
    if emit:
        emit('input', '读取实测曲线', {
             '扫描范围':f"{x[0]:.7g}–{x[-1]:.7g} {curve['x_unit']}",
             '首点实测读数':f"{measured[0]:.7g} {curve['y_unit']}",
             **({'原始文件 SHA-256':curve['raw_sha256']} if curve.get('raw_sha256') else {}),
        })
    author = curve.get('author_simulation')
    author_result = None
    if author:
        t, y = (np.asarray(author[key], dtype=float) for key in ('x','y'))
        if t.ndim != 1 or len(t)<2 or y.shape!=t.shape or not np.isfinite(y).all() or not (
                np.isfinite(t).all() and np.all(np.diff(t)>0)):
            raise ValueError(f'Invalid published simulation: {curve_id}')
        prediction = np.interp(x,t,y,left=np.nan,right=np.nan)
        author_result = _score(measured, prediction, ['published']*len(x), np.ones(len(x),dtype=bool),
                               author['model'], '使用作者随数据发布的模型曲线，在实测坐标上线性插值。模型覆盖范围以外只显示实测值。')
        author_result.update(engine='author', simulation_x=t.tolist(), simulation_y=y.tolist())
    kind = _model_kind(source, curve)
    local_issue = None
    if kind:
        calibration = None
        reference = curve.get('calibration_curve_id')
        if reference:
            other_source, ref = _load(root)[1][reference]
            keys = ('experiment', 'model_kind', 'x_unit', 'y_unit', 'condition_id')
            if (source['id'] != other_source['id'] or ref['id'] == curve_id or
                    not curve.get('condition_id') or any(curve[k]!=ref[k] for k in keys)
                    or ref['provenance']==curve['provenance'] or not np.array_equal(ref['x'],x)):
                raise ValueError(f'Incompatible literature calibration: {reference}')
            calibration = np.asarray(ref['y'],dtype=float)
            if calibration.shape != measured.shape or not np.isfinite(calibration).all():
                raise ValueError(f'Invalid literature calibration: {reference}')
        try:
            result = _within_trace(x,measured,kind,calibration, emit=emit, axis_unit=curve['x_unit'],
                                   axis_label=curve.get('x_label','扫描坐标'), readout_unit=curve['y_unit'])
            if reference:
                result['calibration_curve_id'] = reference
            if result['available']:
                result['engine'] = 'RB model' if kind=='rb_decay' else 'QuTiP'
        except ModuleNotFoundError:
            result = _unavailable('本机缺少对照求解器依赖，仍可查看论文实测。')
        if emit and not result['available']:
            raise APIError('QUTIP_CALCULATION_UNAVAILABLE', result['reason'], 422)
        if not result['available'] and author_result:
            local_issue = result['reason']
            result = author_result
    elif author_result:
        result = author_result
    else:
        result = _unavailable(curve.get('comparison_reason') or '缺少与此观测量匹配的模拟、控制条件或已验证的模型。')
    extra = {}
    if emit:
        extra['calculationSummary'] = {**result.pop('solverRun'), 'calibrationCurveId':reference or curve_id,
                                       'metrics':result['metrics']}
    if author_result and author_result is not result:
        extra['authorComparison'] = author_result
    if local_issue:
        extra['localModelIssue'] = local_issue
    return {**{k:v for k,v in curve.items() if k!='author_simulation'}, 'source':source,
            'observableKey':_observable_key(curve), 'phase':'compared',
            'calculation':publication_calculation_options(root,curve_id),
            'comparison':result, **extra}
