from QOS.Frame import repeat_measure, set_once, get_once, optimize_experiment
from Meas import ADC2, NA2, SEQ, SetClass, GetClass, SA
from QOS.WorkSpace import start, QOS_WORKSPACE

from ..utils import set_measQ, add_file


def before_get(**kw):
    '''2号制冷机国盾系统'''
    um = kw['um']
    master = um.ins_pool['QC1_A_DA']  # 1号机测试用
    Mline = kw['cfg']['ADC_Meas']['current_PROB']
    count = kw['cfg']['ADC_Meas'][Mline]['para']['shots']
    period = kw['cfg']['ADC_Meas']['global']['timeSeq']['period']
    master.set_trig(count=count, period=period, delay=None)
    # ad = um.ins_pool['QC3_A_AD']
    # ad = um.ins_pool['QC1_B_AD']
    ad_ch = kw['cfg']['ADC_Meas'][Mline]['inst']['ADCCh']
    ad_handle, ch = um._get_handle_ch(ad_ch)
    ad_handle.StartCapture()
    master.enable_triggger()


async def ADC_Executor(experiment, wait=0.01, save_backend='dat.fig', **kw):
    exp_name = experiment.pop('name')
    measQ = experiment.pop('measQ')
    set_measQ(measQ)
    um = QOS_WORKSPACE['um']
    rd = await ADC2.Experiment2(**experiment,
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

    meas = ADC2.Experiment2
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

# async def SEQ_Executor(experiment, exec_mode='setget'):
#     def after_get(**kw):
#         # print('reset DDS Sequence play!')
#         # kw['um'].ins_pool['Tek7_SEQ'].resetplay()
#         # kw['um'].ins_pool['Tek7_SEQ'].stop()
#         # kw['um'].ins_pool['Tek7_SEQ'].run()
#         pass

#     async def starting_gun(**kw):
#         shots = kw['shots']
#         print(shots)
#         dg645 = kw['um'].ins_pool['DG645']
#         dg645.BurstMode_init(count=shots+1, delay=2, period=500e-6)
#         adc = kw['um'].ins_pool['ATS']
#         # adc.setValue('shots', shots)
#         await um.setValue('ADC.CH2.shots',shots)

#         # adc.startCapture()
#         # await adc.start_capture()
#         dg645.startGun()
#     exp_name = experiment.pop('name')
#     measQ = experiment.pop('measQ')
#     set_measQ(measQ)
#     rd = await SEQ.Experiment2(**experiment,
#                                exec_mode=exec_mode,
#                                starting_gun=starting_gun,
#                                after_get=after_get,
#                                Umanager=um,
#                                wait=2)

#     add_file(f'ADC.{exp_name}.{measQ}', str(rd.id_list[0]), filedict_file)
#     return rd
