# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio
import functools
import time

from QOS.Register import config_template
from QOS.Frame import setClassTemplate

# from QOS.Gate.GateEditor import editWave
from QOS.Gate.GateEditor_cache import GateEditor
from QOS.Gate.utils.Exp_cSeq import wd_prob
import QOS.Gate.wavedata as WD

from QOS.Demod.utils import u_getExp,u_getMask,getWeightMatrix

__all__ = [
    'gateMap_set'
]

#### ADC
def ADC_deps_func(config):
    All_PROBs = config.get('ADC_Meas').get('All_PROBs',[])
    ADC_deps_keys_array = np.array(
        [[
            f'cfg.ADC_Meas.{PROB}.para.pointNum',
            f'cfg.ADC_Meas.{PROB}.para.shots',
            f'cfg.ADC_Meas.{PROB}.para.triggerDelay',
            f'cfg.ADC_Meas.{PROB}.setting',
        ] for PROB in All_PROBs])
    ADC_deps_keys = set(ADC_deps_keys_array.flat)
    return ADC_deps_keys

def set_ADC_table(cfg,st):
    All_PROBs = cfg.get('ADC_Meas').get('All_PROBs',[])
    e_t = []
    for PROB in All_PROBs:
        ADC_CH=cfg['ADC_Meas'][PROB]['inst']['ADCCh']
        _e_t=[
            (ADC_CH + '.pointNum',          cfg['ADC_Meas'][PROB]['para']['pointNum']),
            (ADC_CH + '.shots',             cfg['ADC_Meas'][PROB]['para']['shots']),
            (ADC_CH + '.triggerDelay',      cfg['ADC_Meas'][PROB]['para']['triggerDelay']),
        ]
        e_t.extend(_e_t)

        adc_setting=cfg['ADC_Meas'][PROB]['setting']
        _e_t2=[(ADC_CH+'.'+k, v) for k,v in adc_setting.items()]
        e_t.extend(_e_t2)
    return e_t

#### Demod
def Demod_deps_func(config):
    All_PROBs = config.get('ADC_Meas').get('All_PROBs',[])
    Demod_deps_keys_array = np.array(
        [[
            f'cfg.ADC_Meas.{PROB}.Multi_Readout.carryFreqList',
            f'cfg.ADC_Meas.{PROB}.Multi_Readout.demodPhaseList',
            f'cfg.ADC_Meas.{PROB}.Multi_Readout.demodPointStartList',
            f'cfg.ADC_Meas.{PROB}.Multi_Readout.demodPointLenList',
            f'cfg.ADC_Meas.{PROB}.Multi_Readout.demodWeightList',
        ] for PROB in All_PROBs])
    Demod_deps_keys = set(Demod_deps_keys_array.flat)
    return Demod_deps_keys

