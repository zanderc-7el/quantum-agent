import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def TimeRabi(measQ, timeList, tags=None, setting=None, constrains=None):
    name = 'TimeRabi'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'TimeRabi{measQ}',
        'time': f'cfg.{measQ}.gate.U_gates.pi_len',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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

def TimeRabi_Freq(measQ, freqList, timeList, tags=None, setting=None, constrains=None):
    name = 'TimeRabi_Freq'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'TimeRabi_Freq{measQ}',
        'time': f'cfg.{measQ}.gate.U_gates.pi_len',
        'Frequency': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'time': 's',
            'Frequency':'Hz'
        }
    }
    sweep_setting = {
        'Frequency':freqList,
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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

def TimeRabi_Power(measQ, powerList, timeList, tags=None, setting=None, constrains=None):
    name = 'TimeRabi_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'TimeRabi_Power',
        'time': f'cfg.{measQ}.gate.U_gates.pi_len',
        'Power_Scale': f'cfg.{measQ}.gate.U_gates.pi_amp',
        'unit': {
            'time': 's',
            'Power_Scale':'a.u.'
        }
    }
    sweep_setting = {
        'Power_Scale':powerList,
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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

def TimeRabi_DriveFreq(measQ, timeList,drivefreqs, tags=None, setting=None, constrains=None):
    name = 'TimeRabi'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'TimeRabi{measQ}',
        'drivFreq':f'cfg.{measQ}.para.drivFreq',
        'time': f'cfg.{measQ}.gate.U_gates.pi_len',
        'unit': {
            'time': 's',
            'drivFreq': 'Hz',
        }
    }
    sweep_setting = {
        'drivFreq':drivefreqs,
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivLoFreq')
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

def TimeRabi_Freq(measQ, freqList, timeList, tags=None, setting=None, constrains=None):
    name = 'TimeRabi_Freq'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'TimeRabi_Freq{measQ}',
        'time': f'cfg.{measQ}.gate.U_gates.pi_len',
        'Frequency': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'time': 's',
            'Frequency':'Hz'
        }
    }
    sweep_setting = {
        'Frequency':freqList,
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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


def PowerRabi(measQ, scaleList, tags=None, setting=None, constrains=None):
    name = 'PowerRabi'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        #     'shots_avg':False,
        'singleShot_mode': None,
        #     'singleShot_mode':'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'PowerRabi{measQ}',
        'Scale': f'cfg.{measQ}.gate.U_gates.pi_amp',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'Scale': scaleList,
    }

    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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


def PowerRabi_n(measQ, N, point, tags=None, setting=None, constrains=None):
    name = 'PowerRabi_n'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        #     'shots_avg':False,
        'singleShot_mode': None,
        #     'singleShot_mode':'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X']*N,
        },
    }

    sweep_config = {
        'name': f'PowerRabi{measQ}',
        'Scale': f'cfg.{measQ}.gate.U_gates.pi_amp',
        'unit': {
            'time': 's',
        }
    }

    v = config[measQ]['gate']['U_gates']['pi_amp']
    scaleList = np.unique(
        (np.linspace(-v/N*1.2, v/N*1.2, point)+v).clip(-2, 2))
    sweep_setting = {
        'Scale': scaleList,
    }

    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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
