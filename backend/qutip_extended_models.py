"""Offline QuTiP single- and two-transmon experiments."""

import math

from .common import APIError, number
from .qutip_models import MICROSECOND, _evolve, _observed_traces, _qutip, fit_period, model_options


SINGLE = {'sq_rabi_time', 'sq_t1', 'sq_ramsey', 'sq_echo', 'sq_spectroscopy'}
CAVITY = {'ro_resonator_survey', 'ro_s21'}
PAIR = {'pair_conditional_ramsey', 'pair_exchange', 'pair_cz'}
EXTRA = {
    'driveGainHzPerAU': (1e3, 500e6, 1.75e6),
    'qubitFrequencyHz': (0., 1e11, None),
    'resonanceHz': (0., 1e11, None),
    'linewidthHz': (1e3, 1e9, 2e6),
    'couplingHz': (0., 500e6, 0.),
    'zzHz': (-2e8, 2e8, 0.),
    'pairDetuningHz': (-2e9, 2e9, 0.),
    'pairDriveDetuningHz': (-2e9, 2e9, 0.),
    'pairAnharmonicityHz': (-5e8, -1e8, -260e6),
    'pairT1S': (1e-7, 10., None),
    'pairTphiS': (1e-7, 10., None),
    'fluxHzPerAU': (-2e9, 2e9, 200e6),
    'analysisPhaseRad': (-100*math.pi, 100*math.pi, 0.),
}
MODEL_LIMITS = {key: bounds[:2] for key, bounds in EXTRA.items()}


def _is_pair(plan):
    return plan['procedureId'] in PAIR


def validate_model(plan, options):
    pair = _is_pair(plan)
    default_single = {'levels':3, 'anharmonicityHz':-250e6} if pair else {}
    keys = set(default_single) | {'detuningHz','t1S','tphiS','anharmonicityHz','rtol','atol','levels'}
    if set(options) - (keys | set(EXTRA)):
        raise APIError('QUTIP_MODEL_INVALID', '模型包含未知参数')
    model = model_options({**default_single, **{k:v for k,v in options.items() if k in keys}})
    if pair and model['levels'] != 3:
        raise APIError('QUTIP_MODEL_INVALID', '双比特模型使用两个三能级 transmon')
    controls = plan.get('controls',{})
    for key, (lo, hi, default) in EXTRA.items():
        locked = pair and key in controls
        if locked and key in options and options[key] != controls[key]:
            raise APIError('QUTIP_CONTROL_LOCKED', f'已执行计划锁定 {key}，需要另存为探索仿真')
        value = controls[key] if locked else options.get(key,default)
        if (value is not None and not (number(value) and lo<=value<=hi)) or (value is None and default is not None):
            raise APIError('QUTIP_MODEL_INVALID', f'{key} 须位于 [{lo}, {hi}]')
        model[key] = value
    axis = plan['axes'][0]['values']
    model['qubitFrequencyHz'] = model['qubitFrequencyHz'] if model['qubitFrequencyHz'] is not None else controls.get('driveHz',5e9)+model['detuningHz']
    model['resonanceHz'] = model['resonanceHz'] if model['resonanceHz'] is not None else (axis[0]+axis[-1])/2
    model['parameterSources'] = {key:'执行计划锁定' if pair and key in controls else
                                 '用户指定' if key in options else '模型默认值' for key in model}
    model['assumptions'] = (
        ['低功率、单线性端口；响应尚需端口与接收链标定'] if plan['procedureId'] in CAVITY else
        ['两个三能级 transmon 的旋转波近似', '有序比特为控制位/目标位', 'Z 幅度按冻结的线性磁通换算入模',
         '常值脉冲区间由 QuTiP 矩阵指数推进', '布居和相位取模型期望值'] if pair else
        ['旋转波近似', '初态为基态，逐个重放已编译的包络、相位和空隙',
         '读出布居与 ADC I/Q 之间需独立读出标定', '布居取模型期望值']
    )
    return model


