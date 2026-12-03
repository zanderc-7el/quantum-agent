"""Rabi inference and open-system replay using QuTiP.

The solver takes only the frozen controls and model. Raw observations are used
at the two explicit boundaries: calibration and post-prediction comparison.
"""

from importlib import import_module
import math

from .common import APIError, number
from .science_comparison import forward_observation, import_calibration


LIMITS = {
    'detuningHz': (-1e7, 1e7, 0.0),
    't1S': (1e-7, 10.0, None),
    'tphiS': (1e-7, 10.0, None),
    'anharmonicityHz': (-5e8, -1e8, None),
    'rtol': (1e-10, 1e-4, 1e-7),
    'atol': (1e-12, 1e-5, 1e-9),
}
FIT_RESOLUTION = 384
MICROSECOND = 1e-6


def model_options(options):
    if set(options) - (set(LIMITS) | {'levels'}):
        raise APIError('QUTIP_MODEL_INVALID', '模型包含未知参数')
    levels = options.get('levels', 2)
    if type(levels) is not int or levels not in (2, 3):
        raise APIError('QUTIP_MODEL_INVALID', '能级数须为 2 或 3')
    result = {'levels': levels}
    for key, (lo, hi, default) in LIMITS.items():
        value = options.get(key, default)
        if value is not None and not (number(value) and lo <= value <= hi):
            raise APIError('QUTIP_MODEL_INVALID', f'{key} 须位于 [{lo}, {hi}]')
        if value is None and default is not None:
            raise APIError('QUTIP_MODEL_INVALID', f'{key} 须提供数值')
        result[key] = value
    if levels == 3 and result['anharmonicityHz'] is None:
        raise APIError('QUTIP_MODEL_INVALID', '三能级模型需要非谐性（Hz）')
    return result


def fit_period(traces):
    """Fit a shared period with independent complex baseline and phase."""
    import numpy as np
    from scipy.optimize import minimize_scalar

    cleaned = []
    for coords, values in traces:
        x, y = np.asarray(coords, dtype=float), np.asarray(values, dtype=complex)
        valid = np.isfinite(x) & np.isfinite(y)
        x, y = x[valid], y[valid]
        order = np.argsort(x)
        x, y = x[order], y[order]
        if len(x) >= 9 and np.all(np.diff(x) > 0):
            cleaned.append((x, y))
    if not cleaned:
        return None
    widest = max(float(np.ptp(x)) for x, _ in cleaned)
    if widest <= 0:
        return None
    center = min(float(x[0]) for x, _ in cleaned)
    cleaned = [((x-center)/widest, y) for x, y in cleaned]
    increment = min(float(np.median(np.diff(x))) for x, _ in cleaned)
    # Require one full cycle and at least three coordinates per cycle.
    upper = min(30., 1/(3*increment))
    if upper <= 1:
        return None

    def objective(cycles, sinusoid=True):
        error, contrast = 0.0, []
        for x, y in cleaned:
            columns = (np.ones_like(x), x)
            if sinusoid:
                angle = 2*np.pi*cycles*x
                columns += (np.cos(angle), np.sin(angle))
            design = np.column_stack(columns)
            coef, *_ = np.linalg.lstsq(design, y, rcond=None)
            error += float(np.sum(np.abs(y-design@coef)**2))
            if sinusoid:
                contrast.append(float(np.linalg.svd(np.array([coef[2:].real, coef[2:].imag]),compute_uv=False)[0]*2))
        return error, contrast

    baseline, _ = objective(0, False)
    if baseline <= np.finfo(float).eps * max(float(np.sum(np.abs(y)**2)) for _, y in cleaned):
        return None
    grid = np.linspace(1., upper, FIT_RESOLUTION)
    best = int(np.argmin([objective(v)[0] for v in grid]))
    if best in (0, len(grid)-1):
        return None
    optimum = minimize_scalar(lambda v: objective(v)[0],
                              bounds=(grid[best-1],grid[best+1]),method='bounded',
                              options={'xatol':1e-8})
    error, contrasts = objective(optimum.x)
    fraction = 1-error/baseline
    if not optimum.success or fraction < .2:
        return None
    return {'period': float(widest/optimum.x), 'detrendedExplainedFraction': fraction,
            'contrast': sum(contrasts)/len(contrasts), 'fitPoints': sum(len(x) for x,_ in cleaned)}


