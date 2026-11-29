# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import copy

from QOS.Frame import asyncMeasurement,MeasClassGenerator,ExperimentGenerator
from QOS.WorkSpace import getPara
from Meas.SetClass import NAset
from Meas.GetClass import NAget


__all__=[
    'NAset','NAget','NA_Meas',
    'Experiment','S21Func_Generator'
]

NA_Meas = MeasClassGenerator(NAset,NAget,parent=asyncMeasurement)
Experiment = ExperimentGenerator(NA_Meas)



def configure_sweep_config(name,qubit='Q1'):
    sweep_config={
        'name':name,
        'Power':'st.Power',
        'Flux':f'cfg.{qubit}.para.fluxValue',
        'drivPower':f'cfg.{qubit}.para.drivLoPower',
        'drivFreq':f'cfg.{qubit}.para.drivLoFreq',
        'unit':{
            'Power':'dbm',
            'Flux':'V',
            'drivPower':'dbm',
            'drivFreq':'Hz',
        },
    }
    return sweep_config

def S21Func_Generator(*keys,name=None,description=''):
    name = '_'.join(['S21',*keys]) if name is None else name
    async def S21Func(*para_list,qubit='Q1',config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
        config,setting,tags,Umanager = getPara(config,setting,tags,Umanager)
        setting['drivQubit'] = qubit
        sweep_config=configure_sweep_config(name,qubit=qubit)
        sweep_setting=dict(zip(keys,para_list))
        rd=await Experiment(sweep_config,sweep_setting,
                    config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
        return rd

    S21Func.__name__ = name
    S21Func.__doc__ = f"""
    {name}: {description}

    Args:
       {", ".join(keys)}: para_list,
       qubit: 'Q1',
       config: None,
       setting:None,
       tags: [],
       constrains: (),
       Umanager: None,
       **kw
    """
    return S21Func
