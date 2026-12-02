"""Offline literature observations, with explicit provenance and comparison roles."""

from functools import lru_cache
import json
from pathlib import Path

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


def _within_trace(x, measured, kind, calibration=None):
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
    variation = np.sum((y-y.mean())**2)
    if not variation > 0:
        return _unavailable('校准点未分辨出信号变化。')

    def linear_fit(design):
        coef = np.linalg.lstsq(design, y, rcond=None)[0]
        return float(np.sum((design @ coef - y)**2)), coef

    ones = np.ones_like(t)
    if kind in ('decay', 'rb_decay'):
        def solve(rate):
            return linear_fit(np.column_stack((ones, np.exp(-rate*t))))

        fit = minimize_scalar(lambda r: solve(r)[0], bounds=(.02, 80.), method='bounded')
        rate = fit.x
        err, coef = solve(rate)
        if not fit.success or rate <= .021 or rate >= 79.99:
            return _unavailable('校准数据未能约束衰减尺度。')
        if kind == 'rb_decay':
            dimensionless = np.exp(-rate*u)
            model = 'RB 平均存活率 · 单指数退极化模型'
        else:
            import qutip as qt
            result = qt.mesolve(0*qt.sigmaz(), qt.fock_dm(2, 1), u,
                                [np.sqrt(rate)*qt.destroy(2)], e_ops=[qt.fock_dm(2, 1)],
                                options={'atol': 1e-10, 'rtol': 1e-8})
            dimensionless = np.asarray(result.expect[0])
            model = 'QuTiP · 有效二能级指数衰减包络'
        prediction = coef[0] + coef[1]*dimensionless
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
        import qutip as qt
        plus = (qt.basis(2,0)+qt.basis(2,1)).unit()
        result = qt.mesolve(np.pi*cycles*qt.sigmaz(), plus.proj(), u,
                            [np.sqrt(rate/2)*qt.sigmaz()] if rate else [],
                            e_ops=[qt.sigmax(), qt.sigmay()], options={'rtol':1e-8,'atol':1e-10})
        prediction = coef[0] + coef[1]*result.expect[0] + coef[2]*result.expect[1]
        model = 'QuTiP · 有效二能级阻尼振荡'
    else:
        return _unavailable('尚无适配该观测量的模型。')

    if 1-err/variation < .2:
        return _unavailable('校准点上的模型解释方差不足 20%，仅展示实测。')
    if calibration is not None:
        return _score(measured, prediction, ['repeat']*len(x), test, model,
                      '只用同一读出条件下首次采集的整条曲线校准。模型含读出偏置及对比度，全部参数冻结；误差统计使用另一采集时窗的所有实测点。')
    role = np.where(test,'holdout','calibration').tolist()
    return _score(measured, prediction, role, test, model,
                  '每四点留出一点，端点保留作校准。只用校准点拟合含读出偏置和对比度的有效模型。误差统计只用同一条扫描内的留出点。')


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
    import numpy as np
    entry = _load(root)[1].get(curve_id)
    if entry is None:
        raise APIError('LITERATURE_CURVE_UNKNOWN', '论文曲线不存在', 404)
    source, curve = entry
    x, measured = (np.asarray(curve[key], dtype=float) for key in ('x','y'))
    if x.ndim != 1 or x.shape != measured.shape or not len(x) or not (
            np.isfinite(x).all() and np.isfinite(measured).all()):
        raise ValueError(f'Invalid literature measurements: {curve_id}')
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
            result = _within_trace(x,measured,kind,calibration)
            if reference:
                result['calibration_curve_id'] = reference
            if result['available']:
                result['engine'] = 'RB model' if kind=='rb_decay' else 'QuTiP'
        except ModuleNotFoundError:
            result = _unavailable('本机缺少对照求解器依赖，仍可查看论文实测。')
        if not result['available'] and author_result:
            local_issue = result['reason']
            result = author_result
    elif author_result:
        result = author_result
    else:
        result = _unavailable(curve.get('comparison_reason') or '缺少与此观测量匹配的模拟、控制条件或已验证的模型。')
    extra = {}
    if author_result and author_result is not result:
        extra['authorComparison'] = author_result
    if local_issue:
        extra['localModelIssue'] = local_issue
    return {**{k:v for k,v in curve.items() if k!='author_simulation'}, 'source':source,
            'observableKey':_observable_key(curve), 'comparison':result, **extra}