def _observed_traces(points):
    captures = {}
    for point in points:
        for capture in point.get('captures', []):
            blocks = []
            for block in capture.get('blocks', []):
                i, q = block.get('i'), block.get('q')
                if number(i) and number(q):
                    blocks.append(complex(i,q))
            if blocks:
                x, values = captures.setdefault(capture['capture'], ([], []))
                x.append(point['x'])
                values.append(sum(blocks)/len(blocks))
    return {key: captures[key] for key in sorted(captures)}


def _pulse_area(controls):
    width = controls['durationS']
    weight = {'DC':1., 'square':1., 'cosine':.5}.get(controls['shape'])
    if not number(width) or width <= 0 or weight is None:
        raise APIError('QUTIP_CONTROL_UNSUPPORTED', '脉冲有效宽度或包络缺少可重放定义')
    return width*weight


def calibrate(plan, observation, options):
    if observation.get('id') != plan['id'] or (
        observation.get('operationId') and observation['operationId'] != plan.get('operationId')
    ):
        raise APIError('QUTIP_OBSERVATION_MISMATCH', '首测 I/Q 与校准的执行计划不一致')
    model = model_options(options)
    controls = plan['controls']
    fitted = fit_period(_observed_traces(observation['points']).values())
    if fitted is None:
        raise APIError('QUTIP_CALIBRATION_UNIDENTIFIABLE', '首测的原始 I/Q 中无法辨识幅度振荡周期')
    area = _pulse_area(controls)*controls['repeats']
    model.update(
        calibrationPlanHash=plan['planHash'], calibrationId=plan['id'],
        calibrationOperationId=plan.get('operationId'),
        calibrationRawSha256=observation['rawSha256'], calibrationFit=fitted,
        driveGainHzPerAU=1/(fitted['period']*area),
        qubitFrequencyHz=controls['driveHz']+model['detuningHz'],
        calibrationMethod='首测逐 capture 的复数 I/Q 共享频率拟合，结合标称共振脉冲面积换算有效驱动增益',
        assumptions=['旋转波近似', '单幅度增益、相位按编译设置、制备为基态',
                     '驱动尺度由共振脉冲面积估计，失谐和退相干由冻结的模型选项指定',
                     '读出激励起始布居不作未经标定的 I/Q 换算',
                     '使用期望值，未采样有限 shots 或添加随机噪声'],
        parameterSources={'driveGainHzPerAU':'首测 I/Q 与执行计划', 'qubitFrequencyHz':'首测驱动频率加模型失谐',
                          **{key: '用户指定' if key in options else '默认模型设置' for key in (*LIMITS,'levels')}},
    )
    return model


def _qutip():
    try:
        return import_module('qutip')
    except ModuleNotFoundError as error:
        raise APIError('QUTIP_UNAVAILABLE', '此 Python 环境无法导入 QuTiP 或其依赖',503) from error


def _evolve(qt, state, hamiltonian, collapses, duration_s, model, waveform=None):
    if duration_s <= 0:
        return state
    options = {'atol':model['atol'], 'rtol':model['rtol'], 'store_final_state':True,
               'store_states':False,'nsteps':10000}
    duration = duration_s/MICROSECOND
    if waveform:
        options['max_step'] = duration/16
    result = qt.mesolve(hamiltonian,state,[0.,duration],collapses,options=options)
    return result.final_state


