# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio

import QOS.Gate.wavedata as WD
from QOS.Gate.wavedata import A,vIQmixer

from QOS.Register import config_template
from QOS.Frame import setClassTemplate
from QOS.Exceptions import QOSException

__all__ = [
    'IQcali_set','IQcali_set_new'
]

class IQcali_set(setClassTemplate):
    
    setting_template={
        'LO_CH':'MW.CH1',
        'loFreq':6.45e9,
        'loPower':10,
        'loOutput':'ON',

        'AWG_I':'AWG.CH1',
        'AWG_I_Amp':0.75,
        'AWG_I_Off':0,
        'I_Amp':0.8,
        'switch_ch':'AWG.CH7',

        'AWG_Q':'AWG.CH2',
        'AWG_Q_Amp':0.75,
        'AWG_Q_Off':0,
        'Q_Amp_factor':1,

        'carryFreq':50e6,
        'phase_shift':0, #角度
        'width':100e-6,
        'sRate':2.5e9,
    }
    config_template={}

    def wd_IQcali(self,cfg,st):
        carryFreq=st['carryFreq']
        width,sRate=st['width'],st['sRate']
        phase_shift=st['phase_shift']
        I_Amp=st['wd_I_Amp']
        Q_factor=st['wd_Q_factor']
        wd_I_Off=st['wd_I_Off']
        wd_Q_Off=st['wd_Q_Off']


        # wd_i=WD.Cos(carryFreq*2*np.pi,0,width,sRate)*I_Amp
        # wd_q=WD.Sin(carryFreq*2*np.pi,phase_shift/180*np.pi,width,sRate)*I_Amp*Q_Amp_factor
        IQ_raw = I_Amp*WD.DC(80e-6,sRate).setLen(width)>>1e-6
        # IQ_final = vIQmixer.carry_wave(carryFreq,IQ=IQ_raw,Q_scale=Q_factor,Q_degree=phase_shift)
        IQ_final = IQ_raw.mixing(carryFreq,Q_scale=Q_factor,Q_phase=phase_shift)
        wd_switch=A.wdMask(IQ_final,0.5e-6)
        IQ_final=IQ_final+(wd_I_Off+1j*wd_Q_Off)
        return IQ_final,wd_switch

    def exp_table(self,cfg,st,**kw):
        IQ_final,wd_switch=self.wd_IQcali(cfg,st)
        e_t=[
            (st.get('LO_CH') + '.Frequency',                st.get('loFreq')),
            (st.get('LO_CH') + '.Power',                    st.get('loPower')),
            (st.get('LO_CH') + '.Output',                   st.get('loOutput')),

            (st.get('AWG_I') + '.Amplitude',                st.get('AWG_I_Amp')),
            (st.get('AWG_I') + '.Offset',                   st.get('AWG_I_Off')),
            (st.get('AWG_Q') + '.Amplitude',                st.get('AWG_Q_Amp')),
            (st.get('AWG_Q') + '.Offset',                   st.get('AWG_Q_Off')),

            (st.get('switch_ch'),                           wd_switch.real),
            (st.get('AWG_I') + '.Waveform',                 IQ_final.real),
            (st.get('AWG_Q') + '.Waveform',                 IQ_final.imag),
        ]
        return e_t
        
