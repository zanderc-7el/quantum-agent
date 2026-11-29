# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.Frame import optMeasurement,MeasClassGenerator,ExperimentGenerator, OptGenerator

from Meas.SetClass import IQcali_set,gateMap_set, IQcali_set_new
from Meas.GetClass import SAget

__all__=[
    'IQcali_optMeas','Optimization_IQcali',
    'IQcali_optMeas_gateMap','Optimization_gateMap'
]

# IQcali_optMeas = MeasClassGenerator(IQcali_set,SAget,parent=optMeasurement)
# Optimization_IQcali = OptGenerator(IQcali_optMeas)

IQcali_optMeas = MeasClassGenerator(IQcali_set_new,SAget,parent=optMeasurement)
Optimization_IQcali = OptGenerator(IQcali_optMeas)

IQcali_optMeas_gateMap = MeasClassGenerator(gateMap_set,SAget,parent=optMeasurement)
Optimization_gateMap = OptGenerator(IQcali_optMeas_gateMap)

# async def opt_Leakage(maxsize,qubit,constrains=[],**kw):
#     opt_list=['off_I','off_Q']
#     opt_config={
#         'name':'opt_Leakage',
#         'maxsize':maxsize,
#         'opt_kw':{
#             'start':[0,0],
#             'senstive':[0.01,0.01],
#             'dec':[3,3],
#             'high':[0.3,0.3],
#             'low':[-0.3,-0.3],
#             'fluctuation':0.01,
#         },

#         'off_I':f'cfg.ADC_Meas.{PROB}.cali.off_I',
#         'off_Q':'st.AWG_Q_Off',
#         'unit':{
#             'off_I':'V',
#             'off_Q':'V',
#         }
#     }
#     opt_res=await IQcali_optMeas.init(constrains).measure(opt_list,opt_config,**kw)
#     return opt_res

# async def opt_Leakage_fine(maxsize,config={},setting={},tags=[],constrains=[],Umanager=None,**kw):
#     opt_list=['wd_I_Off','wd_Q_Off']
#     opt_config={
#         'name':'opt_Leakage_fine',
#         'maxsize':maxsize,
#         'opt_kw':{
#             'start':[setting['wd_I_Off'],setting['wd_Q_Off']],
#             'senstive':[0.01,0.01],
#             'dec':[4,4],
#             'high':[0.1,0.1],
#             'low':[-0.1,-0.1],
#             'fluctuation':0.01,
#         },

#         'wd_I_Off':'st.wd_I_Off',
#         'wd_Q_Off':'st.wd_Q_Off',
#         'unit':{
#             'wd_I_Off':'a.u.',
#             'wd_Q_Off':'a.u.',
#         }
#     }
#     opt_res=await IQcali_optMeas.init(config,setting,tags,constrains,Umanager=Umanager).measure(opt_list,opt_config,**kw)
#     return opt_res

# async def opt_mirror(maxsize,config={},setting={},tags=[],constrains=[],Umanager=None,**kw):
#     opt_list=['factor','phase_shift']
#     opt_config={
#         'name':'opt_mirror',
#         'maxsize':maxsize,
#         'opt_kw':{
#             'start':[setting['wd_Q_factor'],setting['phase_shift']],
#             'senstive':[0.1,15],
#             'dec':[3,2],
#             'high':[1.2,40],
#             'low':[0.8,-40],
#             'fluctuation':0.01,
#         },

#         'factor':'st.wd_Q_factor',
#         'phase_shift':'st.phase_shift',
#         'unit':{
#             'Factor':'a.u.',
#             'phase_shift':'deg',
#         }
#     }
#     opt_res=await IQcali_optMeas.init(config,setting,tags,constrains,Umanager=Umanager).measure(opt_list,opt_config,**kw)
#     return opt_res
