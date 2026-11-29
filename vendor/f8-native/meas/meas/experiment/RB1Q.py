import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default
from QOS.Gate.utils.clifford_RB import indexlist_clifford_singlequbit, rb_numlist, rb_gateidx


def RB(measQ, gate_num, repeats=20, tags=None, setting=None, constrains=None):
    name = 'RB'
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

        'gate_num': 1,
        'repeat_index': 0
    }

    sweep_config = {
        'name': 'RB1Q_Randomized',
        'gate_num': 'st.gate_num',
        'repeat_index': 'st.repeat_index',

        'unit': {}, }
    sweep_setting = {
        'repeat_index': list(range(repeats)),
        # 'gate_num': [1, 2, 4, 6, 8, 10, 13, 16, 20, 25, 30, 35, 40, 50, 70, 90, 110, 140, 180, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800],
        'gate_num': gate_num,
    }

    def func(gn, ridx): return {measQ: rb_gateidx(gn, group=None)}
    _cons = (('st.gate_num', 'st.repeat_index'), func, 'st.gateMap')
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

def RB_interleaved(measQ, interleaved, gate_num, repeats=20, tags=None, setting=None, constrains=None):
    name = 'RB_interleaved'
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

        'gate_num': 1,
        'repeat_index': 0,
        'interleaved':interleaved,
    }

    sweep_config = {
        'name': 'RB1Q_Randomized_interleaved',
        'gate_num': 'st.gate_num',
        'repeat_index': 'st.repeat_index',

        'unit': {}, }
    sweep_setting = {
        'repeat_index': list(range(repeats)),
        # 'gate_num': [1, 2, 4, 6, 8, 10, 13, 16, 20, 25, 30, 35, 40, 50, 70, 90, 110, 140, 180, 200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800],
        'gate_num': gate_num,
    }

    def func(gn, interleaved, ridx): return {measQ: rb_gateidx(gn, interleaved=interleaved, group=None)}
    _cons = (('st.gate_num', 'st.interleaved', 'st.repeat_index'), func, 'st.gateMap')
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