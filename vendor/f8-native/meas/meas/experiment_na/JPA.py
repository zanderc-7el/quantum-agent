import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def JPA_S21(measQ, drivLoPower=0, drivLoFreq=14e9, fluxValue=0,
            tags=None, setting=None, constrains=None):
    name = 'JPA_S21'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['drivLoPower'] = drivLoPower
    config[measQ]['para']['drivLoFreq'] = drivLoFreq
    config[measQ]['para']['fluxValue'] = fluxValue

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': None,
        'Power': None,
        'freq_center': None,
        'freq_span': None,
        'sweep_points': 10001,
        'bandwith': 1000,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': False,
        'single_point_background': 0,
    }

    pump = setting['drivOutput']
    sweep_config = {
        'name': f'JPA_S21_Pump_{pump}',
    }
    sweep_setting = {}

    constrains_default = [*constrain_meas(config, 'cfg.')]
    tags_default = [f'*{measQ}@{line}@{chip_name}', f'*Pump {pump}']
    if pump == 'ON':
        tags_default.extend([f"*center@{setting['freq_center']/1e9}GHz",
                             f'*drivepower@{drivLoPower}dBm'
                             f'*drivefreq@{drivLoFreq/1e9}GHz',
                             f'*flux@{fluxValue}V'])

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


def JPA_S21_Flux(measQ, fluxList, drivLoPower=-30, drivLoFreq=12e9, tags=None, setting=None, constrains=None):
    name = 'JPA_S21_Flux'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['drivLoPower'] = drivLoPower
    config[measQ]['para']['drivLoFreq'] = drivLoFreq

    freq_center = 6e9
    freq_span = 6e9

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 6001,
        'bandwith': 1000,
        'format': 'Phase',  # 可以选择Mlog或Phase来看flux对JPA的调制
        'formated': True,  # True返回trace
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'JPA_S21_Flux',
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


def JPA_Flux_Drive(measQ, fluxList, drivList,
                   drivLoPower=-10, tags=None, setting=None, constrains=None):
    name = 'JPA_Flux_Drive'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['drivLoPower'] = drivLoPower

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': None,
        'freq_span': 5,
        'sweep_points': 5,
        'bandwith': 20,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': True,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': f'JPA_Flux_Drive',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'Drive': f'cfg.{measQ}.para.drivLoFreq',
        'unit': {
            'Flux': 'a.u.',
            'Drive': 'Hz',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'Drive': drivList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
    tags_default = [f'*{measQ}@{line}@{chip_name}',
                    f"*center@{setting['freq_center']/1e9}GHz",
                    f'*drivepower@{drivLoPower}dBm']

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


def JPA_Flux_Power(measQ, fluxList, powerList,
                   drivLoFreq=14e9, tags=None, setting=None, constrains=None):
    name = 'JPA_Flux_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['drivLoFreq'] = drivLoFreq

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': None,
        'freq_span': 5,
        'freq_span': 5,
        'sweep_points': 5,
        'bandwith': 20,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': True,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': f'JPA_Flux_Power',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'Power': f'cfg.{measQ}.para.drivLoPower',
        'unit': {
            'Flux': 'V',
            'Power': 'dBm',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'Power': powerList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
    tags_default = [f'*{measQ}@{line}@{chip_name}',
                    f"*center@{setting['freq_center']/1e9}GHz",
                    f'*drive@{drivLoFreq/1e9}GHz']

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


def JPA_Power_Drive(measQ, powerList, drivList,
                    fluxValue=0, tags=None, setting=None, constrains=None):
    name = 'JPA_Power_Drive'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['fluxValue'] = fluxValue

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': None,
        'freq_span': 5,
        'sweep_points': 5,
        'bandwith': 20,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': True,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': f'JPA_Power_Drive',
        'Power': f'cfg.{measQ}.para.drivLoPower',
        'Drive': f'cfg.{measQ}.para.drivLoFreq',
        'unit': {
            'Power': 'dBm',
            'Drive': 'Hz',
        }
    }
    sweep_setting = {
        'Power': powerList,
        'Drive': drivList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
    tags_default = [f'*{measQ}@{line}@{chip_name}',
                    f"*center@{setting['freq_center']/1e9}GHz",
                    f'*flux@{fluxValue}V']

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



def JPA_S21_Power(measQ, powerList, fluxValue=0, drivLoFreq=14e9, tags=None, setting=None, constrains=None):
    name = 'JPA_S21_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    freq_center = 6e9
    freq_span = 6e9

    config[measQ]['para']['drivLoFreq'] = drivLoFreq
    config[measQ]['para']['fluxValue'] = fluxValue

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'ON',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 6001,
        'bandwith': 1000,
        'format': 'Mlog',  # 可以选择Mlog或Phase来看flux对JPA的调制
        'formated': True,  # True返回trace
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'JPA_S21_Power',
        'Power': f'cfg.{measQ}.para.drivLoPower',
        'unit': {
            'Power': 'dBm',
        }
    }

    sweep_setting = {
        'Power': powerList
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]

    tags_default = [f'*{measQ}@{line}@{chip_name}',
                    f"*center@{setting['freq_center']/1e9}GHz",
                    f'*drivefreq@{drivLoFreq/1e9}GHz',
                    f'*flux@{fluxValue}V']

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

def JPA_S21_Flux_Power(measQ, fluxList, powerList, drivLoFreq=12e9, tags=None, setting=None, constrains=None):
    name = 'JPA_S21_Flux_Power'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    config[measQ]['para']['drivLoFreq'] = drivLoFreq

    freq_center = 6e9
    freq_span = 6e9

    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': None,
        'freq_center': freq_center,
        'freq_span': freq_span,
        'sweep_points': 6001,
        'bandwith': 1000,
        'format': 'Phase',  # 可以选择Mlog或Phase来看flux对JPA的调制
        'formated': True,  # True返回trace
        'single_point_get': False,
        'single_point_background': 0,
    }

    sweep_config = {
        'name': 'JPA_S21_Flux_Power',
        'Flux': f'cfg.{measQ}.para.fluxValue',
        'Power': f'cfg.{measQ}.para.drivLoPower',
        'unit': {
            'Flux': 'a.u.',
            'Power': 'dBm',
        }
    }
    sweep_setting = {
        'Flux': fluxList,
        'Power': powerList,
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
