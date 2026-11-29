import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def Spectrum(measQ, drivList, drivLoPower=0, tags=None, setting=None, constrains=None):
    name = 'Spectrum'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['para']['drivLoPower'] = drivLoPower

    freq_center = config[measQ]['para']['probFreq']
    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': freq_center, 
        'freq_span': 4e6,
        'sweep_points': 201,
        'bandwith': 1000,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': f'Spectrum',
        'Drive': f'cfg.{measQ}.para.drivLoFreq',
        'unit': {
            'Drive': 'Hz',
        }
    }
    sweep_setting = {'Drive': drivList}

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


def Spectrum2D(measQ, fluxList, drivList,
               drivLoPower=0, cavfreqfunc=None, tags=None, setting=None, constrains=None):
    name = 'Spectrum2D'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['para']['drivLoPower'] = drivLoPower

    freq_center = config[measQ]['para']['probFreq']
    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': 5,
        'sweep_points': 5,
        'bandwith': 20,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': True,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'Spectrum2D',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'Drive': f'cfg.{measQ}.para.drivLoFreq',
        'unit': {
            'Flux': 'V',
            'Drive': 'Hz',
        },
    }
    sweep_setting = {
        'Flux': fluxList,
        'Drive': drivList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
    if cavfreqfunc:
        naFreqSet = ((f'cfg.{measQ}.para.fluxValue',),
                     cavfreqfunc,
                     f'st.freq_center')
        constrains_default.append(naFreqSet)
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
