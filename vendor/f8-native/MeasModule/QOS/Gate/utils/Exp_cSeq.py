# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
from QOS.Gate.wavedata import ShapeIndex
from QOS.Gate.wavedata import A, vIQmixer


def wd_prob(cfg, PROB='PROB1'):
    qubits = cfg['ADC_Meas'][PROB]['Multi_Readout']['Qubits']

    freqList = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
    scalelist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryScaleList']
    phaselist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryPhaseList']
    SHAPE = ShapeIndex(cfg['ADC_Meas'][PROB]['para']['shape'])
    shape_kw = cfg['ADC_Meas'][PROB]['para']['shape_kw']
    width = cfg['ADC_Meas'][PROB]['para']['width']
    sr = cfg['ADC_Meas'][PROB]['para']['sRate']
    if sr == 6e9:
        sr = 2e9
        freqList = [freq - 7e9 for freq in freqList]
    wdLen = cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    probT0 = cfg['ADC_Meas']['global']['timeSeq']['probT0']
    switchGap = cfg['ADC_Meas']['global']['timeSeq']['switchGap']

    for i, qubit in enumerate(qubits):
        scale_Q = cfg[qubit]['cali']['probIQcali']['scale_Q']
        phase_Q = cfg[qubit]['cali']['probIQcali']['phase_Q']
        DelayM = cfg[qubit]['cali']['Delay']['M']
        # wd_raw = vIQmixer.carry_wave(freqList[i], IQ=SHAPE(
        #     width, sr)*scalelist[i], phase=phaselist[i], Q_scale=scale_Q, Q_degree=phase_Q)
        wd_raw = (scalelist[i]*SHAPE(width, sr, **shape_kw)).mixing(freqList[i],
                                                                    phase=phaselist[i], Q_scale=scale_Q, Q_phase=phase_Q)
        wd_prob = wd_raw.setLen(wdLen) >> (probT0+DelayM)
        if sr == 2e9:
            wd_prob = wd_prob.data
        else:
            wd_prob = wd_prob.real
        if i == 0:
            prob_tot = wd_prob
        else:
            prob_tot = prob_tot+wd_prob

    # prob_switch = A.wdMask(prob_tot, switchGap)
    # trig_wd = A.wdMask(prob_tot, 0)

    # # 通过写波形 校准IQ混频器的offset
    # off_I_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I_wd']
    # off_Q_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q_wd']
    # prob_tot = prob_tot + off_I_wd + 1j*off_Q_wd

    return prob_tot


def wd_prob_forZI(cfg, PROB='PROB1'):
    qubits = cfg['ADC_Meas'][PROB]['Multi_Readout']['Qubits']

    freqList = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
    scalelist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryScaleList']
    phaselist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryPhaseList']
    SHAPE = ShapeIndex(cfg['ADC_Meas'][PROB]['para']['shape'])
    shape_kw = cfg['ADC_Meas'][PROB]['para']['shape_kw']
    width = cfg['ADC_Meas'][PROB]['para']['width']
    sr = cfg['ADC_Meas'][PROB]['para']['sRate']
    # wdLen = cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    # probT0 = cfg['ADC_Meas']['global']['timeSeq']['probT0']
    # switchGap = cfg['ADC_Meas']['global']['timeSeq']['switchGap']

    prob_wd_list = []
    for i, qubit in enumerate(qubits):
        scale_Q = cfg[qubit]['cali']['probIQcali']['scale_Q']
        phase_Q = cfg[qubit]['cali']['probIQcali']['phase_Q']
        DelayM = cfg[qubit]['cali']['Delay']['M']
        # wd_raw = vIQmixer.carry_wave(freqList[i], IQ=SHAPE(
        #     width, sr)*scalelist[i], phase=phaselist[i], Q_scale=scale_Q, Q_degree=phase_Q)
        wd_raw = (scalelist[i]*SHAPE(width, sr, **shape_kw)).mixing(freqList[i],
                                                                    phase=phaselist[i], Q_scale=scale_Q, Q_phase=phase_Q)
        wd_prob = wd_raw.setLen(width) >> DelayM
        prob_wd_list.append(wd_prob)

    # prob_switch = A.wdMask(prob_tot, switchGap)
    # trig_wd = A.wdMask(prob_tot, 0)

    # # 通过写波形 校准IQ混频器的offset
    # off_I_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I_wd']
    # off_Q_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q_wd']
    # prob_tot = prob_tot + off_I_wd + 1j*off_Q_wd

    # return prob_tot, prob_switch, trig_wd
    waveforms = np.array([wd.data for wd in prob_wd_list])
    return waveforms