def predict_point(plan, model, coordinate):
    """Evolve through native drive envelopes and intervening idle intervals."""
    qt = _qutip()
    controls = plan['controls']
    _pulse_area(controls)
    n = model['levels']
    a = qt.destroy(n)
    count = a.dag()*a
    detuning = 2*math.pi*(model['qubitFrequencyHz']-controls['driveHz'])*MICROSECOND
    free = detuning*count
    if n == 3:
        free += math.pi*model['anharmonicityHz']*MICROSECOND*a.dag()*a.dag()*a*a
    collapses = []
    if model['t1S'] is not None:
        collapses.append(math.sqrt(MICROSECOND/model['t1S'])*a)
    if model['tphiS'] is not None:
        collapses.append(math.sqrt(2*MICROSECOND/model['tphiS'])*count)
    width, buffer = controls['durationS'], controls['bufferS']
    weight = math.pi*model['driveGainHzPerAU']*coordinate*MICROSECOND
    state = qt.fock_dm(n,0)
    starts = controls['pulseStartsS']
    phases = controls.get('phasesRad',[controls.get('phaseRad',0.)]*len(starts))
    previous = starts[0]+buffer/2
    for pulse_start, phase in zip(starts,phases,strict=True):
        rotation = complex(math.cos(phase),math.sin(phase))
        drive = weight*(rotation*a.dag()+rotation.conjugate()*a)
        onset = pulse_start+buffer/2
        state = _evolve(qt,state,free,collapses,onset-previous,model)
        if controls['shape']=='cosine':
            envelope = lambda t: math.sin(math.pi*t*MICROSECOND/width)**2
            state = _evolve(qt,state,[free,[drive,envelope]],collapses,width,model,waveform=True)
        else:
            state = _evolve(qt,state,free+drive,collapses,width,model)
        previous = onset+width
    state = _evolve(qt,state,free,collapses,buffer/2+controls['controlReadoutGapS'],model)
    population = float(qt.expect(qt.fock_dm(n,1),state))
    if not math.isfinite(population) or not -1e-6 <= population <= 1+1e-6:
        raise APIError('QUTIP_SOLVER_FAILURE', '求解器返回越界布居')
    return min(1.,max(0.,population))


def residual_statistics(residuals):
    count = len(residuals)
    return (sum(residuals)/count, math.sqrt(sum(r*r for r in residuals)/count)) if count else (None,None)


def _mean_stdev(values):
    count = len(values)
    if count < 2:
        return None
    mean = sum(values)/count
    return math.sqrt(sum((value-mean)**2 for value in values)/(count-1))


def _capture_summary(captures):
    summaries = []
    for capture in captures:
        blocks = capture.get('blocks',[])
        complete = [b for b in blocks if number(b.get('i')) and number(b.get('q'))]
        summaries.append({**capture, 'meanI':sum(b['i'] for b in complete)/len(complete) if complete else None,
                          'meanQ':sum(b['q'] for b in complete)/len(complete) if complete else None,
                          'stdI':_mean_stdev([b['i'] for b in complete]),'stdQ':_mean_stdev([b['q'] for b in complete])})
    return summaries