def _source_fit(x, y, function, seed, bounds, fit_name, *, constant_background=True):
    """Profile independent complex gain/offset out of a physical line shape."""
    import numpy as np
    from scipy.optimize import least_squares

    x, y = np.asarray(x,dtype=float), np.asarray(y,dtype=complex)
    scale = np.linalg.norm(y-y.mean())
    if len(x)<9 or not scale>1e-15:
        return None

    def fit(params):
        shaped = function(x,*params)
        columns = np.column_stack([np.ones_like(x),shaped]) if constant_background else shaped
        values, *_ = np.linalg.lstsq(columns,y,rcond=None)
        residual = columns@values-y
        return values,residual

    def objective(params):
        _, residual = fit(params)
        return np.r_[residual.real,residual.imag]/scale

    optimum = least_squares(objective,seed,bounds=bounds,max_nfev=300)
    coef, residual = fit(optimum.x)
    fraction = 1-float(np.linalg.norm(residual)/scale)**2
    if not optimum.success or fraction<.2:
        return None
    return {'kind':fit_name,'parameters':optimum.x.tolist(),'explainedFraction':fraction,
            'offset':[float(coef[0].real),float(coef[0].imag)],
            'gain':[float(coef[1].real),float(coef[1].imag)],'points':len(x)}


def _spectral_fit(method, x, y):
    import numpy as np

    x, y = np.asarray(x), np.asarray(y)
    lo, span = float(np.min(x)),float(np.ptp(x))
    if span<=0:
        return None
    scaled = (x-lo)/span
    cavity = method in CAVITY
    def transfer(f,center,width,delay=0.):
        z = 2*(f-center)/width
        if not cavity:
            return 1/(1+z*z)
        delay_response = np.exp(-2*np.pi*1j*delay*f)
        return np.column_stack([delay_response,delay_response/(1+1j*z)])
    if cavity:
        phase_slope = float(np.polyfit(scaled,np.unwrap(np.angle(y)),1)[0])
        cycles_limit = .5/float(np.median(np.diff(np.unique(scaled))))
        delay = min(.99*cycles_limit,max(-.99*cycles_limit,-phase_slope/(2*np.pi)))
        fits = [_source_fit(scaled,y,transfer,[center,width,delay],([0.,.003,-cycles_limit],[1.,2.,cycles_limit]),
                            'complex_cavity',constant_background=False)
                for center in (.25,.5,.75) for width in (.08,.3)]
    else:
        fits = [_source_fit(scaled,y,transfer,[center,width],([0.,.003],[1.,2.]),'spectral_conditional_difference')
                for center in (.25,.5,.75) for width in (.08,.3)]
    fit = max((f for f in fits if f),key=lambda f:f['explainedFraction'],default=None)
    if fit:
        fit['resonanceHz'] = lo+span*fit['parameters'][0]
        fit['linewidthHz'] = span*fit['parameters'][1]
        if cavity:
            fit['referenceHz'] = lo
            fit['receiverPhaseSlopeRadPerHz'] = -2*math.pi*fit['parameters'][2]/span
    return fit


def _decay_fit(method, x, y, span, period=None):
    import numpy as np

    if method=='sq_t1':
        shape = lambda t,decay: np.exp(-t/decay)
    elif period and period>0:
        frequency = span/period
        def shape(t, decay):
            a = np.exp(-t/decay)
            u = 2*np.pi*frequency*t
            return np.column_stack([a*np.cos(u),a*np.sin(u)])
    else:
        return None
    fit = _source_fit(np.asarray(x)/span,y,shape,[.35],([.001],[100.]),'complex_decay')
    if fit:
        fit['decayS'] = fit['parameters'][0]*span
    return fit


def fit_observation(method, points):
    """Estimate interpretable curve descriptors on one observed/predicted side."""
    points = [p for p in points if number(p['x']) and number(p.get('i')) and number(p.get('q'))]
    if len(points)<9:
        return {}
    x = [p['x'] for p in points]
    y = [complex(p['i'],p['q']) for p in points]
    span = max(x)-min(x)
    if span<=0:
        return {}
    if method in CAVITY or method=='sq_spectroscopy':
        fit = _spectral_fit(method,x,y)
        return {key:fit[key] for key in ('resonanceHz','linewidthHz')} if fit else {}
    if method=='sq_t1':
        decay = _decay_fit(method,x,y,span)
        return {'t1S':decay['decayS']} if decay else {}
    fitted = fit_period([(x,y)])
    if not fitted:
        return {}
    period = fitted['period']
    if method=='sq_rabi_time':
        return {'periodS':period,'piTimeS':period/2}
    if method in {'sq_ramsey','sq_echo'}:
        decay = _decay_fit(method,x,y,span,period)
        return {'fringeHz':1/period,**({'t2S':decay['decayS']} if decay else {})}
    return {}


