import numpy as np
from QOS.Register import constrain_init, constrain_meas
import QOS.Gate.wavedata as WD
from QOS.Gate.ctrlseq import CtrlSequence

from ..utils import set_measQ, update_default
from QOS.Gate.GateIndex_cache import customGate

try:
    from QOS.Tools.waveform import step
except:
    pass


def iSWAP(amp, during, buff=10e-9, delay=0, edge=4e-9, sRate=2e9, **kw):
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    width = during+buff
    pulse = ((step(edge) <<
              (during / 2)) - (step(edge) >>
                               (during / 2))) >> (width / 2 + delay)
    xy_wd = WD.Blank(width, sRate=sRate_xy)
    z_wd = WD.Wavedata.init(amp * pulse, domain=(0, width), sRate=sRate_z)
    cSeq = CtrlSequence(xy_wd, z_wd)
    return cSeq


customGate('iSWAP', iSWAP)


def iSWAP(measQ, ampList, timeList, tags=None, setting=None, constrains=None):
    name = 'iSWAP'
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
            f'{measQ}': ['X', 'iSWAP'],
        },
    }

    sweep_config = {
        'name': f'iSWAP',
        'time': f'cfg.{measQ}.gate.iSWAP.during',
        'amp': f'cfg.{measQ}.gate.iSWAP.amp',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'amp': ampList,
        'time': timeList,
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

def iSWAP_Amp(measQ, ampList, time, tags=None, setting=None, constrains=None):
    name = 'iSWAP_Amp'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['iSWAP']['during'] = time

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X', 'iSWAP'],
        },
    }

    sweep_config = {
        'name': f'iSWAP_Amp',
        'amp': f'cfg.{measQ}.gate.iSWAP.amp',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'amp': ampList,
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

def iSWAP_During(measQ, amp, timeList, tags=None, setting=None, constrains=None):
    name = 'iSWAP_During'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[measQ]['gate']['iSWAP']['amp'] = amp

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': ['X', 'iSWAP'],
        },
    }

    sweep_config = {
        'name': f'iSWAP_During',
        'time': f'cfg.{measQ}.gate.iSWAP.during',
        # 'amp': f'cfg.{measQ}.gate.iSWAP.amp',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        # 'amp': ampList,
        'time': timeList,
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