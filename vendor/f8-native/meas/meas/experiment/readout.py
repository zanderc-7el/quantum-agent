import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default
from Meas.Readout_tools import readoutM_gateMapList

def get_ReadoutM(measQ, shots=10000, tags=None, setting=None, constrains=None):
    
    name = 'get_ReadoutM'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config['ADC_Meas'][currentProb]['para']['shots'] = shots
    qubits = config['ADC_Meas'][currentProb]['Multi_Readout']['Qubits']
    gateMapList = readoutM_gateMapList(qubits)

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': False,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},
        'index': 0
    }

    sweep_config = {

        'name': f'get_ReadoutM_{measQ}',
        'index': f'st.index',
        'unit': {}
    }
    indexList = list(range(len(gateMapList)))
    sweep_setting = {
        'index': indexList,
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
    cons2 = (('st.index',), (lambda i: gateMapList[i]), 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def postSelect_ReadoutM(measQ, first_pre_width, first_width, first_gap, pre_width, width, gap, shots=10000, tags=None, setting=None, constrains=None):
    name = 'postSelect_ReadoutM'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    
    config['ADC_Meas'][currentProb]['para']['shots'] = shots
    qubits = config['ADC_Meas'][currentProb]['Multi_Readout']['Qubits']
    gateMapList = readoutM_gateMapList(qubits)
    pi_len = config[measQ]['gate']['U_gates']['pi_len']
    buff = config[measQ]['gate']['U_gates']['buff']

    config['ADC_Meas'][currentProb]['para']['shape'] = 'multi_rise'
    config['ADC_Meas'][currentProb]['para']['shape_kw'].update({'first_pre_width': first_pre_width})
    config['ADC_Meas'][currentProb]['para']['shape_kw'].update({'first_width': first_width})
    config['ADC_Meas'][currentProb]['para']['shape_kw'].update({'first_gap': first_gap})
    config['ADC_Meas'][currentProb]['para']['shape_kw']['pre_width'] = pre_width
    config['ADC_Meas'][currentProb]['para']['width'] = width
    config['ADC_Meas']['global']['timeSeq']['gapTime'] = gap
    config['ADC_Meas'][currentProb]['para']['triggerDelay'] -= (first_pre_width+first_width+first_gap + pi_len + buff+gap+50e-9)

    ad_time = pi_len + buff + first_pre_width + first_width + first_gap + pre_width + width + gap + 500e-9
    pointNum = ad_time * config['ADC_Meas'][currentProb]['para']['ADC_sRate']
    pointNum = (int(pointNum/20)+1)*20
    config['ADC_Meas'][currentProb]['para']['pointNum'] = pointNum

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': False,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},
        'index': 0
    }

    sweep_config = {

        'name': f'postSelect_ReadoutM',
        'index': f'st.index',
        'unit': {}
    }
    indexList = list(range(len(gateMapList)))
    sweep_setting = {
        'index': indexList,
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
    cons2 = (('st.index',), (lambda i: gateMapList[i]), 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment


def handle_ReadoutM(measQ, phase, factor, shots=10000, tags=None, setting=None, constrains=None):

    name = 'handle_ReadoutM'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config['ADC_Meas'][currentProb]['para']['shots'] = shots

    config['ADC_Meas'][currentProb]['para']['shape_kw'].update({'handle':{'En': 'OFF','phase': phase,'factor': factor}})

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': False,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['I']
        },
        'index': 0,
        'phase': phase,
        'factor': factor,
    }

    sweep_config = {

        'name': f'handle_ReadoutM',
        'index': f'st.index',
        'unit': {}
    }
    indexList = [0, 1]
    sweep_setting = {
        'index': indexList,
    }

    def func(index):
        return 'ON' if index == 1 else 'OFF'

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
    cons2 = (('st.index',), func, f'cfg.ADC_Meas.{currentProb}.para.shape_kw.handle.En')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment



def get_ReadoutM_gef(measQ, shots=10240, tags=None, setting=None, constrains=None):
    
    name = 'get_ReadoutM'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config['ADC_Meas'][currentProb]['para']['shots'] = shots
    qubits = config['ADC_Meas'][currentProb]['Multi_Readout']['Qubits']
    # gateMapList = readoutM_gateMapList(qubits)

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': False,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gef_map': {
            0: ['I'],
            1: ['X'],
            2: ['X','X_12'],
        },
        'gef_index':0,
        'index': 0

    }

    sweep_config = {

        'name': f'get_ReadoutM_{measQ}',
        'index': f'st.index',
        'unit': {}
    }
    

    sweep_setting = {
        'index': [0, 1, 2],

    }

    def func(gef_index, gef_map): 
        gm = {f'{measQ}':gef_map[gef_index],},
#        
        return gm[0]
    

    cons2 = (('st.gef_index','st.gef_map'), func, 'st.gateMap')
    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
  
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment