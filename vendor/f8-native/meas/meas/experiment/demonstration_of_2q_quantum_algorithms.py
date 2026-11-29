import numpy as np
from QOS.Register import constrain_init, constrain_meas
from copy import deepcopy

from ..utils import set_measQ, update_default

def bell_state(QA, QB, measQ, tags=None, setting=None, constrains=None):
    name = 'bell_state'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
        },
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'state_preparation': {
            f'{QA}': ['I'],
            f'{QB}': ['X'],
        },
        'bell_state_manipulation': {
            f'{QA}': [':1:','Y/2',':2:','X',':3:','I',':4:','I',':5:','CZ',':6:','I',':7:','I',':8:'],
            f'{QB}': [':1:','I',':2:','I',':3:','Y/2',':4:','X',':5:','CZ',':6:','Y/2',':7:','X',':8:'],
        },
        'qstA_index':0,
        'qstB_index':0,
    }

    sweep_config = {
        'name': 'bell_state',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'state_preparation':'st.state_preparation',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(state_preparation, bell_state_manipulation, qstA_index, qstB_index, qst_map): 
        gm = deepcopy(state_preparation)
        gap = 'Blank_2e-9'
        gm[QA].extend([gap, bell_state_manipulation[QA], gap, qst_map[qstA_index]])
        gm[QB].extend([gap, bell_state_manipulation[QB], gap, qst_map[qstB_index]])
        return gm

    _cons = (('st.state_preparation','st.bell_state_manipulation','st.qstA_index','st.qstB_index','st.qst_map'), func, 'st.gateMap')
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

def grover_search(QA, QB, measQ, tags=None, setting=None, constrains=None):
    name = 'grover_search'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
        },
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'state_preparation': {
            f'{QA}': ['Y/2','X'],
            f'{QB}': ['Y/2','X'],
        },
        'grover_search_manipulation': {
            f'{QA}': [':1:','CZ',':2:','Y/2',':3:','X',':4:','X',':5:','CZ',':6:','X',':7:','Y/2',':8:','X'],
            f'{QB}': [':1:','CZ',':2:','Y/2',':3:','X',':4:','X',':5:','CZ',':6:','X',':7:','Y/2',':8:','X'],
        },
        'qstA_index':0,
        'qstB_index':0,
    }

    sweep_config = {
        'name': 'grover_search',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'state_preparation':'st.state_preparation',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(state_preparation, grover_search_manipulation, qstA_index, qstB_index, qst_map): 
        gm = deepcopy(state_preparation)
        gap = 'Blank_2e-9'
        gm[QA].extend([gap, grover_search_manipulation[QA], gap, qst_map[qstA_index]])
        gm[QB].extend([gap, grover_search_manipulation[QB], gap, qst_map[qstB_index]])
        return gm

    _cons = (('st.state_preparation','st.grover_search_manipulation','st.qstA_index','st.qstB_index','st.qst_map'), func, 'st.gateMap')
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

def QFT2Q(QA, QB, measQ, tags=None, setting=None, constrains=None):
    name = 'QFT2Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
        },
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'state_preparation': {
            f'{QA}': ['I'],
            f'{QB}': ['I'],
        },
        'QFT2Q_manipulation': {
            f'{QA}': [':1:','Y/2','X','I','Y/2','X',':2:','CZ',':3:','Y/2','X',f'Rz_{np.pi/4}','Y/2','X',':4:','CZ',':5:','Y/2','X',f'Rz_{np.pi/4}','I','I','Y/2','X',':6:','CZ',':7:','Y/2','X',':8:','CZ',':9:','Y/2','X',':10:','CZ',':11:','Y/2','X'],
            f'{QB}': [':1:','I','I',f'Rz_{np.pi/4}','I','I',':2:','CZ',':3:','I','I','I','I','I',':4:','CZ',':5:','I','I','I','Y/2','X','I','I',':6:','CZ',':7:','Y/2','X',':8:','CZ',':9:','Y/2','X',':10:','CZ',':11:','I','I'],
        },
        'qstA_index':0,
        'qstB_index':0,
    }

    sweep_config = {
        'name': 'QFT2Q',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'state_preparation':'st.state_preparation',
        'QFT2Q_manipulation':'st.QFT2Q_manipulation',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(state_preparation, QFT2Q_manipulation, qstA_index, qstB_index, qst_map): 
        gm = deepcopy(state_preparation)
        gap = 'Blank_2e-9'
        gm[QA].extend([QFT2Q_manipulation[QA], gap, qst_map[qstA_index]])
        gm[QB].extend([QFT2Q_manipulation[QB], gap, qst_map[qstB_index]])
        return gm

    _cons = (('st.state_preparation','st.QFT2Q_manipulation','st.qstA_index','st.qstB_index','st.qst_map'), func, 'st.gateMap')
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

def Transverse_Ising_mode(QA, QB, measQ, tags=None, setting=None, constrains=None):
    name = 'Transverse_Ising_mode'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
        },
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'Transverse_Ising_mode_manipulation': {
            f'{QA}': [':1:','I','I',':2:','CZ',':3:','I','I','I','I','I',':4:','CZ',':5:','I','I',f'Rx_{np.pi/5}'],
            f'{QB}': [':1:','Y/2','X',':2:','CZ',':3:','Y/2','X',f'Rz_{np.pi/5}','Y/2','X',':4:','CZ',':5:','Y/2','X',f'Rx_{np.pi/5}'],
        },
        'qstA_index':0,
        'qstB_index':0,
    }
    sweep_config = {
        'name': 'Transverse_Ising_mode',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(Transverse_Ising_mode_manipulation, qstA_index, qstB_index, qst_map): 
        gm = Transverse_Ising_mode_manipulation
        gap = 'Blank_2e-9'
        gm[QA].extend([gap, qst_map[qstA_index]])
        gm[QB].extend([gap, qst_map[qstB_index]])
        return gm

    _cons = (('st.Transverse_Ising_mode_manipulation','st.qstA_index','st.qstB_index','st.qst_map'), func, 'st.gateMap')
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


def Transverse_Ising_mode_k(QA, QB, measQ, k, tags=None, setting=None, constrains=None):
    name = 'Transverse_Ising_mode_k'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
        },
        'k':0,
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'qstA_index':0,
        'qstB_index':0,
    }
    sweep_config = {
        'name': 'Transverse_Ising_mode_k',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'k':'st.k',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(k, qstA_index, qstB_index, qst_map): 
        gap = 'Blank_2e-9'
        gm = {
            f'{QA}': [],
            f'{QB}': [],
            },
        for i in range(k):
            Ising_mode =  {
                f'{QA}': [f':{i}1:','I','I',f':{i}2:','CZ',f':{i}3:','I','I','I','I','I',f':{i}4:','CZ',f':{i}5:','I','I','U_0_36', gap],
                f'{QB}': [f':{i}1:','Y/2','X',f':{i}2:','CZ',f':{i}3:','Y/2','X',f'Rz_{np.pi/5}','Y/2','X',f':{i}4:','CZ',f':{i}5:','Y/2','X','U_0_36', gap],
                },
            gm[0][QA].extend(Ising_mode[0][QA])
            gm[0][QB].extend(Ising_mode[0][QB])
        gm[0][QA].extend([qst_map[qstA_index]])
        gm[0][QB].extend([qst_map[qstB_index]])
        return gm[0]

    _cons = (('st.k','st.qstA_index','st.qstB_index','st.qst_map'), func, 'st.gateMap')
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