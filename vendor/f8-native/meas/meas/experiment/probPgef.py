import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def probPgef(measQ, shots,tags=None, setting=None, constrains=None):
    name = 'probPgef'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['ADC_Meas'][currentProb]['para']['shots'] = shots

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gef_map': {
            0: ['I'],
            1: ['X'],
            2: ['X','X_12'],
            3:['X_12'],
            4:['X_12','X'],
            5:['X_12','X','X_12'],
        },
        'gef_index':0,
        'index': 0

    }

    sweep_config = {

        'name': f'probPgef_{measQ}_{shots}',
        'index': f'st.index',
        'unit': {}
    }
    

    sweep_setting = {
        'index': [0, 1, 2,3,4,5],

    }

    def func(gef_index, gef_map): 
        gm = {f'{measQ}':gef_map[gef_index],},
#         print(gm[0])
        return gm[0]
    

    cons2 = (('st.gef_index','st.gef_map'), func, 'st.gateMap')
    cons1 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
  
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