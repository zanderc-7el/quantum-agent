import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def S21(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'S21'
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
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    probLoFreqList = np.linspace(-span/2, span/2, point) + \
        config['ADC_Meas'][currentProb]['para']['probLoFreq']

    sweep_config = {
        'name': f'S21{measQ}',
        'probLoFreq': f'cfg.ADC_Meas.{currentProb}.para.probLoFreq',
        'unit': {
            'probLoFreq': 'Hz',
        }
    }
    sweep_setting = {
        'probLoFreq': probLoFreqList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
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


def S21_dds(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'S21'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    sweep_config = {
        'name': f'S21{measQ}',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'unit': {
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'probFreq': probFreqList,
    }

    cons = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
            (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.probCarryFreq')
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


def S21_ge(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'S21_ge'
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
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
        'ge': 0
    }

    probLoFreqList = np.linspace(-span/2, span/2, point) + \
        config['ADC_Meas'][currentProb]['para']['probLoFreq']

    sweep_config = {
        'name': f'S21_ge{measQ}',
        'probLoFreq': f'cfg.ADC_Meas.{currentProb}.para.probLoFreq',
        'ge': 'st.ge',
        'unit': {
            'probLoFreq': 'Hz',
        }
    }
    sweep_setting = {
        'ge': [0, 1],
        'probLoFreq': probLoFreqList,

    }

    cons = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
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

def S21_ge_repeat(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'S21_ge'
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
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
        'ge': 0
    }

    probLoFreqList = np.linspace(-span/2, span/2, point) + \
        config['ADC_Meas'][currentProb]['para']['probLoFreq']

    sweep_config = {
        'name': f'S21_ge{measQ}',
        'probLoFreq': f'cfg.ADC_Meas.{currentProb}.para.probLoFreq',
        'ge': 'st.ge',
        'unit': {
            'probLoFreq': 'Hz',
        }
    }
    sweep_setting = {
        'ge': [0, 0, 0, 0, 0, 1, 1, 1, 1, 1],
        'probLoFreq': probLoFreqList,

    }

    cons = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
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

def S21_dds_ge(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'S21'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'ge': 0,
        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    sweep_config = {
        'name': f'S21{measQ}',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'ge': 'st.ge',
        'unit': {
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'ge': [0, 1],
        'probFreq': probFreqList,
    }

    cons0 = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
    cons1 = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
             (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.probCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons0, cons1]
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


def S21_Flux(measQ, span, point, fluxList, tags=None, setting=None, constrains=None):
    name = 'S21_Flux'
    config = set_measQ(measQ)
    currentProb = config['ADC_Meas']['current_PROB']
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    probLoFreqList = np.linspace(-span/2, span/2, point) + \
        config['ADC_Meas'][currentProb]['para']['probLoFreq']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    sweep_config = {
        'name': 'S21_Flux',
        'probLoFreq': f'cfg.ADC_Meas.{currentProb}.para.probLoFreq',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'unit': {
            'Flux': 'a.u.',
            'probLoFreq': 'Hz',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'probLoFreq': probLoFreqList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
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

def S21_dds_Flux(measQ, span, point, fluxList, tags=None, setting=None, constrains=None):
    name = 'S21_Flux'
    config = set_measQ(measQ)
    currentProb = config['ADC_Meas']['current_PROB']
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    sweep_config = {
        'name': 'S21_Flux',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'unit': {
            'Flux': 'a.u.',
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'probFreq': probFreqList,
    }

    cons = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
            (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.probCarryFreq')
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


def S21_Power(measQ, span, point, powerList, tags=None, setting=None, constrains=None):
    name = 'S21_Power'
    config = set_measQ(measQ)
    currentProb = config['ADC_Meas']['current_PROB']
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    probLoFreqList = np.linspace(-span/2, span/2, point) + \
        config['ADC_Meas'][currentProb]['para']['probLoFreq']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    sweep_config = {
        'name': 'S21_Power',
        'probLoFreq': f'cfg.ADC_Meas.{currentProb}.para.probLoFreq',
        'Power': f'cfg.ADC_Meas.{currentProb}.para.probLoPower',
        'unit': {
            'Power': 'dBm',
            'probLoFreq': 'Hz',
        }
    }
    sweep_setting = {
        'Power': powerList,
        'probLoFreq': probLoFreqList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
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

def S21_dds_Power(measQ, span, point, powerList, tags=None, setting=None, constrains=None):
    name = 'S21_Power'
    config = set_measQ(measQ)
    currentProb = config['ADC_Meas']['current_PROB']
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    sweep_config = {
        'name': 'S21_Power',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'Power': f'cfg.{measQ}.para.probCarryScale',
        'unit': {
            'Power': 'a.u.',
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'Power': powerList,
        'probFreq': probFreqList,
    }

    cons = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
            (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.probCarryFreq')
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

def S21_dds_ge_Power(measQ, powerList, tags=None, setting=None, constrains=None):
    name = 'S21_ge_power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'ge': 0,
        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }


    sweep_config = {
        'name': f'S21_ge_power{measQ}',
        'Power': f'cfg.{measQ}.para.probCarryScale',
        'ge': 'st.ge',
        'unit': {
            'Power': 'a.u.',
        }
    }
    sweep_setting = {
        'Power': powerList,
        'ge': [0, 1],
        
    }

    cons0 = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
    cons1 = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
             (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.probCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons0, cons1]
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


def S21_dds_MW_freq(measQ, span, point, freqList, tags=None, setting=None, constrains=None):
    name = 'S21_dds_MW_freq'
    config = set_measQ(measQ)
    currentProb = config['ADC_Meas']['current_PROB']
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': 'S21_dds_MW_freq',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'Freq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'Freq': 'Hz',
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'Freq': freqList,
        'probFreq': probFreqList,
    }

    cons0 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
    cons1 = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
            (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.probCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons0, cons1]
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

def SNR_probCarryScale(measQ, start, end, point, tags=None, setting=None, constrains=None):
    name = 'SNR_probCarryScale'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': False,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'ge': 0,
        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }
    
    # 改
    probCarryScaleList = np.linspace(start, end, point) 


    sweep_config = {
        'name': f'SNR_probCarryScale{measQ}',
        'probCarryScale': f'cfg.{measQ}.para.probCarryScale',
        'ge': 'st.ge',
        'unit': {
            'probCarryScale': 'scale',
        }
    }
    sweep_setting = {
        'ge': [0, 1],
        'probCarryScale': probCarryScaleList,

    }

    cons0 = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
    cons1 = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
             (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.probCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons0, cons1]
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

def SNR_Freq(measQ, span, point, tags=None, setting=None, constrains=None):
    name = 'SNR_Freq'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': False,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'ge': 0,
        'gateMap': {
            f'{measQ}': ['Blank_1e-6'],
        },
    }

    probFreqList = np.linspace(-span/2, span/2, point) + \
        config[measQ]['para']['probFreq']

    sweep_config = {
        'name': f'SNR_Freq{measQ}',
        'probFreq': f'cfg.{measQ}.para.probFreq',
        'ge': 'st.ge',
        'unit': {
            'probFreq': 'Hz',
        }
    }
    sweep_setting = {
        'ge': [0, 1],
        'probFreq': probFreqList,
    }

    cons0 = (('st.ge',), (lambda n: ['X']*n), f'st.gateMap.{measQ}')
    cons1 = ((f'cfg.{measQ}.para.probFreq', f'cfg.{measQ}.para.probLoFreq'),
             (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.probCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons0, cons1]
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