import numpy as np
from QOS.Register import constrain_init, constrain_meas
from ..utils import set_measQ, update_default
import Meas.CrossTalk_tools as ctt
def CrossTalk_fluxvalue(measQ, ct_qubits, linear_area_dict, drivFreqrangeList, amp = 0.5, ampindex0=0.05, sr_multiple=2.5, width = 2, protocol = 'prime', pi_len=10e-6, pi_amp=0.9, tags=None, setting=None, constrains=None):
    name = 'CrossTalk_fluxvalue'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    qnum = len(ct_qubits)
    amplist = np.ones(qnum) * amp
    offsetlist = np.zeros(qnum)

    qindex = np.where(np.array(ct_qubits) == measQ)[0][0]
    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    # qindex = linear_area_dict[measQ]['index']
    offset = linear_area_dict[measQ]['offset']
    freq_center = linear_area_dict[measQ]['freq_center']
    amplist[qindex] = ampindex0
    offsetlist[qindex] = offset
    setting_default = {

        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'freq_center': freq_center,
        'freq_span': 5e6,

        'gateMap': {
            f'{measQ}': ['X/2'],
        },        

        'CrossTalkSetting': {
            'qnum': qnum,
            'qindex': qindex,
            'sr_multiple': sr_multiple,
            'width': width,
            'protocol': protocol,
            'amplist': amplist,
            'offsetlist': offsetlist,
        },
        'fluxindex': 0,
    }

    fluxdata = ctt.get_fluxdata(**setting_default['CrossTalkSetting'])
    # fluxdata[:,qindex]=fluxdata[:,qindex]*0+offset  # 验证
    fluxindex = range(len(fluxdata))
    sweep_config = {
        'name': 'CrossTalk_fluxvalue',
        'FluxIndex': f'st.fluxindex',
        'freq_span':'st.freq_span',
    }
    sweep_setting = {
        'FluxIndex': fluxindex,
        'freq_span': drivFreqrangeList,
    }

    cons = (('st.fluxindex', ), (lambda idx: fluxdata[idx]),
            tuple(f'cfg.{q}.para.fluxValue' for q in ct_qubits))
    cons2 = (('st.freq_center', 'st.freq_span'),(lambda v1, v2: v1+v2), f'cfg.{measQ}.para.drivFreq')
    cons3 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons,cons2,cons3]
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

def CrossTalk_zamp(measQ, ct_qubits, linear_area_dict, drivFreqrangeList, amp = 0.5, ampindex0=0.05, sr_multiple=2.5, width = 2, protocol = 'prime', pi_len=10e-6, pi_amp=0.9, tags=None, setting=None, constrains=None):
    name = 'CrossTalk_zamp'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    qnum = len(ct_qubits)
    amplist = np.ones(qnum) * amp
    offsetlist = np.zeros(qnum)

    qindex = np.where(np.array(ct_qubits) == measQ)[0][0]
    config[measQ]['gate']['U_gates']['pi_len'] = pi_len
    config[measQ]['gate']['U_gates']['pi_amp'] = pi_amp
    # qindex = linear_area_dict[measQ]['index']
    offset = linear_area_dict[measQ]['offset']
    freq_center = linear_area_dict[measQ]['freq_center']
    amplist[qindex] = ampindex0
    offsetlist[qindex] = offset

    gateMap = {}
    for i in range(qnum):
        gateMap[ct_qubits[i]] = ['I']
        config[ct_qubits[i]]['gate']['U_gates']['pi_len'] = pi_len
    gateMap[ct_qubits[qindex]] = ['X/2']

    setting_default = {

        'readout_mode': 'IQ',        # IQ or TraceIQ, SEQ_IQ
        'preprocess_mode': 'original',     # None/original/ref/cali
        'shots_avg': True,
        'singleShot_mode': None,     # None/circularRegion/linearSegmentation/circularGround
        'populationConvert_mode': None,  # None/original/matrixCali

        'freq_center': freq_center,
        'freq_span': 5e6,

        'gateMap': gateMap,        

        'CrossTalkSetting': {
            'qnum': qnum,
            'qindex': qindex,
            'sr_multiple': sr_multiple,
            'width': width,
            'protocol': protocol,
            'amplist': amplist,
            'offsetlist': offsetlist,
        },
        'fluxindex': 0,
    }

    fluxdata = ctt.get_fluxdata(**setting_default['CrossTalkSetting'])
    # fluxdata[:,qindex]=fluxdata[:,qindex]*0+offset  # 验证
    fluxindex = range(len(fluxdata))
    sweep_config = {
        'name': 'CrossTalk_zamp',
        'FluxIndex': f'st.fluxindex',
        'freq_span':'st.freq_span',
    }
    sweep_setting = {
        'FluxIndex': fluxindex,
        'freq_span': drivFreqrangeList,
    }

    cons = (('st.fluxindex', ), (lambda idx: fluxdata[idx]),
            tuple(f'cfg.{q}.gate.U_gates.z_amp' for q in ct_qubits))
    cons2 = (('st.freq_center', 'st.freq_span'),(lambda v1, v2: v1+v2), f'cfg.{measQ}.para.drivFreq')
    cons3 = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
            f'cfg.{measQ}.para.drivCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons,cons2,cons3]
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
