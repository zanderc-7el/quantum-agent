import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def SWAP(measQ, amp_list, during_list, tags=None, setting=None, constrains=None):
    name = 'SWAP'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'shots_avg': True,
        'preprocess_mode': 'original',
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{measQ}': ['X', ],
        },

        'during': 1.6e-9,
        'amp': -0.6
    }

    sweep_config = {
        'name': 'SWAP',
        'during': 'st.during',
        'amp': 'st.amp',
        'unit': {'amp': 'a.u.', 'during': 's', },
    }
    sweep_setting = {
        'amp': amp_list,
        'during': during_list,
    }

    def func(during, amp):
        gateMap = {
            measQ: ['X', 'Blank_10e-9', f'Zpulse_{during}_{amp}', 'Blank_10e-9'],
        }
        return gateMap

    _cons = (('st.during', 'st.amp'), func, 'st.gateMap')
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