def calibrate(plan, observation, options):
    if observation.get('id') != plan['id']:
        raise APIError('QUTIP_OBSERVATION_MISMATCH','首测读数与冻结计划不一致')
    model = validate_model(plan, options)
    points = [p for p in observation['points'] if number(p.get('i')) and number(p.get('q'))]
    x = [p['x'] for p in points]
    y = [complex(p['i'],p['q']) for p in points]
    span = max(x)-min(x) if len(x)>1 else 0.
    method = plan['procedureId']
    fit = None
    calibration = {}
    if method in CAVITY and span>0:
        fit = _spectral_fit(method,x,y)
        if fit:
            calibration = {key:fit[key] for key in ('resonanceHz','linewidthHz')}
    elif method=='sq_spectroscopy' and span>0:
        differential = [p for p in points if number((p.get('reference') or {}).get('i'))
                        and number((p.get('reference') or {}).get('q'))]
        if differential:
            x = [p['x'] for p in differential]
            y = [complex(p['i']-p['reference']['i'],p['q']-p['reference']['q']) for p in differential]
        fit = _spectral_fit(method,x,y) if x else None
        if fit:
            calibration['qubitFrequencyHz'] = fit['resonanceHz']
            calibration['linewidthHz'] = fit['linewidthHz']
    elif method=='sq_t1' and span>0:
        fit = _decay_fit(method,x,y,span)
        if fit:
            calibration['t1S'] = fit['decayS']
    elif method in {'sq_rabi_time','sq_ramsey','sq_echo'} and span>0:
        fit = fit_period(_observed_traces(points).values())
        if fit:
            fit['kind'] = 'complex_period'
        if fit and method=='sq_rabi_time':
            amp = plan['controls'].get('driveAmplitude')
            if plan['controls'].get('segmentsByPoint'):
                amp = next((p['amplitude'] for row in plan['controls']['segmentsByPoint'] for p in row if p['channel']=='XY' and p['amplitude']>0),amp)
            if number(amp) and amp>0:
                calibration['driveGainHzPerAU'] = 1/(fit['period']*amp)
        elif fit and method in {'sq_ramsey','sq_echo'}:
            decay = _decay_fit(method,x,y,span,fit['period'])
            if decay and decay['explainedFraction']>.65:
                fit['decayFit'] = decay
                t2 = decay['decayS']
                relaxation_rate = 1/(2*model['t1S']) if model['t1S'] else 0.
                if 1/t2 > relaxation_rate:
                    calibration['tphiS'] = 1/(1/t2-relaxation_rate)
            nominal_fringe = plan['controls'].get('analysisRotationHz')
            if method=='sq_ramsey' and number(nominal_fringe) and 'detuningHz' not in options:
                candidates = [sign/fit['period']-nominal_fringe for sign in (1,-1)]
                chosen = min(candidates,key=abs)
                fit['detuningCandidatesHz'] = candidates
                fit['selectedDetuningHz'] = chosen
                fit['detuningBranchEvidence'] = '按接近名义驱动频率选择分支；单路条纹幅频无法独立确定方向'
                calibration['qubitFrequencyHz'] = plan['controls']['driveHz']+chosen
    for key,value in calibration.items():
        if key not in options:
            model[key] = value
            model['parameterSources'][key] = '首测原始 I/Q 拟合'
    model.update(calibrationFit=fit, calibrationPlanHash=plan['planHash'],
                 calibrationRawSha256=observation['rawSha256'],calibrationOperationId=plan.get('operationId'))
    return model


def _collapse(rate, op, prefactor=1.):
    return [] if rate is None else [math.sqrt(prefactor*MICROSECOND/rate)*op]


