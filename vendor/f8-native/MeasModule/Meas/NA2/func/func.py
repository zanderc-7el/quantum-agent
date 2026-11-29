# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .. import S21Func_Generator
# from .. import Experiment as NA2_Experiment

__all__ = [
    'S21','S21_Power','S21_Flux','S21_drivFreq',
    'S21_Flux_drivFreq','S21_Flux_drivPower','S21_drivPower_drivFreq',
    'Spectrum','Spectrum2D',
]

S21 = S21Func_Generator(name='S21',description='')
# def S21(qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
#     sweep_config=configure_sweep_config('S21')
#     sweep_setting={}
#     rd=await NA2_Experiment(sweep_config,sweep_setting,
#                 config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
#     return rd
S21_Power = S21Func_Generator('Power',name='S21_Power',description='')
# def S21_Power(powerlist,qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
#     sweep_config=configure_sweep_config('S21_Power')
#     sweep_setting={
#         'Power':powerlist,
#     }
#     rd=await NA2_Experiment(sweep_config,sweep_setting,
#                 config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
#     return rd
S21_Flux = S21Func_Generator('Flux',name='S21_Flux',description='')
# def S21_Flux(fluxlist,qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
#     sweep_config=configure_sweep_config('S21_Flux',qubit=qubit)
#     sweep_setting={
#         'Flux':fluxlist,
#     }
#     rd=await NA2_Experiment(sweep_config,sweep_setting,
#                 config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
#     return rd
S21_drivFreq = S21Func_Generator('drivFreq',name='S21_drivFreq',description='')
Spectrum = S21Func_Generator('drivFreq',name='Spectrum',description='')
# def S21_drivFreq(freqlist,qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
#     sweep_config=configure_sweep_config('S21_drivFreq',qubit=qubit)
#     sweep_setting={
#         'drivFreq':freqlist,
#     }
#     rd=await NA2_Experiment(sweep_config,sweep_setting,
#                 config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
#     return rd
S21_Flux_drivFreq = S21Func_Generator('Flux','drivFreq',name='S21_Flux_drivFreq',description='')
Spectrum2D = S21Func_Generator('Flux','drivFreq',name='Spectrum2D',description='')
# def S21_Flux_drivFreq(fluxlist,freqlist,qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
#     sweep_config=configure_sweep_config('S21_Flux_drivFreq',qubit=qubit)
#     sweep_setting={
#         'Flux':fluxlist,
#         'drivFreq':freqlist,
#     }
#     rd=await NA2_Experiment(sweep_config,sweep_setting,
#                 config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
#     return rd

S21_Flux_drivPower = S21Func_Generator('Flux','drivPower',name='S21_Flux_drivPower',description='')

S21_drivPower_drivFreq = S21Func_Generator('drivPower','drivFreq',name='S21_drivPower_drivFreq',description='')
