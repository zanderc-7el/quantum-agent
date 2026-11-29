import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def S21(measQ, tags=None, setting=None, constrains=None, name='S21'):
    name = name # 兼容S11/S12/S22等情况
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    freq_center = config[measQ]['para']['probFreq']
    freq_span = 10e6
    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 10001,
        'bandwith': 1000,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': name,
    }
    sweep_setting = {}

    tags_default = [f'*{measQ}@{line}@{chip_name}',
                    f"*Power@{setting['Power']}", ]
    constrains_default = [*constrain_meas(config, 'cfg.')]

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


def S21_Power(measQ, powerList, tags=None, setting=None, constrains=None):
    name = 'S21_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    F_cav_dispersive = config[measQ]['para']['F_cav_dispersive']
    F_cav_bare = config[measQ]['para']['F_cav_bare']

    freq_center = (F_cav_dispersive + F_cav_bare)/2
    freq_span = round(abs(F_cav_dispersive - F_cav_bare)/1e6*2, 0)*1e6+3e6

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': 0,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 1001,
        'bandwith': 1000,
        'format': 'Mlog',  # 可以选择Mlog或Phase来看flux对JPA的调制
        'formated': True,  # True返回trace
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'S21_Power',
        'Power': f'st.Power',
        'unit': {
            'Power': 'dBm',
        }
    }
    sweep_setting = {'Power': powerList}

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


def S21_Flux(measQ, fluxList, tags=None, setting=None, constrains=None):
    name = 'S21_Flux'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    freq_center = config[measQ]['para']['F_cav_dispersive']
    freq_span = 5e6

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 1001,
        'bandwith': 1000,
        'format': 'Mlog',  # 可以选择Mlog或Phase来看flux对JPA的调制
        'formated': True,  # True返回trace
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'S21_Flux',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'unit': {
            'Flux': 'a.u.',
        }
    }
    sweep_setting = {'Flux': fluxList}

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

def S21_Drive_Power(measQ, drivList, tags=None, setting=None, constrains=None):
    name = 'Spectrum'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['para']['drivLoFreq'] = config[measQ]['para']['drivFreq']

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
        'drivePower': f'cfg.{measQ}.para.drivLoPower',
        'unit': {
            'Drive': 'dBm',
        }
    }
    sweep_setting = {'drivePower': drivList}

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