def _pred_single(qt, plan, model, coordinate, reference=False):
    control = plan.get('controls',{})
    method = plan['procedureId']
    stamp = 'referenceSegmentsByPoint' if reference else 'segmentsByPoint'
    idx = plan['axes'][0]['values'].index(coordinate)
    segments = control[stamp][idx] if control.get(stamp) else None
    a = qt.destroy(model['levels'])
    n = a.dag()*a
    anharmonicity = model['anharmonicityHz'] or 0.
    phase_free = math.pi*anharmonicity * a.dag()*a.dag()*a*a
    diss = _collapse(model['t1S'],a)+_collapse(model['tphiS'],n,2)
    basis = model['levels']
    projector1 = qt.fock_dm(basis,1)
    projector2 = qt.fock_dm(basis,2) if basis==3 else None
    if not segments:
        if method=='sq_spectroscopy':
            frequency = coordinate
            duration = control.get('durationS',8e-6)
            segments = [{'channel':'XY','envelopeStartS':0.,'envelopeDurationS':duration,'phaseRad':0.,
                         'amplitude':0. if reference else control.get('driveAmplitude',.05),'frequencyHz':frequency},
                        {'channel':'Read in','startS':duration}]
        elif method=='sq_rabi_time':
            frequency = control.get('driveHz',5e9)
            segments = [{'channel':'XY','envelopeStartS':0.,'envelopeDurationS':coordinate,'phaseRad':0.,
                         'amplitude':control.get('driveAmplitude',.5),'frequencyHz':frequency},
                        {'channel':'Read in','startS':coordinate}]
        else:
            frequency = control.get('driveHz',5e9)
            pi_duration = control.get('piDurationS',1/(2*model['driveGainHzPerAU']))
            pi_gate = {'channel':'XY','phaseRad':0.,'amplitude':1.,'frequencyHz':frequency}
            half = pi_duration/2
            if method=='sq_t1':
                segments = [{**pi_gate,'envelopeStartS':0.,'envelopeDurationS':pi_duration},
                            {'channel':'Read in','startS':coordinate+pi_duration}]
            else:
                cursor = half+coordinate+(pi_duration if method=='sq_echo' else 0.)
                segments = [{**pi_gate,'envelopeStartS':0.,'envelopeDurationS':half},
                            {**pi_gate,'envelopeStartS':cursor,'envelopeDurationS':half, 'phaseRad':model['analysisPhaseRad']},
                            {'channel':'Read in','startS':cursor+half}]
                if method=='sq_echo':
                    segments.insert(1,{**pi_gate,'envelopeStartS':half+coordinate/2,'envelopeDurationS':pi_duration})
    drive = [s for s in segments if s['channel']=='XY']
    drive_hz = drive[0]['frequencyHz'] if drive else (coordinate if method=='sq_spectroscopy' else control.get('driveHz',5e9))
    free = (2*math.pi*(model['qubitFrequencyHz']-drive_hz)*n+phase_free)*MICROSECOND
    state, elapsed = qt.fock_dm(basis,0), (drive[0]['envelopeStartS'] if drive else 0.)
    for gate in drive:
        start,length = gate['envelopeStartS'],gate['envelopeDurationS']
        phase = complex(math.cos(gate['phaseRad']),math.sin(gate['phaseRad']))
        if gate.get('shape','DC') not in {'DC','square'} or gate['frequencyHz'] != drive_hz:
            raise APIError('QUTIP_CONTROL_UNSUPPORTED', '当前执行计划的包络或多载波尚未覆盖')
        h = math.pi*model['driveGainHzPerAU']*gate['amplitude']*MICROSECOND*(phase*a.dag()+phase.conjugate()*a)
        state = _evolve(qt,state,free,diss,start-elapsed,model)
        state = _evolve(qt,state,free+h,diss,length,model)
        elapsed = start+length
    read_start = next(s['startS'] for s in segments if s['channel']=='Read in')
    if drive:
        state = _evolve(qt,state,free,diss,read_start-elapsed,model)
    return {'p1':float(qt.expect(projector1,state)),
            'leakage':float(qt.expect(projector2,state)) if projector2 is not None else 0.}


def _cavity(qt, model, drive_hz):
    # The driven damped linear mode has its exact steady state at the
    # coherent displacement below. QuTiP evaluates the quadratures.
    attenuation = 2*(drive_hz-model['resonanceHz']) / model['linewidthHz']
    amplitude = 1/(1+attenuation*1j)
    state, a = qt.coherent(18,amplitude),qt.destroy(18)
    response = complex(qt.expect(a,state))
    fit = model.get('calibrationFit')
    if fit and fit.get('kind')=='complex_cavity':
        response = complex(*fit['offset'])+complex(*fit['gain'])*response
        phase = (drive_hz-fit['referenceHz'])*fit['receiverPhaseSlopeRadPerHz']
        response *= complex(math.cos(phase),math.sin(phase))
    return {'responseI':response.real,'responseQ':response.imag,'responseMagnitude':abs(response)}


def _pair_operators(qt, model):
    ident, annihilate = qt.qeye(3), qt.destroy(3)
    a, b = qt.tensor(annihilate,ident), qt.tensor(ident,annihilate)
    n, m = a.dag()*a,b.dag()*b
    exchange = a.dag()*b+a*b.dag()
    h = (model['pairDriveDetuningHz']*n + model['pairDetuningHz']*m +
         model['anharmonicityHz']/2*a.dag()*a.dag()*a*a +
         model['pairAnharmonicityHz']/2*b.dag()*b.dag()*b*b +
         model['zzHz']*n*m + model['couplingHz']*exchange) * (2*math.pi*MICROSECOND)
    diss = (_collapse(model['t1S'],a)+_collapse(model['tphiS'],n,2) +
            _collapse(model['pairT1S'],b)+_collapse(model['pairTphiS'],m,2))
    vector = {(i,j):qt.tensor(qt.basis(3,i),qt.basis(3,j)) for i in range(3) for j in range(3)}
    return h,m,diss,vector


