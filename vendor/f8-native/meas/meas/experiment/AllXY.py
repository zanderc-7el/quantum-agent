import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default


def AllXY(measQ, repeat=10, tags=None, setting=None, constrains=None):
    name = 'AllXY'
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
            f'{measQ}': [],
        },

        'AllXY_index': 0,
    }

    sweep_config = {
        'name': 'AllXY',
        'AllXY_index': 'st.AllXY_index',
        'unit': {'AllXY_index': 'a.u.', },
    }
    sweep_setting = {'AllXY_index': list(range(21*repeat))}

    def func(v): return {measQ: [f'AllXY_{v//repeat}']}
    cons = (('st.AllXY_index',), func, 'st.gateMap')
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
