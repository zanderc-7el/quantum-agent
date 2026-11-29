# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import re

from QOS.Frame import asyncMeasurement,MeasClassGenerator,ExperimentGenerator
from QOS.WorkSpace import getPara
from Meas.SetClass import gateMap_set
from Meas.GetClass import ADC2get,IQ_get

__all__=[
    'gateMap_Meas','gateMap_Meas2',
    'Experiment','Experiment2','ADC2Func_Generator',
]


gateMap_Meas = MeasClassGenerator(gateMap_set,ADC2get,parent=asyncMeasurement)
Experiment = ExperimentGenerator(gateMap_Meas)

gateMap_Meas2 = MeasClassGenerator(gateMap_set,IQ_get,parent=asyncMeasurement)
Experiment2 = ExperimentGenerator(gateMap_Meas2)


def configure_sweep_config(name,qubit='Q1',PROB='PROB1'):
    sweep_config={
        'name':name,
        'Flux':f'cfg.{qubit}.para.fluxValue',
        'probLoFreq':f'cfg.ADC_Meas.{PROB}.para.probLoFreq',
        'probLoPower':f'cfg.ADC_Meas.{PROB}.para.probLoPower',
        'probCarryScale':f'cfg.{qubit}.para.probCarryScale',
        'drivFreq':f'cfg.{qubit}.para.drivFreq',
        'piAmp':f'cfg.{qubit}.gate.U_gates.pi_amp',
        'piLen':f'cfg.{qubit}.gate.U_gates.pi_len',
        'Time':f'cfg.{qubit}.gate.Exp_gates.time',
        'Lambda1':f'cfg.{qubit}.gate.U_gates.lambda1',
        'Z_Flux':f'cfg.{qubit}.gate.U_gates.z_amp',
        'unit':{
            'Flux':'V',
            'probLoFreq':'Hz',
            'probCarryScale':'a.u.',
            'drivFreq':'Hz',
            'piAmp':'a.u.',
            'piLen':'s',
            'Time':'s',
            'Lambda1':'a.u.',
            'Z_Flux':'V'
        },
    }
    return sweep_config

def configure_gateMap(name,qubit='Q1'):
    gate_dict = {
        'S21':'Blank_1e-6',
        'Spectrum':'X',
        'Spectrum2D':'X',
        'PowerRabi':'Rabi',
    }
    if (name in ['Rabi','T1','Ramsey','Echo']) or any([re.match(pat,name) for pat in ['CP_','CPMG_','UDD_','DRAG_']]):
        gate = name
    elif name in gate_dict.keys():
        gate = gate_dict[name]
    else:
        gate = 'Blank_1e-6'
    return {qubit:[gate]}

def ADC2Func_Generator(*keys,name=None,description=''):
    assert name is not None,f'Error: name is None!'
    async def ADC2Func(*para_list,qubit='Q1',gateMap=None,config=None,setting=None,tags=[],constrains=(),Umanager=None,**kw):
        config,setting,tags,Umanager = getPara(config,setting,tags,Umanager)
        setting['gateMap'] = configure_gateMap(name,qubit=qubit) if gateMap is None else gateMap
        PROB=config[qubit]['inst']['ADC_PROB']
        sweep_config=configure_sweep_config(name,qubit=qubit,PROB=PROB)
        sweep_setting=dict(zip(keys,para_list))
        rd=await Experiment2(sweep_config,sweep_setting,
                    config=config,setting=setting,tags=tags,constrains=constrains,Umanager=Umanager,**kw)
        return rd
    
    ADC2Func.__name__ = name
    ADC2Func.__doc__ = f"""
    {name}: {description}

    Args:
       {", ".join(keys)}: para_list,
       qubit: 'Q1',
       gateMap: None,
       config: None,
       setting:None,
       tags: [],
       constrains: (),
       Umanager: None,
       **kw
    """
    return ADC2Func