def _wrap(phase):
    return math.atan2(math.sin(phase),math.cos(phase))


def _populations(qt, vector, state):
    populations = {f'p{i}{j}':float(qt.expect(vector[i,j].proj(),state)) for i,j in vector}
    populations['leakage'] = sum(value for key,value in populations.items() if '2' in key)
    return populations


def _evolve_static_pair(qt, state, hamiltonian, dissipators, duration):
    """Propagate a constant Hamiltonian without stepping through its fast phases."""
    if duration == 0:
        return state
    dt = duration / MICROSECOND
    if dissipators:
        evolution = (qt.liouvillian(hamiltonian,dissipators)*dt).expm()
        return qt.vector_to_operator(evolution*qt.operator_to_vector(state))
    unitary = (-1j*dt*hamiltonian).expm()
    return unitary*state*unitary.dag()


def _pair(qt, method, model, coordinate):
    h, n_target, diss, vector = _pair_operators(qt,model)
    if method=='pair_exchange':
        state = _evolve_static_pair(qt,vector[1,0].proj(),h,diss,coordinate)
        return _populations(qt,vector,state)
    if method=='pair_conditional_ramsey':
        energies, dressed = h.eigenstates()
        logical = [(0,0),(0,1),(1,0),(1,1)]
        # Match all four logical labels simultaneously, without assigning one
        # dressed level twice at an avoided crossing.
        from scipy.optimize import linear_sum_assignment
        overlaps = [[abs(vector[key].overlap(eigenstate))**2 for eigenstate in dressed] for key in logical]
        _, corresponding = linear_sum_assignment(overlaps,maximize=True)
        rates = [(energies[corresponding[k+1]]-energies[corresponding[k]])/(2*math.pi*MICROSECOND) for k in (0,2)]
        phase = model['analysisPhaseRad']
        analyzer=(qt.basis(3,0)+complex(math.cos(phase),math.sin(phase))*qt.basis(3,1)).unit()
        projector = qt.tensor(qt.qeye(3), analyzer.proj())
        p = []
        for control in (0,1):
            ground, excited = vector[control,0],vector[control,1]
            initial = (ground+excited).unit()
            evolved = _evolve_static_pair(qt,initial.proj(),h,diss,coordinate)
            p.append(float(qt.expect(projector,evolved)))
        return {'p1Control0':p[0],'p1Control1':p[1],'zzHz':float(rates[1]-rates[0]),
                'control0FrequencyHz':float(rates[0]),'control1FrequencyHz':float(rates[1])}
    amp,duration = coordinate
    h += 2*math.pi*MICROSECOND*amp*model['fluxHzPerAU']*n_target
    basis = [vector[0,0],vector[0,1],vector[1,0],vector[1,1]]
    state = _evolve_static_pair(qt,sum(basis[1:],basis[0]).unit().proj(),h,diss,duration)
    base = basis[0]
    coherences = [complex((v.dag()*state)*base) for v in basis[1:]]
    phase = None
    if all(abs(val)>1e-6 for val in coherences):
        conditional = coherences[2]*coherences[0].conjugate()*coherences[1].conjugate()
        phase = math.atan2(conditional.imag,conditional.real)
    return {**_populations(qt,vector,state),'conditionalPhaseRad':phase,
            'conditionalPhaseErrorRad':None if phase is None else _wrap(phase-math.pi)}


def predict_point(plan, model, coordinate):
    qt = _qutip()
    method = plan['procedureId']
    if method in CAVITY:
        return _cavity(qt,model,coordinate)
    if method in PAIR:
        controls = {k:v for k,v in plan.get('controls',{}).items() if k in EXTRA}
        effective = {**model, **controls}
        return _pair(qt,method,effective,coordinate)
    if method not in SINGLE:
        raise APIError('QUTIP_CONTROL_UNSUPPORTED','此任务尚无对应的物理模型')
    result = _pred_single(qt,plan,model,coordinate)
    if method=='sq_spectroscopy':
        result['referenceP1'] = _pred_single(qt,plan,model,coordinate,reference=True)['p1']
        result['differentialP1'] = result['p1']-result['referenceP1']
    return result
