from QOS.Frame import repeat_measure, set_once, get_once, optimize_experiment
from Meas import ZI
from QOS.WorkSpace import start, QOS_WORKSPACE

from ..utils import set_measQ, add_file


async def before_get(**kw):
    '''苏黎世仪器系统'''
    um = kw['um']
    # qa = um.ins_pool['**']
    pqsc = um.ins_pool['ZI_PQSC']

    Mline = kw['cfg']['ADC_Meas']['current_PROB']
    count = kw['cfg']['ADC_Meas'][Mline]['para']['shots']
    probT0 = kw['cfg']['ADC_Meas']['global']['timeSeq']['probT0']
    period = kw['cfg']['ADC_Meas']['global']['timeSeq']['period']
    All_PROBs = kw['cfg']['ADC_Meas']['All_PROBs']

    for PROB in All_PROBs:
        ADC_CH = kw['cfg']['ADC_Meas'][PROB]['inst']['ADCCh']
        await um.setValue(f'{ADC_CH}.StartCapture', probT0)
        # qa.start_capture(ch=0, wait_time=probT0)
    pqsc.run_pqsc(repetitions=count, holdoff=period)


async def ADC_Executor(experiment, wait=0.01, save_backend='dat.fig', **kw):
    exp_name = experiment.pop('name')
    measQ = experiment.pop('measQ')
    set_measQ(measQ)
    um = QOS_WORKSPACE['um']
    rd = await ZI.Experiment(**experiment,
                             Umanager=um,
                             wait=wait,
                             save_backend=save_backend,
                             before_get=before_get,
                             **kw
                             )
    add_file(f'ADC.{exp_name}.{measQ}', str(rd.id_list[0]))
    return rd


async def Repeat_Executor(experiment, repeats=1e6, delta_time=240, wait=0.01,
                          autosave=False, bar_mode='jupyter'):
    exp_name = experiment.pop('name')
    measQ = experiment.pop('measQ')
    um = QOS_WORKSPACE['um']

    meas = ZI.Experiment
    meas_kw = dict(
        Umanager=um,
        before_get=before_get,
        wait=0.01,
        autosave=autosave,
        save_backend='dat.fig',
    )
    meas_kw.update(**experiment)

    rd = await repeat_measure(
        meas,
        meas_kw=meas_kw,
        repeats=repeats,
        delta_time=delta_time,
        wait=wait,
        bar_mode=bar_mode,
        autosave=True,
        save_backend='dat.fig',
    )

    add_file(f'ADC.Repeat_{exp_name}.{measQ}', str(rd.id_list[0]))
    return rd
