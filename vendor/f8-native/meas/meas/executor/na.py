from QOS.Frame import repeat_measure, set_once, get_once, optimize_experiment
from Meas import ADC2, NA2, SEQ, SetClass, GetClass, SA
from QOS.WorkSpace import start, QOS_WORKSPACE

from ..utils import set_measQ, add_file

def before_get_NS(**kw):
    '''NS系统'''
    um = kw['um']
    master = um.ins_pool['NS_DEV']
    qsync = um.ins_pool['NS_SYNC']
    Mline = kw['cfg']['ADC_Meas']['current_PROB']
    count = kw['cfg']['ADC_Meas'][Mline]['para']['shots']
    period = kw['cfg']['ADC_Meas']['global']['timeSeq']['period']
    qsync.BurstMode_init(count=count, delay=None, period=period)
    # qsync.write('shots', count)
    # qsync.write('TrigPeriod', period)
    # print(f"qsync.BurstMode_init(count={count}, delay=None, period={period})  ######")
    master.setValue('StartCapture', '', ch=1)
    qsync.setValue('TRIG', '')

async def before_get(**kw):
    '''Ceyear系统'''
    # um = kw['um']
    # # master = um.ins_pool['CY_Station1']

    # Mline = kw['cfg']['ADC_Meas']['current_PROB']
    # count = kw['cfg']['ADC_Meas'][Mline]['para']['shots']
    # period = kw['cfg']['ADC_Meas']['global']['timeSeq']['period']
    # All_PROBs = kw['cfg']['ADC_Meas']['All_PROBs']

    # master_ch = kw['cfg']['ADC_Meas']['global']['master_ch']
    # master, ch = um._get_handle_ch(master_ch)

    # for PROB in All_PROBs:
    #     ADC_CH = kw['cfg']['ADC_Meas'][PROB]['inst']['ADCCh']
    #     await um.setValue(f'{ADC_CH}.StartCapture', 0)
    # master.set_trigger(count, period)
    pass

async def NA_Executor(experiment, wait=0.01, save_backend='dat.fig',**kw):
    exp_name = experiment.pop('name')
    measQ = experiment.pop('measQ')
    set_measQ(measQ)
    um = QOS_WORKSPACE['um']
    um.updatecfg()
    print(exp_name)
    rd = await NA2.Experiment(**experiment,
                              Umanager=um,
                              wait=wait,
                              save_backend=save_backend,
                              before_get=before_get,
                              **kw
                              )
    add_file(f'NA.{exp_name}.{measQ}', str(rd.id_list[0]))
    return rd

async def Repeat_Executor(experiment, repeats=1e6, delta_time=240, wait=0.01,
                          autosave=False, bar_mode='jupyter'):
    exp_name = experiment.pop('name')
    measQ = experiment.pop('measQ')
    um = QOS_WORKSPACE['um']

    meas = NA2.Experiment
    meas_kw = dict(
        Umanager=um,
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

    add_file(f'NA.Repeat_{exp_name}.{measQ}', str(rd.id_list[0]))
    return rd
