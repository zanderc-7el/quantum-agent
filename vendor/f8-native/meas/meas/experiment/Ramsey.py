import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def Ramsey(measQ, timeList, rotation, tags=None, setting=None, constrains=None):
    name = 'Ramsey'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Ramsey'],
        },
    }

    sweep_config = {
        'name': f'Ramsey{measQ}',
        'time': f'cfg.{measQ}.gate.Exp_gates.time',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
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

# Ramsey_z revised by Biying 20231023
def Ramsey_z(measQ, timeList, rotation, amp, tags=None, setting=None, constrains=None):
    name = 'Ramsey_z'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'during': 0,
        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    def func(during):
        gateMap = {f'{measQ}': ['X/2', 'Blank_2e-9', f'Zpulse_{during}_{amp}',
                                'Blank_2e-9', f'Rz_{2*np.pi*during*rotation}', 'Blank_2e-9', 'X/2'], }
        return gateMap

    sweep_config = {
        'name': f'Ramsey_z{measQ}',

        'time': 'st.during',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'time': timeList,
    }

    _cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
              f'cfg.{measQ}.para.drivLoFreq')
    _cons2 = (('st.during',), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons1, _cons2]
    # constrains_default = [*constrain_meas(config, 'cfg.'), _cons]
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


def Ramsey_rotation(measQ, timeList, rotationList, tags=None, setting=None, constrains=None):
    name = 'Ramsey_rotation'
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
            f'{measQ}': ['Ramsey'],
        },
    }

    sweep_config = {
        'name': f'Ramsey_rotation{measQ}',
        'time': f'cfg.{measQ}.gate.Exp_gates.time',
        'rotation': f'cfg.{measQ}.gate.Exp_gates.rotation',
        'unit': {
            'time': 's',
            'rotation': 'Hz'
        }
    }
    sweep_setting = {
        'rotation': rotationList,
        'time': timeList,
    }

    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivLoFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons]
    constrains.extend(constrains_default)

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


def Echo(measQ, timeList, rotation, tags=None, setting=None, constrains=None):
    name = 'Echo'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Echo'],
        },
    }

    sweep_config = {
        'name': f'Echo{measQ}',
        'time': f'cfg.{measQ}.gate.Exp_gates.time',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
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

# function Echo_z added by Biying Wang 20231114
def Echo_z(measQ, timeList, rotation, amp, tags=None, setting=None, constrains=None):
    name = 'Echo_z'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'during': 0,
        'gateMap': {
            f'{measQ}': ['Echo'],
        },
    }

    def func(during):
        gateMap = {f'{measQ}': ['X/2', 'Blank_2e-9', f'Zpulse_{during/2}_{amp}', 'Blank_2e-9', 'Y',
                                'Blank_2e-9', f'Zpulse_{during/2}_{amp}', f'Rz_{2*np.pi*during*rotation}', 'Blank_2e-9', 'X/2'], }
        return gateMap

    sweep_config = {
        'name': f'Echo_z{measQ}',
        'time': 'st.during',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'time': timeList,
    }

    _cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
              f'cfg.{measQ}.para.drivLoFreq')
    _cons2 = (('st.during',), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons1, _cons2]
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


def CPMG(measQ, timeList, rotation, N=1, tags=None, setting=None, constrains=None):
    name = f'CPMG_{N}'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [],
        },

        'time': 0,
        'N': N
    }

    sweep_config = {
        'name': f'CPMG_{N}',
        # 'Time': f'cfg.{measQ}.gate.Exp_gates.time',
        'Time': f'st.time',
        'N': 'st.N',
        'unit': {
            'Time': 's',
        },
    }
    sweep_setting = {
        'Time': timeList,
    }

    def func(time, N):
        if N > 0:
            tau = time/N/2
            glst = ['X/2']+[f'Blank_{tau}', 'Y',f'Blank_{tau}']*N+['X/2']
        else:
            glst = ['X/2', f'Blank_{time}', 'X/2']
        return {f'{measQ}': glst}
    cons = (('st.time', 'st.N'), func, 'st.gateMap')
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
def CPMG_rotation(measQ, timeList, rotation, N=1, tags=None, setting=None, constrains=None):
    name = f'CPMG_{N}'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['Exp_gates']['rotation'] = rotation

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [],
        },

        'time': 0,
        'N': N
    }

    sweep_config = {
        'name': f'CPMG_{N}',
        # 'Time': f'cfg.{measQ}.gate.Exp_gates.time',
        'Time': f'st.time',
        'N': 'st.N',
        'unit': {
            'Time': 's',
        },
    }
    sweep_setting = {
        'Time': timeList,
    }

    def func(time, N):
        if N > 0:
            tau = time/N/2
            glst = ['X/2']+[f'Blank_{tau}', 'Y', f'Rz_{2*np.pi*time*rotation}',f'Blank_{tau}']*N+['X/2']
        else:
            glst = ['X/2', f'Blank_{time}',f'Rz_{2*np.pi*time*rotation}', 'X/2']
        return {f'{measQ}': glst}
    cons = (('st.time', 'st.N'), func, 'st.gateMap')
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