class IQcali_set_new(setClassTemplate):
    
    setting_template={
        # 'AWG_I_Amp':0.75,
        # 'AWG_Q_Amp':0.75,

        'qubit':'Q8',
        'cali_mode':'drive',# readout/drive
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        self.config_init=config
        self.setting_init=setting
        self.um=Umanager
        
        self.qubit = qubit = setting['qubit']
        self.PROB = PROB = config[qubit]['inst']['ADC_PROB']
        self.cali_mode = cali_mode = setting['cali_mode']
        if cali_mode in ['readout']:
            self.LO_CH = config['ADC_Meas'][PROB]['inst']['probLoCh']
            self.AWG_I = config['ADC_Meas'][PROB]['inst']['probChI']
            self.AWG_Q = config['ADC_Meas'][PROB]['inst']['probChQ']
            self.switch_ch = config['ADC_Meas'][PROB]['inst']['probSwitchCh']
        elif cali_mode in ['drive']:
            self.LO_CH = config[qubit]['inst']['mwDrivSour']
            self.AWG_I = config[qubit]['inst']['xyGateChI']
            self.AWG_Q = config[qubit]['inst']['xyGateChQ']
            self.switch_ch = config[qubit]['inst']['xySwitchCh']
        else:
            raise QOSException(f'cali_mode not support: {cali_mode}')

    def wd_IQcali(self,cfg,st):
        cali_mode,qubit,PROB = self.cali_mode,self.qubit,self.PROB
        width = cfg['ADC_Meas']['global']['timeSeq']['wdLen']
        if cali_mode in ['readout']:
            # I_Amp=cfg[qubit]['para']['probCarryScale']
            I_Amp=0.5
            sRate=cfg['ADC_Meas'][PROB]['para']['sRate']
            carryFreq=cfg[qubit]['para']['probCarryFreq']
            Q_factor=cfg[qubit]['cali']['probIQcali']['scale_Q']
            phase_shift=cfg[qubit]['cali']['probIQcali']['phase_Q']
            off_I_wd=cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I_wd']
            off_Q_wd=cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q_wd']
        elif cali_mode in ['drive']:
            I_Amp=0.5
            sRate=cfg[qubit]['gate']['sRate']['XY']
            carryFreq=cfg[qubit]['para']['drivCarryFreq']
            Q_factor=cfg[qubit]['cali']['drivIQcali']['scale_Q']
            phase_shift=cfg[qubit]['cali']['drivIQcali']['phase_Q']
            off_I_wd=cfg[qubit]['cali']['drivIQcali']['off_I_wd']
            off_Q_wd=cfg[qubit]['cali']['drivIQcali']['off_Q_wd']
        else:
            raise QOSException(f'cali_mode not support: {cali_mode}')

        IQ_raw = I_Amp*WD.DC(width*0.8,sRate).setLen(width)>>1e-6
        IQ_final = IQ_raw.mixing(carryFreq,Q_scale=Q_factor,Q_phase=phase_shift)
        IQ_final=IQ_final+(off_I_wd+1j*off_Q_wd)
        wd_switch=WD.A.wdMask(IQ_final,0.5e-6)
        return IQ_final,wd_switch

    def exp_table(self,cfg,st,**kw):
        cali_mode,qubit,PROB = self.cali_mode,self.qubit,self.PROB
        IQ_final,wd_switch=self.wd_IQcali(cfg,st)
        if cali_mode in ['readout']:
            e_t=[
                (self.LO_CH + '.Frequency',                cfg['ADC_Meas'][PROB]['para']['probLoFreq']),
                (self.LO_CH + '.Power',                    cfg['ADC_Meas'][PROB]['para']['probLoFreq']),
                (self.LO_CH + '.Output',                   'ON'),

                # (self.AWG_I + '.Amplitude',                st.get('AWG_I_Amp')),
                (self.AWG_I + '.Offset',                   cfg['ADC_Meas'][PROB]['cali']['off_I']),
                # (self.AWG_Q + '.Amplitude',                st.get('AWG_Q_Amp')),
                (self.AWG_Q + '.Offset',                   cfg['ADC_Meas'][PROB]['cali']['off_Q']),

                (self.switch_ch,                           wd_switch.real),
                (self.AWG_I + '.Waveform',                 IQ_final.real),
                (self.AWG_Q + '.Waveform',                 IQ_final.imag),
            ]
        elif cali_mode in ['drive']:
            e_t=[
                (self.LO_CH + '.Frequency',                cfg[qubit]['para']['drivLoFreq']),
                (self.LO_CH + '.Power',                    cfg[qubit]['para']['drivLoPower']),
                (self.LO_CH + '.Output',                   'ON'),

                # (self.AWG_I + '.Amplitude',                st.get('AWG_I_Amp')),
                (self.AWG_I + '.Offset',                   cfg[qubit]['cali']['drivIQcali']['off_I']),
                # (self.AWG_Q + '.Amplitude',                st.get('AWG_Q_Amp')),
                (self.AWG_Q + '.Offset',                   cfg[qubit]['cali']['drivIQcali']['off_Q']),

                (self.switch_ch,                           wd_switch.real),
                (self.AWG_I + '.Waveform',                 IQ_final.real),
                (self.AWG_Q + '.Waveform',                 IQ_final.imag),
            ]
        else:
            raise QOSException(f'cali_mode not support: {cali_mode}')
        return e_t
    
    # def set_func(self, cfg=None, st=None, **kw):
    #     super().set_func(cfg, st, **kw)
    #     awg_handle, ch = self.um._get_handle_ch(self.AWG_I)
    #     awg_handle.da_trigger_enable(awg_handle.da_id)  # 国盾设备专


        