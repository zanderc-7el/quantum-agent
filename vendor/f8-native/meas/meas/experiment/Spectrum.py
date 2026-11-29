import numpy as np
from QOS.Register import constrain_init, constrain_meas
from QOS.Tools import Fit

from ..utils import set_measQ, update_default


def Spectrum(measQ, drivFreqList, tags=None, setting=None, constrains=None):
    name = 'Spectrum'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = 10e-6
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.9
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
        }
    }
    sweep_setting = {
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivLoFreq')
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


def Spectrum_dds(measQ, drivFreqList, pi_len=10e-6, pi_amp=0.2,  zamp=0, offset=0, tags=None, setting=None, constrains=None):
    name = 'Spectrum'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    config[measQ]['gate']['U_gates']['z_amp'] =  zamp # Z amp
    config[measQ]['para']['fluxValue'] = config[measQ]['para']['fluxValue'] + offset # Flux Offset


    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
        }
    }
    sweep_setting = {
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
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


def fixed_f01(measQ, fluxList, tags=None, setting=None, constrains=None):
    name = 'fixed_f01'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = 20e-9
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.4
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'fixed_f01',
        'Flux': f'cfg.{measQ}.gate.U_gates.z_amp',
        'unit': {
            'Flux': 'V',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivLoFreq')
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


def Spectrum_Power(measQ, powerList, drivFreqList, tags=None, setting=None, constrains=None):
    name = 'Spectrum_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = 10e-6
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.9
    # config[measQ]['para']['drivLoPower'] = 0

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
        'name': f'Spectrum_Power',
        'Power': f'cfg.{measQ}.para.drivLoPower',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Power': 'dBm',
        }
    }
    sweep_setting = {
        'Power': powerList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivLoFreq')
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


def Spectrum_Flux(measQ, fluxList, drivFreqList, tags=None, setting=None, constrains=None):
    name = 'Spectrum_Flux'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = 10e-6
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.9
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum_Flux',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Power': 'dBm',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivLoFreq')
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


def Spectrum2D(measQ, fluxList, drivFreqList, tags=None, setting=None, constrains=None):
    name = 'Spectrum2D'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = 10e-6
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.9
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum2D',
        'Flux': f'cfg.{measQ}.gate.U_gates.z_amp',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Power': 'dBm',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivLoFreq')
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

def Spectrum2D_dds(measQ, fluxList, drivFreqList, pi_len=5e-6, pi_amp=0.05, tags=None, setting=None, constrains=None):
    name = 'Spectrum2D_dds'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum2D_dds',
        'Flux': f'cfg.{measQ}.gate.U_gates.z_amp',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Flux': 'a.u.',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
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

def Spectrum_Power_dds(measQ, powerList, drivFreqList, pi_len=10e-6, tags=None, setting=None, constrains=None):
    name = 'Spectrum_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = 0.3
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum_Power',
        'Power_Scale': f'cfg.{measQ}.gate.U_gates.pi_amp',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Power_Scale': 'a.u.',
        }
    }
    sweep_setting = {
        'Power_Scale': powerList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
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

def Spectrum_dds_MW(measQ, drivFreqList, pi_len=10e-6, pi_amp=0.2, tags=None, setting=None, constrains=None):
    name = 'Spectrum'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'Spectrum',
        'drivFreq': f'cfg.{measQ}.para.drivLoFreq',
        'unit': {
            'drivFreq': 'Hz',
        }
    }
    sweep_setting = {
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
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

def Spectrum2D_dds_zoffset(measQ, fluxList, drivFreqList, pi_len=5e-6, pi_amp=0.05, tags=None, setting=None, constrains=None, fitdict=None, readfq_offset=0):
    name = 'Spectrum2D_dds_zoffset'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    # config[measQ]['para']['drivLoPower'] = 0

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },
    }

    sweep_config = {
        'name': f'Spectrum2D_dds_zoffset',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'drivFreq': f'cfg.{measQ}.para.drivFreq',
        'unit': {
            'drivFreq': 'Hz',
            'Flux': 'a.u.',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'drivFreq': drivFreqList,
    }

    cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
    
    if any(fitdict):
        def exc_func(fluxValue):
            return Fit.function.F_cav(fluxValue,**fitdict) + readfq_offset
        
        cons_2 = ((f'cfg.{measQ}.para.fluxValue',), exc_func,
                    f'cfg.{measQ}.para.probFreq')
        cons_3 = ((f'cfg.{measQ}.para.fluxValue',), exc_func,
                    f'cfg.{measQ}.para.probCarryFreq')
        constrains_default = [*constrain_meas(config, 'cfg.'), cons, cons_2, cons_3]
    else:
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