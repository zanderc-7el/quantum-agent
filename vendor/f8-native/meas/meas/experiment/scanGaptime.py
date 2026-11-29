import numpy as np
from QOS.Register import constrain_init, constrain_meas

from meas.utils import set_measQ, update_default


def scanGaptime(measQ, timeList, tags=None, setting=None, constrains=None):
    name = 'scanGaptime'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        # 'shots_avg': False,
        'singleShot_mode': None,
        # 'singleShot_mode': 'svm',
        'populationConvert_mode': None,
        #     'shotsdata_level': 2,

        'gateMap': {
            f'{measQ}': ['X'],
        },
    }

    sweep_config = {
        'name': f'scanGaptime{measQ}',
        'time': f'cfg.ADC_Meas.global.timeSeq.gapTime',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'time': timeList,
    }
    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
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