def set_Demod_table(cfg,st):
    All_PROBs = cfg.get('ADC_Meas').get('All_PROBs',[])
    e_t = []
    # carryFreqList = []
    # demodPhaseList = []
    # demodPointStartList = []
    # demodPointLenList = []
    # demodWeightList = []
    for PROB in All_PROBs:
        ADC_CH=cfg['ADC_Meas'][PROB]['inst']['ADCCh']
        ADC_sRate=cfg['ADC_Meas'][PROB]['para']['ADC_sRate']
        pointNum=cfg['ADC_Meas'][PROB]['para']['pointNum']
        carryFreqList=cfg['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
        demodPhaseList=cfg['ADC_Meas'][PROB]['Multi_Readout']['demodPhaseList']
        demodPointStartList=cfg['ADC_Meas'][PROB]['Multi_Readout']['demodPointStartList']
        demodPointLenList=cfg['ADC_Meas'][PROB]['Multi_Readout']['demodPointLenList']
        demodWeightList=cfg['ADC_Meas'][PROB]['Multi_Readout']['demodWeightList']
        # carryFreqList.extend(_carryFreqList)
        # demodPhaseList.extend(_demodPhaseList)
        # demodPointStartList.extend(_demodPointStartList)
        # demodPointLenList.extend(_demodPointLenList)
        # demodWeightList.extend(_demodWeightList)

        # coeff_exp = u_getExp(carryFreqList,ADC_sRate,pointNum,demodPhaseList)
        # coeff_mask = u_getMask(demodPointStartList,demodPointLenList,pointNum)
        # coeff_weight = getWeightMatrix(demodWeightList,pointNum,kind='nearest')
        # coefficient = coeff_exp*coeff_mask*coeff_weight
    # for PROB in All_PROBs:
    #     ADC_CH=cfg['ADC_Meas'][PROB]['inst']['ADCCh']
        _e_t=[
            # (ADC_CH + '.coefficient',          coefficient),
            (ADC_CH + '.demodPointStartList',   demodPointStartList),
            (ADC_CH + '.demodPointLenList',     demodPointLenList),
            (ADC_CH + '.demodPhaseList',     demodPhaseList),
            (ADC_CH + '.f_list',                carryFreqList),
        ]
        e_t.extend(_e_t)
    return e_t

#### probLoCh
def probLoCh_deps_func(config):
    All_PROBs = config.get('ADC_Meas').get('All_PROBs',[])
    probLoCh_deps_keys_array = np.array(
        [[
            f'cfg.ADC_Meas.{PROB}.para.probLoFreq',
            f'cfg.ADC_Meas.{PROB}.para.probLoPower',
            f'cfg.ADC_Meas.{PROB}.para.probAtt',
        ] for PROB in All_PROBs])
    probLoCh_deps_keys = set(probLoCh_deps_keys_array.flat)
    return probLoCh_deps_keys

def set_probLoCh_table(cfg,st):
    All_PROBs = cfg.get('ADC_Meas').get('All_PROBs',[])
    e_t = []
    for PROB in All_PROBs:
        _e_t=[
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh'] + '.Frequency',             cfg['ADC_Meas'][PROB]['para']['probLoFreq']),
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh'] + '.Power',                 cfg['ADC_Meas'][PROB]['para']['probLoPower']),
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh'] + '.Output',                'ON'),
            (cfg['ADC_Meas'][PROB]['inst']['probDAT'] + '.ATT',                    cfg['ADC_Meas'][PROB]['para']['probAtt']),
        ]
        e_t.extend(_e_t)
    return e_t

#### probAWG
def probAWG_deps_func(config):
    All_Qubits = config.get('Chip').get('All_Qubits',[])
    All_PROBs = config.get('ADC_Meas').get('All_PROBs',[])
    probAWG_deps_keys_array1 = np.array(
        [[
            # f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_I',
            # f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_Q',
            f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_I_wd',
            f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_Q_wd',
            f'cfg.ADC_Meas.{PROB}.Multi_Readout',
            f'cfg.ADC_Meas.{PROB}.para.width',
            f'cfg.ADC_Meas.{PROB}.para.shape',
            f'cfg.ADC_Meas.{PROB}.para.shape_kw',
        ] for PROB in All_PROBs])
    probAWG_deps_keys_array2 = np.array(
        [[
            f'cfg.{qubit}.cali.probIQcali.scale_Q',
            f'cfg.{qubit}.cali.probIQcali.phase_Q',
            f'cfg.{qubit}.cali.Delay.M',
        ] for qubit in All_Qubits])
    probAWG_deps_keys_acstarkpulse=['st.acstarkpulse']
    probAWG_deps_dds = [f'cfg.ADC_Meas.{PROB}.para.probLoFreq' for PROB in All_PROBs if config['ADC_Meas'][PROB]['inst']['DDS_Ch']]
    probAWG_deps_keys = set(probAWG_deps_keys_array1.flat
                )|set(probAWG_deps_keys_array2.flat
                )|set(probAWG_deps_keys_acstarkpulse
                )|set(probAWG_deps_dds
                )|set(['cfg.ADC_Meas.global.timeSeq',])
    return probAWG_deps_keys

def set_probAWG_table(cfg,st):
    All_PROBs = cfg.get('ADC_Meas').get('All_PROBs',[])
    e_t = []
    for PROB in All_PROBs:
        prob_wd = wd_prob(cfg,PROB)
        DDS_Ch=cfg['ADC_Meas'][PROB]['inst']['DDS_Ch']
        if DDS_Ch:
            prob_wd = prob_wd.mixing(cfg['ADC_Meas'][PROB]['para']['probLoFreq'])
        # ###########################################################
        # AC Stark
        if st.get('acstarkpulse',None):
            acstarkpulse_wd=acstarkpulse_wd_func(cfg, st)
            prob_wd=prob_wd+acstarkpulse_wd
        # ###############################################################
        _e_t=[
            # (cfg['ADC_Meas'][PROB]['inst']['ADCTrigCh'],                trig_wd.real),
            # (cfg['ADC_Meas'][PROB]['inst']['probSwitchCh'],             prob_switch.real),
            (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Waveform',      prob_wd),
            # (cfg['ADC_Meas'][PROB]['inst']['probChQ']+'.Waveform',      prob_wd.imag),
            # (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.triggerDelay',  cfg['ADC_Meas'][PROB]['para']['triggerDelayAWG']),
            # (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Delay',         cfg['ADC_Meas'][PROB]['para']['triggerDelayAWG']), #triggerDelayAWG
            # (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I']),
            # (cfg['ADC_Meas'][PROB]['inst']['probChQ']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q']),
        ]
        e_t.extend(_e_t)
        if DDS_Ch:
            _e_t=[
                (DDS_Ch + '.Waveform',                  prob_wd.real),
            ]
            e_t.extend(_e_t)
    return e_t

#### fluxCH
def fluxCH_deps_func(config):
    All_Qubits = config.get('Chip').get('All_Qubits',[])
    fluxCH_deps_keys_array = np.array([f'cfg.{qubit}.para.biasValue' for qubit in All_Qubits])
    fluxCH_deps_keys = set(fluxCH_deps_keys_array.flat)
    return fluxCH_deps_keys

def set_fluxCH_table(cfg,st):
    All_Qubits = cfg.get('Chip').get('All_Qubits',[])
    e_t = []
    for qubit in All_Qubits:
        _e_t=[
            (cfg[qubit]['inst']['fluxCH'] + '.Offset',                    cfg[qubit]['para']['biasValue']),
        ]
        e_t.extend(_e_t)
    return e_t

#### mwDrivSour
def mwDrivSour_deps_func(config):
    All_Qubits = config.get('Chip').get('All_Qubits',[])
    mwDrivSour_deps_keys_array = np.array(
        [[
            f'cfg.{qubit}.para.drivLoFreq',
            f'cfg.{qubit}.para.drivLoPower',
            f'cfg.{qubit}.para.drivAtt',
        ] for qubit in All_Qubits])
    mwDrivSour_deps_keys = set(mwDrivSour_deps_keys_array.flat)
    return mwDrivSour_deps_keys

def set_mwDrivSour_table(cfg,st):
    All_Qubits = cfg.get('Chip').get('All_Qubits',[])
    e_t = []
    for qubit in All_Qubits:
        _e_t=[
            (cfg[qubit]['inst']['mwDrivSour'] + '.Frequency',             cfg[qubit]['para']['drivLoFreq']),
            (cfg[qubit]['inst']['mwDrivSour'] + '.Power',                 cfg[qubit]['para']['drivLoPower']),
            (cfg[qubit]['inst']['mwDrivSour'] + '.Output',                'ON'),
            (cfg[qubit]['inst']['drivDAT'] + '.ATT',                      cfg[qubit]['para']['drivAtt']),
        ]
        e_t.extend(_e_t)
    return e_t

#### IQcali_offset
def IQcali_offset_deps_func(config):
    All_Qubits = config.get('Chip').get('All_Qubits',[])
    All_PROBs = config.get('ADC_Meas').get('All_PROBs',[])
    probIQcali_deps_keys_array = np.array(
        [[
            f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_I',
            f'cfg.ADC_Meas.{PROB}.cali.probIQcali.off_Q',
        ] for PROB in All_PROBs])
    drivIQcali_deps_keys_array = np.array(
        [[
            f'cfg.{qubit}.cali.drivIQcali.off_I',
            f'cfg.{qubit}.cali.drivIQcali.off_Q',
        ] for qubit in All_Qubits])
    IQcali_offset_deps = set(probIQcali_deps_keys_array.flat
                        )|set(drivIQcali_deps_keys_array.flat)
    return IQcali_offset_deps

def set_IQcali_offset_table(cfg,st):
    All_Qubits = cfg.get('Chip').get('All_Qubits',[])
    All_PROBs = cfg.get('ADC_Meas').get('All_PROBs',[])
    e_t = []
    for PROB in All_PROBs:
        _e_t=[
            (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I']),
            (cfg['ADC_Meas'][PROB]['inst']['probChQ']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q']),
        ]
        e_t.extend(_e_t)
    for qubit in All_Qubits:
        _e_t=[
            
            (cfg[qubit]['inst']['xyGateChI'] + '.Offset',                 cfg[qubit]['cali']['drivIQcali']['off_I']),
            (cfg[qubit]['inst']['xyGateChQ'] + '.Offset',                 cfg[qubit]['cali']['drivIQcali']['off_Q']),
        ]
        e_t.extend(_e_t)
    return e_t

#### XYZ
def XYZ_deps_func(config):
    All_Qubits = config.get('Chip').get('All_Qubits',[])
    XYZ_deps_keys_array = np.array(
        [[
            f'cfg.{qubit}.para.drivCarryFreq',
            f'cfg.{qubit}.cali.drivIQcali.off_I_wd',
            f'cfg.{qubit}.cali.drivIQcali.off_Q_wd',
            f'cfg.{qubit}.cali.drivIQcali.scale_Q',
            f'cfg.{qubit}.cali.drivIQcali.phase_Q',
            f'cfg.{qubit}.gate',
            f'cfg.{qubit}.cali.Delay',
            f'cfg.{qubit}.cali.zCali',
        ] for qubit in All_Qubits])
    ##NOTE:处理DDS_CH不为空时，设置依赖于qubit.para.drivLoFreq
    deps_dds = [f'cfg.{qubit}.para.drivLoFreq' for qubit in All_Qubits if config[qubit]['inst']['DDS_Ch']]
    ##NOTE:处理fluxCH为空时，biasValue通过波形offset设置，这时biasValue为依赖量
    deps_biasValue = [f'cfg.{qubit}.para.biasValue' for qubit in All_Qubits if not bool(config[qubit]['inst']['fluxCH'])]
    XYZ_deps_keys = set(XYZ_deps_keys_array.flat
                )|set(['cfg.ADC_Meas.global.timeSeq','cfg.Chip.crossTalkMatrix_pulse','st.gateMap']
                )|set(deps_dds
                )|set(deps_biasValue)
    return XYZ_deps_keys

def set_XYZ_table(cfg,st,gateeditor,xyGateChI_dict,DDS_Ch_dict):
    All_Qubits = cfg.get('Chip').get('All_Qubits',[])
    # xy_dict_raw,z_dict_raw,mask_dict_raw = editWave(cfg,st['gateMap'])
    t0 = t1 = time.time()
    xy_dict_raw,z_dict_raw,mask_dict_raw = gateeditor.editWave(cfg,st['gateMap']) # 注意缓存读取的dict_raw只读，不能更新，否则引发错误
    t1 = time.time()
    # print(f"editwave time: {t1 - t0}")
    ##############################################################
    # 处理共用同一个XY激励线的情况，调用初始化计算的共用XY线的比特字典
    xy_dict = dict(xy_dict_raw) # copy
    mask_dict = dict(mask_dict_raw) # copy
    for qlist in xyGateChI_dict.values():
        if len(qlist)>1: #NOTE:这里重新计算有共用通道的qubit波形，其他qubit波形上面已copy
            wdlist = [xy_dict_raw[qubit] for qubit in qlist]
            wd_tot = functools.reduce((lambda a,b:a+b),wdlist)
            xy_dict.update({qubit:wd_tot for qubit in qlist})
            maskwdlist = [mask_dict_raw[qubit] for qubit in qlist]
            maskwd_tot = functools.reduce((lambda a,b:a+b),maskwdlist)
            maskwd_tot_final=maskwd_tot.clip(0,1)
            mask_dict.update({qubit:maskwd_tot_final for qubit in qlist})
    dds_wd_dict = {} #NOTE: 如果没有DDS通道，那么不计算qubit的DDS波形
    for qlist in DDS_Ch_dict.values():
        # wdlist = [WD.vIQmixer.up_conversion(LO_freq=cfg[qubit]['para']['drivLoFreq'],IQ=xy_dict_raw[qubit]) for qubit in qlist]
        wdlist = [xy_dict_raw[qubit].mixing(cfg[qubit]['para']['drivLoFreq']) for qubit in qlist]
        wd_tot = functools.reduce((lambda a,b:a+b),wdlist)
        dds_wd_dict.update({qubit:wd_tot for qubit in qlist})

    e_t = []
    for qubit in All_Qubits:
        wd_z_final = z_dict_raw[qubit]
        ##########################################################
        # 处理fluxCH为空时，biasValue通过波形offset设置
        if not bool(cfg.get(qubit).get('inst').get('fluxCH')):
            offset=cfg.get(qubit).get('para').get('biasValue')
            wd_z_final=wd_z_final+offset

        _e_t=[
            (cfg[qubit]['inst']['xySwitchCh'],                            mask_dict[qubit].real),
            (cfg[qubit]['inst']['xyGateChI'] + '.Waveform',               xy_dict[qubit].real),
            (cfg[qubit]['inst']['xyGateChQ'] + '.Waveform',               xy_dict[qubit].imag),
            # (cfg[qubit]['inst']['xyGateChI'] + '.Offset',                 cfg[qubit]['cali']['drivIQcali']['off_I']),
            # (cfg[qubit]['inst']['xyGateChQ'] + '.Offset',                 cfg[qubit]['cali']['drivIQcali']['off_Q']),
            (cfg[qubit]['inst']['zGateCh'] + '.Waveform',                 wd_z_final.real),
        ]
        e_t.extend(_e_t)

    for qubit,dds_wd in dds_wd_dict.items():
        _e_t=[
            (cfg[qubit]['inst']['DDS_Ch'] + '.Waveform',                  dds_wd.real),
        ]
        e_t.extend(_e_t)
    return e_t

class gateMap_set(setClassTemplate):
    
    setting_template={
        'gateMap':{},
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        self.config_init=config
        self.setting_init=setting
        self.um=Umanager
        self.gateeditor=GateEditor(config)

        ##############################################################
        All_Qubits = config.get('Chip').get('All_Qubits',[])
        ##############################################################
        # 处理共用同一个XY激励线的情况，初始化时计算共用一个XY通道的比特字典
        xyGateChI_dict = {}
        for qubit in All_Qubits:
            xyGateChI = config[qubit]['inst']['xyGateChI']
            if xyGateChI:
                if xyGateChI in xyGateChI_dict.keys():
                    xyGateChI_dict[xyGateChI].append(qubit)
                else:
                    xyGateChI_dict[xyGateChI] = [qubit]
        self.xyGateChI_dict=xyGateChI_dict
        # 处理共用同一个DDS通道XY激励线的情况，初始化时计算共用一个XY通道的比特字典
        DDS_Ch_dict = {}
        for qubit in All_Qubits:
            DDS_Ch = config[qubit]['inst']['DDS_Ch']
            if DDS_Ch:
                if DDS_Ch in DDS_Ch_dict.keys():
                    DDS_Ch_dict[DDS_Ch].append(qubit)
                else:
                    DDS_Ch_dict[DDS_Ch] = [qubit]
        self.DDS_Ch_dict=DDS_Ch_dict
        ################################################################
        self.deps_keys_dict=dict(
            ADC = ADC_deps_func(config),
            Demod = Demod_deps_func(config),
            probLoCh = probLoCh_deps_func(config),
            probAWG = probAWG_deps_func(config),
            fluxCH = fluxCH_deps_func(config),
            mwDrivSour = mwDrivSour_deps_func(config),
            XYZ = XYZ_deps_func(config),
            IQcali_offset = IQcali_offset_deps_func(config)
        )
        self.ALL_deps_keys = functools.reduce((lambda a,b: a|b),self.deps_keys_dict.values())

    def exp_table(self,cfg,st,key_changed=None):
        key_changed = self.ALL_deps_keys if key_changed is None else set(key_changed)
        e_t_ADC = set_ADC_table(cfg,st) if key_changed&self.deps_keys_dict['ADC'] else []
        e_t_Demod = set_Demod_table(cfg,st) if key_changed&self.deps_keys_dict['Demod'] else []
        e_t_probLoCh = set_probLoCh_table(cfg,st) if key_changed&self.deps_keys_dict['probLoCh'] else []
        e_t_probAWG = set_probAWG_table(cfg,st) if key_changed&self.deps_keys_dict['probAWG']  else []
        e_t_fluxCH = set_fluxCH_table(cfg,st) if key_changed&self.deps_keys_dict['fluxCH'] else []
        e_t_mwDrivSour = set_mwDrivSour_table(cfg,st) if key_changed&self.deps_keys_dict['mwDrivSour'] else []
        e_t_IQcali_offset = set_IQcali_offset_table(cfg,st) if key_changed&self.deps_keys_dict['IQcali_offset'] else []
        e_t_XYZ = set_XYZ_table(cfg,st,self.gateeditor,self.xyGateChI_dict,self.DDS_Ch_dict) if key_changed&self.deps_keys_dict['XYZ'] else []

        e_t = e_t_ADC + e_t_Demod + e_t_probLoCh + e_t_probAWG + e_t_fluxCH + e_t_mwDrivSour + e_t_IQcali_offset + e_t_XYZ
        return e_t



def acstarkpulse_wd_func(cfg, st):
    wdLen=cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    probT0=cfg['ADC_Meas']['global']['timeSeq']['probT0']

    acstarkpulse_qubit = st['acstarkpulse']['qubit']
    acstarkpulse_width = st['acstarkpulse']['width']
    acstarkpulse_freq = st['acstarkpulse']['freq']
    acstarkpulse_amp = st['acstarkpulse']['amp']
    acstarkpulse_gap = st['acstarkpulse']['gap']

    scale_Q=cfg[acstarkpulse_qubit]['cali']['probIQcali']['scale_Q']
    phase_Q=cfg[acstarkpulse_qubit]['cali']['probIQcali']['phase_Q']
    DelayM = cfg[acstarkpulse_qubit]['cali']['Delay']['M']
    PROB=cfg[acstarkpulse_qubit]['inst']['ADC_PROB']
    sr=cfg['ADC_Meas'][PROB]['para']['sRate']

    # acstarkpulse_wd_raw=WD.vIQmixer.carry_wave(acstarkpulse_freq,IQ=WD.DC(acstarkpulse_width,sr)*acstarkpulse_amp,phase=0,Q_scale=scale_Q,Q_degree=phase_Q)
    acstarkpulse_wd_raw=(WD.DC(acstarkpulse_width,sr)*acstarkpulse_amp).mixing(acstarkpulse_freq,phase=0,Q_scale=scale_Q,Q_phase=phase_Q)
    acstarkpulse_wd=acstarkpulse_wd_raw.setLen(wdLen)>>(probT0-acstarkpulse_gap-acstarkpulse_width+DelayM)
    return acstarkpulse_wd
