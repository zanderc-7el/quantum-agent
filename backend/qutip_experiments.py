"""Method catalogue and observations for QuTiP extension jobs."""
from itertools import product
import math

from .common import APIError, digest, number
from .qutip_models import fit_period, residual_statistics


PAIR_MISSING = [
    '同一芯片版本和有序比特对的首测及独立复测，含采集时间、操作编号和原始读数',
    '对应执行计划及通道、制备态、分析相位、频率或磁通幅度和时长',
    '匹配目标读出条件的独立联合标定，泄漏比较另需高能级读出',
]
SHARED = {'detuningHz':0, 't1S':None, 'tphiS':None, 'rtol':1e-7, 'atol':1e-9}
SINGLE = {**SHARED, 'levels':2, 'driveGainHzPerAU':1.75e6, 'anharmonicityHz':None}
PAIR = {**SHARED, 'levels':3, 'anharmonicityHz':-250e6, 'pairAnharmonicityHz':-260e6,
        'pairT1S':None, 'pairTphiS':None, 'couplingHz':0, 'zzHz':0, 'pairDetuningHz':0,
        'fluxHzPerAU':2e8, 'analysisPhaseRad':0}


def _sweep(name, unit, start, end, count):
    return {'name':name, 'unit':unit, 'values':[round(start + (end-start)*i/(count-1), 15) for i in range(count)]}


def methods():
    time = _sweep('time','s',0,4e-6,41)
    coherence = _sweep('time','s',0,50e-6,41)
    pair_time = _sweep('time','s',0,4e-6,41)
    entries = [
        ('ro_resonator_survey','腔谱',[_sweep('readout_frequency','Hz',6.99e9,7.03e9,41)],{'resonanceHz':7.01e9,'linewidthHz':2e6},1),
        ('sq_spectroscopy','比特谱',[_sweep('drive_frequency','Hz',4.845e9,4.875e9,41)],SINGLE,1),
        ('sq_rabi_time','时间 Rabi',[time],SINGLE,1),
        ('sq_t1','T₁',[coherence],{**SINGLE,'t1S':20e-6},1),
        ('sq_ramsey','Ramsey',[coherence],{**SINGLE,'detuningHz':150e3,'tphiS':25e-6},1),
        ('sq_echo','Echo',[coherence],{**SINGLE,'tphiS':35e-6},1),
        ('pair_conditional_ramsey','双比特条件 Ramsey',[pair_time],{**PAIR,'zzHz':0.8e6},2),
        ('pair_exchange','双比特交换振荡',[pair_time],{**PAIR,'couplingHz':1e6},2),
        ('pair_cz','CZ 幅度 × 时长',[_sweep('amplitude','a.u.',0,1,15),_sweep('time','s',0,400e-9,21)],
         {**PAIR,'couplingHz':12e6,'pairDetuningHz':220e6},2),
    ]
    return [{'id':id_, 'label':label, 'axes':axes, 'modelDefaults':model, 'qubitCount':count, 'dim':len(axes),
             'requiredData':PAIR_MISSING if count == 2 else ['同一实验的归档控制计划和独立采集', '同条件独立读出标定']}
            for id_,label,axes,model,count in entries]


def exploratory_plan(body):
    method = next((m for m in methods() if m['id'] == body.get('procedureId')), None)
    if method is None:
        raise APIError('QUTIP_METHOD_UNKNOWN','请选择支持的仿真实验')
    qubits = body.get('orderedQubits')
    if not isinstance(qubits,list) or len(qubits) != method['qubitCount'] or any(
        not isinstance(q,str) or not q.strip() or len(q) > 48 for q in qubits
    ) or len(set(qubits)) != len(qubits):
        raise APIError('QUTIP_QUBITS_INVALID','请选择有序且互不相同的比特')
    axes = body.get('axes',method['axes'])
    if not isinstance(axes,list) or len(axes) != len(method['axes']):
        raise APIError('QUTIP_AXES_INVALID','扫描轴数量与实验不一致')
    count = 1
    normalized = []
    unit_ranges = {'Hz':(1e5,40e9), 's':(0,1e-3), 'a.u.':(-1.,1.)}
    for axis, expected in zip(axes,method['axes']):
        if not isinstance(axis,dict) or axis.get('name') != expected['name'] or axis.get('unit') != expected['unit']:
            raise APIError('QUTIP_AXES_INVALID','扫描轴名称或单位与实验不一致')
        values = axis.get('values')
        lo, hi = unit_ranges[axis['unit']]
        if (not isinstance(values,list) or not 2 <= len(values) <= 401 or
            not all(number(n) and lo <= n <= hi for n in values) or
            any(x >= y for x,y in zip(values, values[1:]))):
            raise APIError('QUTIP_AXES_INVALID','扫描点须在有效范围内严格递增')
        normalized.append({**axis,'values':values})
        count *= len(values)
    if count > 2500:
        raise APIError('QUTIP_AXES_LIMIT','单次仿真最多 2500 点')
    plan = {'procedureId':method['id'],'id':'exploration','orderedQubits':qubits,'axes':normalized,
            'controls':{},'stage':'simulation','source':'user_configured_simulation'}
    if isinstance(body.get('chipVersionId'),str) and body['chipVersionId']:
        plan['chipVersionId'] = body['chipVersionId']
    return {**plan,'planHash':digest(plan),'label':method['label'],'missingData':method['requiredData']}


def grid(plan):
    axes = [axis['values'] for axis in plan['axes']]
    if len(axes) == 1:
        return list(axes[0])
    return [list(coordinates) for coordinates in product(*axes)]


