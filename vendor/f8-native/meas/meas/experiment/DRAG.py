import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default
import functools
from Meas import ADC2
from QOS.Frame import optimize_experiment


def DRAG(measQ, scaleList, tags=None, setting=None, constrains=None):
    name = 'DRAG'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['use_drag'] = True

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [],
        },

        'index': 0
    }

    sweep_config = {
        'name': 'DRAG',
        'index': 'st.index',
        'Xscale': f'cfg.{measQ}.gate.U_gates.lambda1',
        'unit': {'Xscale': 'a.u.', },
    }
    sweep_setting = {
        'index': [0, 1],
        'Xscale': scaleList
    }

    def func1(index):
        gatelist = [['DRAG_1'], ['DRAG_2']]
        return {f'{measQ}': gatelist[index], }
    cons = (('st.index',), func1, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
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


def DRAG_OPT(measQ, tags=None, setting=None, constrains=None):
    name = 'DRAG_OPT'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['use_drag'] = True

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [],
        },

        'index': 0
    }
    gatelist = [['X/2', 'I'],
                ['Y/2', 'I'],
                ['X/2', 'Y/2'],
                ['Y/2', 'X/2'],
                ['X/2', 'Y'],
                ['Y/2', 'X'],
                ['X', 'Y/2'],
                ['Y', 'X/2'],
                ['X/2', 'X'],
                ['X', 'X/2'],
                ['Y/2', 'Y'],
                ['Y', 'Y/2']]

    sweep_config = {
        'name': '_OPT',
        'index': 'st.index',
        'unit': {},
    }
    repeat = 5
    sweep_setting = {
        'index': list(range(len(gatelist)*repeat)),
    }

    def func1(index):
        return {f'{measQ}': gatelist[index//repeat], }
    cons1 = (('st.index',), func1, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1]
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
