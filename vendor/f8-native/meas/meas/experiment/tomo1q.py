import numpy as np
from QOS.Register import constrain_init, constrain_meas

import sys
import re

from copy import deepcopy

from ..utils import set_measQ, update_default

def QST1Q(measQ, tags=None, setting=None, constrains=None):
    name = 'QST1Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{measQ}': [],
        },
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'state_preparation': {
            f'{measQ}': ['X'],
        },
        'qst_index':0,
    }

    sweep_config = {
        'name': 'QST1Q',
        'qst_index':'st.qst_index',
        'state_preparation':'st.state_preparation',
        'unit': {}, }
    sweep_setting = {
        'qst_index': [0,1,2]
    }

    def func(state_preparation, qst_index, qst_map): 
        gm = deepcopy(state_preparation)
        gap = 'Blank_2e-9'
        gm[measQ].extend([gap, qst_map[qst_index]])
        return gm

    _cons = (('st.state_preparation','st.qst_index','st.qst_map'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons]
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

def QPT1Q(measQ, tags=None, setting=None, constrains=None):
    name = 'QPT1Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [],
        },

        'qpt_input': {
            0: 'I',
            1: 'X',
            2: 'Y/2',
            3: '-X/2'
        },

        'gate_operation': {
            f'{measQ}': ['X'],
        },

        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: '-X/2',
            4: '-Y/2',
            5: 'X',
        },
        'qst_index':0,
        'qpt_index':0
    }

    sweep_config = {
        'name': 'QPT1Q',
        'qst_index': 'st.qst_index',
        'qpt_index': 'st.qpt_index',
        'unit': {}, }
    sweep_setting = {
        'qpt_index': [0, 1, 2, 3],
        'qst_index': [0, 1, 2],
    }

    def func(qpt_index, gate_operation, qst_index, qpt_input, qst_map): 
        gm = deepcopy(gate_operation)
        gap = 'Blank_2e-9'
        gatelist = [qpt_input[qpt_index], gap, *gm[measQ], gap, qst_map[qst_index]]
        gateMap = {measQ: gatelist}
        return gateMap

    _cons = (('st.qpt_index', 'st.gate_operation', 'st.qst_index', 'st.qpt_input', 'st.qst_map'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons]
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

def convert_circuit_to_gatemap(file):
    strx0=r'Gxpi2'
    strx1=r'X/2'
    stry0=r'Gypi2'
    stry1=r'Y/2'
    stri0=r'{}'
    stri01=r'\[]'
    stri1=r'I,'

    separator = '@'

    gateMap = []
    with open(file, 'r') as f:
        for num, line in enumerate(f):
            ss = line.split(separator, 1)[0]
            ss= re.sub(stri01,stri1,ss)
            index0 = ss.find('^')
            if index0 != -1:
                num = int(ss[index0+1])
                index1 = ss.find('(')
                index2 = ss.find(')')
                repeatstr = ss[index1+1:index2]*num
                ss = ss[:index1] + repeatstr + ss[index0+2:]
            elif index0 ==-1:
                ss = ss.replace('(', "")
                ss = ss.replace(')', "")

            ss=re.sub(stri0,stri1,ss)
            ss=re.sub(strx0,strx1,ss)
            ss=re.sub(stry0,stry1,ss)
            tt = ss.split(":0")
            result = []
            for part in tt:
                result.extend(part.split(','))
            gm = list(filter(None, result))
            gateMap.append(gm)
    del gateMap[0]
    return gateMap
def GST1Q(measQ, file, tags=None, setting=None, constrains=None):
    name = 'GST1Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    gatemaplist = convert_circuit_to_gatemap(file)

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{measQ}': [],
        },
        'gst_index':0,
        'gst_map':gatemaplist,
    }

    sweep_config = {
        'name': 'GST1Q',
        'gst_index':'st.gst_index',
        'unit': {}, }
    sweep_setting = {
        'gst_index': range(len(gatemaplist))
    }

    def func(gst_index, gatemaplist): 
        gm = {f'{measQ}': gatemaplist[gst_index]}
        return gm

    _cons = (('st.gst_index','st.gst_map'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons]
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