def coordinate_key(value):
    return tuple(value) if isinstance(value,list) else value


def _signal_fit(rows,measured,field,procedure):
    from .qutip_extended_models import fit_observation
    if measured:
        points = [{'x':r['coordinate'], 'i':r['i'], 'q':r['q'], 'reference':r['reference']}
                  for r in rows if not r['excluded'] and number(r['i']) and number(r['q'])]
    else:
        points = [{'x':r['coordinate'], 'i':r['observables'].get('responseI',r['observables'][field]),
                   'q':r['observables'].get('responseQ',0.)}
                  for r in rows if not r['excluded'] and number(r['observables'].get(field))]
    return fit_observation(procedure,points)


def compare(plan,model,predictions,observation=None,readout=None,mask=None):
    from .science_comparison import forward_observation
    field = {'ro_resonator_survey':'responseMagnitude', 'pair_exchange':'p01',
             'pair_cz':'conditionalPhaseRad','pair_conditional_ramsey':'p1Control1'}.get(plan['procedureId'],'p1')
    mask = mask or {}
    points = {coordinate_key(p['x']):p for p in (observation or {}).get('points',[])}
    projection = None
    if readout:
        context = plan['readoutCalibrationContext']
        projection = readout['result']['document']['appliesTo']['projection']
        expected = forward_observation([p.get(field) for p in predictions],readout,context,plan['acquiredAt'])
    else:
        expected = [None]*len(predictions)
    rows = []
    for coordinate,prediction,expected_reading in zip(grid(plan),predictions,expected):
        key = coordinate_key(coordinate)
        point = points.get(key,{})
        i,q = point.get('i'),point.get('q')
        if projection and number(i) and number(q):
            reading = sum((value-base)*n for value,base,n in zip((i,q),projection['origin'],projection['direction']))
        else:
            reading = i
        if point.get('quantity') == field and point.get('unit') in ('probability','rad'):
            reading = point['value']
            expected_reading = prediction.get(field)
        excluded = mask.get(key)
        residual = reading-expected_reading if number(reading) and number(expected_reading) and not excluded else None
        if residual is not None and field == 'conditionalPhaseRad':
            residual = math.atan2(math.sin(residual),math.cos(residual))
        rows.append({'coordinate':coordinate,'observables':prediction,'population':prediction.get(field),
                     'i':i,'q':q,'measured':reading,'predicted':expected_reading,'residual':residual,
                     'exclusionReason':excluded,'excluded':bool(excluded),'missing':observation is not None and not point,
                     'captures':point.get('captures',[]),'reference':point.get('reference')})
    residuals = [r['residual'] for r in rows if r['residual'] is not None]
    bias,rmse = residual_statistics(residuals)
    metrics = {'plannedCount':len(rows),'comparableCount':len(residuals),'meanBias':bias,'rmse':rmse,
               'missingCount':sum(r['missing'] for r in rows),'excludedCount':sum(r['excluded'] for r in rows)}
    if observation is not None and len(plan['orderedQubits']) == 1:
        for side, measured in [('predicted',False),('measured',True)]:
            for name,value in (_signal_fit(rows,measured,field,plan['procedureId']) or {}).items():
                metrics[side+name[0].upper()+name[1:]] = value
        if field == 'responseMagnitude' and model.get('calibrationFit'):
            metrics.update(predictedResonanceHz=model['resonanceHz'], predictedLinewidthHz=model['linewidthHz'])
        if number(metrics.get('predictedPeriodS')) and number(metrics.get('measuredPeriodS')):
            metrics['periodBias'] = metrics['measuredPeriodS']-metrics['predictedPeriodS']
            if plan['procedureId']=='sq_rabi_time':
                metrics['predictedPiTime'] = metrics['predictedPeriodS']/2
                metrics['measuredPiTime'] = metrics['measuredPeriodS']/2
    if field == 'p1Control1':
        metrics['zzHz'] = predictions[0].get('zzHz') if predictions else None
    if field == 'p01':
        fit = fit_period([(plan['axes'][0]['values'],[p.get('p01') for p in predictions])])
        metrics['predictedPeriod'] = fit['period'] if fit else None
    is_pair = len(plan['orderedQubits']) == 2
    reason = ('仅仿真 · 缺少匹配的真实采集' if is_pair else '探索仿真 · 尚未绑定真实采集') if observation is None else (
        None if residuals else '缺少与实测观测量、单位和读出条件匹配的独立标定。实测和预测并列。')
    next_step = ('独立核对 ZZ；选择不同失谐的交换切片，检查耦合与磁通换算分别能否解释偏差。'
                 if is_pair else '使用相同读出设置采集独立参考态和重复控制点，区分读出漂移与模型参数偏差。')
    return {'rows':rows,'metrics':metrics,'unit':(observation or {}).get('unit','model'),
            'quantity':(observation or {}).get('quantity',field),'predictionQuantity':field,
            'periodUnit':plan['axes'][0]['unit'],'reason':reason,'missingData':plan.get('missingData',[]),
            'physicalAcceptance':'待匹配实测' if observation is None else '未登记独立物理阈值',
            'diagnostics':[{'title':'读出与模型核对','observation':reason or '已计算同量纲残差',
                'sources':[plan['id']],
                'evidence':{'planHash':plan['planHash'],'calibrationFit':model.get('calibrationFit'),
                            'matchedCoordinates':len(residuals),'targetRawSha256':(observation or {}).get('rawSha256')},
                'nextStep':next_step,'status':'待独立验证'}]}
