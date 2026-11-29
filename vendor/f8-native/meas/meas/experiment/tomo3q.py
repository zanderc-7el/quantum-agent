import numpy as np
from QOS.Register import constrain_init, constrain_meas
from copy import deepcopy

from ..utils import set_measQ, update_default

def QST3Q(QA, QB, QC, measQ, tags=None, setting=None, constrains=None):
    name = 'QST3Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}',f'{QB}',f'{QC}'}

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
            f'{QC}': []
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
            f'{QA}': ['X'],
            f'{QB}': ['I'],
            f'{QC}': ['I']
        },
        'qstA_index':0,
        'qstB_index':0,
        'qstC_index':0,
    }

    sweep_config = {
        'name': 'QST3Q',
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'qstC_index':'st.qstC_index',        
        'state_preparation':'st.state_preparation',
        'unit': {}, }
    sweep_setting = {
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
        'qstC_index': [0,1,2],        
    }

    def func(state_preparation, qstA_index, qstB_index, qstC_index, qst_map): 
        gm = deepcopy(state_preparation)
        gap = 'Blank_2e-9'
        gm[QA].extend([gap, qst_map[qstA_index]])
        gm[QB].extend([gap, qst_map[qstB_index]])
        gm[QC].extend([gap, qst_map[qstC_index]])        
        return gm

    _cons = (('st.state_preparation','st.qstA_index','st.qstB_index','st.qstC_index','st.qst_map'), func, 'st.gateMap')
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

def QPT2Q(QA, QB, QC, measQ, tags=None, setting=None, constrains=None):
    name = 'QPT2Q'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config['Chip']['All_Qubits'] = {f'{QA}', f'{QB}', f'{QC}'}
    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': False,
        'singleShot_mode': "svm",
        'populationConvert_mode': 'matrixCali',
        'gateMap': {
            f'{QA}': [],
            f'{QB}': [],
            f'{QC}': []
        },

        'qpt_input': {
            0: 'I',
            1: 'X',
            2: 'Y/2',
            3: '-X/2'
        },

        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
            3: 'X/2',
            4: 'Y/2',
            5: 'X'
        },
        'gate_preparation': {
            f'{QA}': ['X/2'],
            f'{QB}': ['X/2'],
        },
        'qstA_index':0,
        'qstB_index':0,
        'qptA_index':0,
        'qptB_index':0,        
    }

    sweep_config = {
        'name': 'QPT2Q',
        'qptA_index':'st.qptA_index',
        'qptB_index':'st.qptB_index',        
        'qstA_index':'st.qstA_index',
        'qstB_index':'st.qstB_index',
        'gate_preparation':'st.gate_preparation',
        'unit': {}, }
    sweep_setting = {
        'qptA_index': [0,1,2,3],
        'qptB_index': [0,1,2,3],
        'qstA_index': [0,1,2],
        'qstB_index': [0,1,2],
    }

    def func(qptA_index, qptB_index, gate_operation, qstA_index, qstB_index, qpt_input, qst_map):
        gop = deepcopy(gate_operation)
        # gate1 = 'X/2'
        # gate2 = 'X'
        gap = 'Blank_2e-9'
        gm = {
            QA:[qpt_input[qptA_index], gap, *gop[QA], gap, qst_map[qstA_index]],
            QB:[qpt_input[qptB_index], gap, *gop[QB], gap, qst_map[qstB_index]],
            QC:[*gop[QC]]
        }

        # gm = {
        #     QA:[qpt_input[qptA_index], gap, gate1, gap, qst_map[qstA_index]],
        #     QB:[qpt_input[qptB_index], gap, gate2, gap, qst_map[qstB_index]],
        # }
        return gm

    _cons = (('st.qptA_index', 'st.qptB_index','st.gate_operation','st.qstA_index','st.qstB_index','st.qpt_input','st.qst_map'), func, 'st.gateMap')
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