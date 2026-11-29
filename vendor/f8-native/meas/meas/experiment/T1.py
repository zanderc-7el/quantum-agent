import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def T1(measQ, timeList, tags=None, setting=None, constrains=None):
    name = 'T1'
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
            f'{measQ}': [],
        },
    }

    sweep_config = {
        'name': 'T1',
        'Time': f'cfg.{measQ}.gate.Exp_gates.time',
        'unit': {
            'Time': 's',
        },
    }
    sweep_setting = {
        'Time': timeList,
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'),
             (lambda v1, v2: v1-v2), f'cfg.{measQ}.para.drivLoFreq')
    # _cons=((f'cfg.{measQ}.para.drivFreq',f'cfg.{measQ}.para.drivCarryFreq'),(lambda v1,v2:v1-v2),
    #        f'cfg.{measQ}.para.drivLoFreq')

    def func(t):
        if t>2e-3:
            gm = {
                f'{measQ}': ['I'],
            }
        else:
            gm = {
                f'{measQ}': ['X', f'Blank_{t}'],
            }
        return gm
    cons2 = ((f'cfg.{measQ}.gate.Exp_gates.time',), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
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


# function T1_z() revised by Biying 20231114
def T1_z(measQ, timeList, amp, tags=None, setting=None, constrains=None):
    name = 'T1_z'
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
            f'{measQ}': [],
        },
    }

    sweep_config = {
        'name': 'T1_z',
        'Time': f'cfg.{measQ}.gate.Exp_gates.time',
        'unit': {
            'Time': 's',
        },
    }
    sweep_setting = {
        'Time': timeList,
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'),
             (lambda v1, v2: v1-v2), f'cfg.{measQ}.para.drivLoFreq')
    # _cons=((f'cfg.{measQ}.para.drivFreq',f'cfg.{measQ}.para.drivCarryFreq'),(lambda v1,v2:v1-v2),
    #        f'cfg.{measQ}.para.drivLoFreq')

    def func(t):
        gm = {
            f'{measQ}': ['X', f'Zpulse_{t}_{amp}'],
        }
        return gm
    cons2 = ((f'cfg.{measQ}.gate.Exp_gates.time',), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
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


# def T1_bytrig(measQ, timeList, tags=None, setting=None, constrains=None):
#     name = 'T1'
#     config = set_measQ(measQ)
#     chip_name = config['Chip']['name']
#     currentProb = config['ADC_Meas']['current_PROB']
#     line = config[measQ]['inst']['ADC_PROB']

#     setting_default = {
#         'readout_mode': 'IQ',
#         'preprocess_mode': 'original',
#         'shots_avg': True,
#         'singleShot_mode': None,
#         'populationConvert_mode': None,

#         'time': 0,
#         'gateMap': {
#             f'{measQ}': ['T1'],
#         },
#     }

#     sweep_config = {
#         'name': 'T1_bytrig',
#         'Time': 'st.time',
#         'unit': {
#             'Time': 's',
#         },
#     }
#     sweep_setting = {
#         'Time': timeList,
#     }

#     cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'),
#             (lambda v1, v2: v1-v2), f'cfg.{measQ}.para.drivLoFreq')
#     # _cons=((f'cfg.{measQ}.para.drivFreq',f'cfg.{measQ}.para.drivCarryFreq'),(lambda v1,v2:v1-v2),
#     #        f'cfg.{measQ}.para.drivLoFreq')
#     cons2 = (
#         ('st.time',),
#         (lambda v: v+45.2e-6),
#         f'cfg.ADC_Meas.{currentProb}.para.triggerDelay'
#     )

#     constrains_default = [*constrain_meas(config, 'cfg.'), cons, cons2]
#     tags_default = [f'*{measQ}@{line}@{chip_name}']

#     tags = update_default(tags_default, tags)
#     setting = update_default(setting_default, setting)
#     constrains = update_default(constrains_default, constrains)

#     experiment = dict(name=name,
#                       measQ=measQ,
#                       config=config,
#                       setting=setting,
#                       tags=tags,
#                       sweep_config=sweep_config,
#                       sweep_setting=sweep_setting,
#                       constrains=constrains)
#     return experiment
def T1_zamplist(measQ, timeList, amplist1, tags=None, setting=None, constrains=None):
    name = 'T1_zamplist'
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
            f'{measQ}': [],
        },
        'amp1': 0
    }
    sweep_config = {
        'name': 'T1_zamplist',
        'amp1': 'st.amp1',
        'Time': f'cfg.{measQ}.gate.Exp_gates.time',
        'unit': {
            'Time': 's',
        },
    }
    sweep_setting = {
        'amp1':amplist1,
        'Time': timeList,
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'),
             (lambda v1, v2: v1-v2), f'cfg.{measQ}.para.drivLoFreq')
    # _cons=((f'cfg.{measQ}.para.drivFreq',f'cfg.{measQ}.para.drivCarryFreq'),(lambda v1,v2:v1-v2),
    #        f'cfg.{measQ}.para.drivLoFreq')

    def func(t,amp1):
        gm = {
            f'{measQ}': ['X', f'Zpulse_{t}_{amp1}'],
        }
        return gm
    cons2 = ((f'cfg.{measQ}.gate.Exp_gates.time','st.amp1'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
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
def T1_zamp(measQ, time, amplist1, tags=None, setting=None, constrains=None):
    name = 'T1_zamp'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    # config[measQ]['gate']['Exp_gates']['time'] = time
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
            f'{measQ}': [],
        },
        'amp1': 0,
        'time': 0
    }
    sweep_config = {
        'name': 'T1_zamp',
        'amp1': 'st.amp1',
        'unit': {

        },
    }
    sweep_setting = {
        'amp1':amplist1,
        
    }

    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivCarryFreq'),
             (lambda v1, v2: v1-v2), f'cfg.{measQ}.para.drivLoFreq')
    # _cons=((f'cfg.{measQ}.para.drivFreq',f'cfg.{measQ}.para.drivCarryFreq'),(lambda v1,v2:v1-v2),
    #        f'cfg.{measQ}.para.drivLoFreq')

    def func(amp1):
        gm = {
            f'{measQ}': ['X', f'Zpulse_{time}_{amp1}'],
        }
        return gm
    cons2 = (('st.amp1',), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons1, cons2]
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
