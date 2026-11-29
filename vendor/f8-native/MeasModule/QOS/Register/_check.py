# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np

from QOS.core import flatten_dict, restore_dict
from ._config_template import config_template

__all__ = [
    'check_missing_keys', 'check_config', 'upgrade_config'
]

config_template_head = {
    'Chip': {
        'All_Qubits': ['Q1', ],
        'crossTalk_Qubits': ['Q1', ],
        'crossTalkMatrix_bias': np.eye(1),  # 用于静态电压调制串校准，在归一化的情况下，两者相等
        'crossTalkMatrix_pulse': np.eye(1),  # 用于脉冲调制串扰校准，在归一化的情况下，两者相等
        'high_sRate': 10e9,
    },
    'NA_Meas': {
        'NA': 'NA.CH1',
        'DrivMW': 'MW.CH3',
    },
    'ADC_Meas': {
        'All_PROBs': ['PROB1', ],
        'global': {
            'timeSeq': {
                'wdLen': 100e-6,
                'probT0': 50e-6,
                'gapTime': 0.2e-6,
                'switchGap': 0.2e-6,
            },
            'readout': {
                'Matrix': np.eye(1),
            },
        },
    },
}

_head_keys = set(flatten_dict(config_template_head).keys())
_PROB_keys = set(flatten_dict(
    config_template['ADC_Meas']['PROB1']).keys()) - set(['setting'])
_Qubit_keys = set(flatten_dict(config_template['Q1']).keys())


def check_missing_keys(config):
    '''检查config是否符合模板config_template,并返回缺失的关键字'''
    All_PROBs = config.get('ADC_Meas').get('All_PROBs', [])
    All_Qubits = config.get('Chip').get('All_Qubits')

    template_keys = set()
    template_keys |= _head_keys
    for PROB in All_PROBs:
        template_keys |= set(f'ADC_Meas.{PROB}.{_k}' for _k in _PROB_keys)
    for Qubit in All_Qubits:
        template_keys |= set(f'{Qubit}.{_k}' for _k in _Qubit_keys)

    config_keys = set(flatten_dict(config).keys())

    missing_keys = template_keys-config_keys
    return missing_keys


def check_config(config):
    return bool(check_missing_keys(config))


def upgrade_config(config):
    '将config按照config_template升级，将缺失的关键字填入，返回一个新字典'
    missing_keys = check_missing_keys(config)
    if missing_keys:
        config_flat = flatten_dict(config)
        config_flat.update({_k: None for _k in missing_keys})
        config = restore_dict(config_flat)
    return config