def result_metrics(plan, model, predictions, verification_observations, *, readout=None, mask=None):
    axis = plan['axes'][0]['values']
    if len(axis) != len(predictions) or verification_observations.get('id') != plan['id']:
        raise APIError('QUTIP_OBSERVATION_MISMATCH','预测或实测坐标未绑定当前计划')
    mask = mask or {}
    measured = {p['x']:p for p in verification_observations['points']}
    retained = [p for p in verification_observations['points'] if p['x'] in axis and p['x'] not in mask]
    observed_traces = _observed_traces(retained)
    estimated = fit_period(observed_traces.values())
    simulated = fit_period([(axis,predictions)])
    reason = '缺少与复测读出设置、生效时间及固定 I/Q 投影匹配的独立两态标定。显示原始 I/Q 和模拟布居，周期可按幅度轴对照。'
    comparable = None
    direction, origin = None, None
    if readout is not None:
        context = plan.get('readoutCalibrationContext')
        if context is None or not plan.get('acquiredAt'):
            reason = '复测没有冻结两态读出标定所需的路由、时效及投影上下文。'
        else:
            try:
                comparable = forward_observation(predictions,readout,context,plan['acquiredAt'])
                verified = import_calibration(readout['input'],context,plan['acquiredAt'])
                projection = verified['document']['appliesTo']['projection']
                direction,origin = projection['direction'],projection['origin']
            except APIError as error:
                comparable = None
                reason = str(error)
            else:
                reason = None
    projected_fit = None
    if direction is not None:
        projected_fit = fit_period([
            (coords, [(z.real-origin[0])*direction[0]+(z.imag-origin[1])*direction[1] for z in iq])
            for coords,iq in observed_traces.values()
        ])

    rows, residuals = [], []
    for index, coordinate in enumerate(axis):
        point = measured.get(coordinate,{})
        i, q = point.get('i'), point.get('q')
        raw_available = number(i) and number(q)
        expected = comparable[index] if comparable is not None else None
        projection = ((i-origin[0])*direction[0]+(q-origin[1])*direction[1]
                      if raw_available and direction is not None else None)
        exclusion = mask.get(coordinate)
        residual = projection-expected if projection is not None and expected is not None and not exclusion else None
        if residual is not None:
            residuals.append(residual)
        captures = _capture_summary(point.get('captures', []))
        rows.append({'coordinate':coordinate,'measured':projection if comparable is not None else i,
                     'predicted':expected, 'residual':residual, 'population':predictions[index], 'i':i, 'q':q,
                     'excluded':bool(exclusion),'exclusionReason':exclusion,'missing':not raw_available,
                     'captures':captures,'captureStdI':_mean_stdev([c['meanI'] for c in captures if c['meanI'] is not None]),
                     'captureStdQ':_mean_stdev([c['meanQ'] for c in captures if c['meanQ'] is not None])})

    predicted_period = simulated['period'] if simulated else None
    measured_period = estimated['period'] if estimated else None
    bias = measured_period-predicted_period if measured_period is not None and predicted_period is not None else None
    scale = plan['controls']['repeats']/2
    average, rmse = residual_statistics(residuals)
    diagnostics = [{
        'title':'幅度轴振荡周期', 'observation':f'复测周期 − 预测周期 = {bias:.6g} a.u.' if bias is not None else '当前周期未能辨识',
        'sources':[model['calibrationOperationId'],plan.get('operationId')],
        'evidence':{'calibrationFit':model['calibrationFit'],'independentFit':estimated,'predictedFit':simulated,
                    'repeatStatistics':[{'capture':capture,'fit':fit_period([trace])}
                                        for capture,trace in observed_traces.items()],
                    'repeatIntervalStatus':'未估计置信区间；每个有效 capture 单列周期拟合'},
        'nextStep':'核对原生包络面积、幅度换算与脉冲次数。固定读出后更换脉宽，独立区分驱动增益与失谐。',
        'status':'候选原因待复测' if bias is not None else '周期证据不足',
    },{
        'title':'I/Q 观测与读出', 'observation':reason or '已按冻结投影映射到同单位读数。',
        'sources':[plan.get('operationId')],
        'evidence':{'targetRawSha256':verification_observations['rawSha256'],
                    'repeatCaptureCount':plan['controls'].get('captures'),
                    'comparableCount':len(residuals)},
        'nextStep':'检查各块复平面中心。使用相同读出设置采集经独立验证的参考态，检查接收增益、解调相位与漂移。',
        'status':'需独立读出标定' if reason else '已按独立读出标定比较',
    }]
    return {
        'metrics':{'predictedPeriod':predicted_period,'measuredPeriod':measured_period,'periodBias':bias,
                   'predictedPiAmplitude':predicted_period*scale if predicted_period is not None else None,
                   'measuredPiAmplitude':measured_period*scale if measured_period is not None else None,
                   'projectedContrast':projected_fit['contrast'] if projected_fit else None,
                   'meanBias':average,'rmse':rmse,'plannedCount':len(axis),'comparableCount':len(residuals),
                   'missingCount':sum(row['missing'] for row in rows),'excludedCount':sum(row['excluded'] for row in rows)},
        'rows':rows,'quantity':'iq_projection' if comparable is not None else 'iq_i',
        'unit':'a.u.','periodUnit':'a.u.','periodComparable':bias is not None,'reason':reason,'diagnostics':diagnostics,
        'physicalAcceptance':'未登记独立物理阈值',
    }