def wd_prob_forNS(cfg, PROB='PROB1'):
    qubits = cfg['ADC_Meas'][PROB]['Multi_Readout']['Qubits']

    freqList = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
    scalelist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryScaleList']
    phaselist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryPhaseList']
    SHAPE = ShapeIndex(cfg['ADC_Meas'][PROB]['para']['shape'])
    shape_kw = cfg['ADC_Meas'][PROB]['para']['shape_kw']
    width = cfg['ADC_Meas'][PROB]['para']['width']
    sr = cfg['ADC_Meas'][PROB]['para']['sRate']
    wdLen = cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    probT0 = cfg['ADC_Meas']['global']['timeSeq']['probT0']
    switchGap = cfg['ADC_Meas']['global']['timeSeq']['switchGap']

    for i, qubit in enumerate(qubits):
        scale_Q = cfg[qubit]['cali']['probIQcali']['scale_Q']
        phase_Q = cfg[qubit]['cali']['probIQcali']['phase_Q']
        DelayM = cfg[qubit]['cali']['Delay']['M']
        # wd_raw = vIQmixer.carry_wave(freqList[i], IQ=SHAPE(
        #     width, sr)*scalelist[i], phase=phaselist[i], Q_scale=scale_Q, Q_degree=phase_Q)
        wd_raw = (scalelist[i]*SHAPE(width, sr, **shape_kw)).mixing(freqList[i],
                                                                    phase=phaselist[i], Q_scale=scale_Q, Q_phase=phase_Q)
        wd_prob = wd_raw.setLen(width+1e-6) >> DelayM
        if i == 0:
            prob_tot = wd_prob
        else:
            prob_tot = prob_tot+wd_prob

    prob_switch = A.wdMask(prob_tot, switchGap)
    trig_wd = A.wdMask(prob_tot, 0)

    # 通过写波形 校准IQ混频器的offset
    off_I_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I_wd']
    off_Q_wd = cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q_wd']
    prob_tot = prob_tot + off_I_wd + 1j*off_Q_wd

    return prob_tot, prob_switch, trig_wd

def wd_prob_forZW(cfg, PROB='PROB1'):
    qubits = cfg['ADC_Meas'][PROB]['Multi_Readout']['Qubits']

    freqList = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
    scalelist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryScaleList']
    phaselist = cfg['ADC_Meas'][PROB]['Multi_Readout']['carryPhaseList']
    SHAPE = ShapeIndex(cfg['ADC_Meas'][PROB]['para']['shape'])
    shape_kw = cfg['ADC_Meas'][PROB]['para']['shape_kw']
    width = cfg['ADC_Meas'][PROB]['para']['width']
    sr = cfg['ADC_Meas'][PROB]['para']['sRate']
    awgdelay = cfg['ADC_Meas'][PROB]['para']['triggerDelayAWG']
    wdLen = cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    probT0 = cfg['ADC_Meas']['global']['timeSeq']['probT0']
    switchGap = cfg['ADC_Meas']['global']['timeSeq']['switchGap']

    for i, qubit in enumerate(qubits):
        scale_Q = cfg[qubit]['cali']['probIQcali']['scale_Q']
        phase_Q = cfg[qubit]['cali']['probIQcali']['phase_Q']
        DelayM = cfg[qubit]['cali']['Delay']['M']
        # wd_raw = vIQmixer.carry_wave(freqList[i], IQ=SHAPE(
        #     width, sr)*scalelist[i], phase=phaselist[i], Q_scale=scale_Q, Q_degree=phase_Q)
        wd_raw = (scalelist[i]*SHAPE(width, sr, **shape_kw)).mixing(freqList[i],
                                                                    phase=phaselist[i], Q_scale=scale_Q, Q_phase=phase_Q)
        wd_prob = wd_raw.setLen(3e-6) >> (probT0-awgdelay+DelayM)
        if i == 0:
            prob_tot = wd_prob
        else:
            prob_tot = prob_tot+wd_prob

    return prob_tot