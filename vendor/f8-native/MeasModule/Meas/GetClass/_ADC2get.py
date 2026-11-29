# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio
from functools import lru_cache

# from QOS.Gate.wavedata import A,vIQmixer,Wavedata
from QOS.core import restore_dict
from QOS.Register import config_template
from QOS.Frame import getClassTemplate,setClassTemplate
from QOS.Gate.utils.Exp_cSeq import wd_prob
import QOS.Gate.wavedata as WD
from QOS.Exceptions import QOSException

__all__ = [
    'ADC2get','ADC2PROBset'
]

@lru_cache(None)
def getExpArray(f_list, numOfPoints, weight=None, sampleRate=1e9):
    e = []
    t = np.arange(0, numOfPoints, 1) / sampleRate
    if weight is None:
        weight = np.ones(numOfPoints)
    for f in f_list:
        e.append(weight * np.exp(-1j * 2 * np.pi * f * t))
    return np.asarray(e).T / numOfPoints

# def getState(S, c0, c1, r0, r1):
#     mask = np.all((np.abs(S - c0) < 1.5*r0) + (np.abs(S - c1) < 1.5*r1), axis=1)
#     N = len(c0)
#     S = S[mask,:]
#     S = (1*(np.abs(S - c1) < 1.5*r1)) @ (2**np.arange(N-1, -1, -1))
#     # ret = np.zeros(2**N)
#     # data = np.bincount(S)
#     # ret[:len(data)] = data
#     # return ret
#     return np.bincount(S)

def getState(S, c0, c1, r0, r1):
    N = len(c0)
    S = 1*((np.abs(S - c1)-np.abs(S - c0))<0) @ (2**np.arange(N-1, -1, -1))
    ret = np.zeros(2**N)
    data = np.bincount(S)
    ret[:len(data)] = data
    return ret

class ADC2get(getClassTemplate):
    '''
    '''
    setting_template={
        'currentPROB':'PROB1',

        'mode':'withRef',# withRef/
        'use_cali':True,
    }
    config_template=config_template
    
    def __init__(self,config=None,setting=None,Umanager=None):
        super().__init__(config,setting,Umanager)

        PROB=setting.get('currentPROB')
        self.PROB=PROB
        self.Qubits=config['ADC_Meas'][PROB]['Multi_Readout']['Qubits']
        self.freqList=config['ADC_Meas'][PROB]['Multi_Readout']['carryFreqList']
        self.sr=config['ADC_Meas'][PROB]['para']['ADC_sRate']
        self.dataRange=config['ADC_Meas'][PROB]['para']['dataRange']
        self.bandwidth=config['ADC_Meas'][PROB]['para']['bandwidth']
        self.ADC_CH=config['ADC_Meas'][PROB]['inst']['ADCCh']
        self.mode=setting.get('mode',None)
        self.use_cali=setting.get('use_cali',True)

        self.metadata={
                'zshape':len(self.freqList) if self.mode not in ['singleShot','singleShot_ref'] else 2**len(self.freqList),
                'z_label':['Amplitude'],
                'z_unit':['V'],
                'axis_get':[],
                'axis_unit':[],
            }

    async def start(self):
        prob_set_class=ADC2PROBset(self.config_init,self.setting_init,self.um)
        await prob_set_class.set_func(self.config_init,self.setting_init)
        await asyncio.sleep(2)

    def DataProcess(self, chA, chB, freqList):
        ''''''
        if self.mode is None:
            if len(chA.shape)==2:
                chA, chB = chA.mean(axis=0), chB.mean(axis=0)
            wd_raw=WD.Wavedata(chA+1j*chB,self.sr)
            for wd in WD.A.Demodulation(wd_raw,freqList,bandwidth=self.bandwidth,use_cali=self.use_cali):
                yield wd.setRange(*self.dataRange).mean()
        elif self.mode in ['withRef']:
            if len(chA.shape)==2:
                chA, chB = chA.mean(axis=0), chB.mean(axis=0)
            for f in freqList:
                yield self.demo_ref(chA,chB,f,self.sr)
        elif self.mode in ['original']:
            if len(chA.shape)==2:
                chA, chB = chA.mean(axis=0), chB.mean(axis=0)
            for f in freqList:
                yield self.original(chA,chB,f,self.sr)
        elif self.mode in ['singleshot_avg']:
            chA, chB = chA.mean(axis=0), chB.mean(axis=0)
            for _i,_q in zip(chA, chB):
                yield _i+1j*_q
        else:
            raise QOSException(f'Mode: {self.mode} Error')

    @staticmethod
    def demo_ref(ch1,ch2,modu_freq,sr):
        num_of_points=len(ch1)
        t=np.linspace(1,num_of_points,num_of_points)/sr
        exp_modu=np.exp(1j*2*np.pi*modu_freq*t)
        IQ_sig=np.mean(exp_modu*ch1)
        IQ_ref=np.mean(exp_modu*ch2)
        phase=np.angle(IQ_ref)
        IQ_res=IQ_sig*np.exp(-1j*phase)
        # IQ_res=IQ_sig/IQ_ref
        # print('modufreq:',modu_freq)
        return IQ_res

    @staticmethod
    def original(ch1,ch2,modu_freq,sr):
        e = getExpArray((modu_freq,), ch1.shape[0], sampleRate=sr)

        I, Q = ch1 @ e, ch2 @ e
        return I + 1j * Q

    async def getS(self,cfg,st):
        if self.mode in ['singleshot_avg', 'singleShot', 'singleShot_ref']:
            chA, chB = await self.um.getValue(self.ADC_CH+'.IQ')
        else:
            chA, chB = await self.um.getValue(self.ADC_CH+'.TraceIQ')
        if self.mode in ['singleShot']:
            c0,c1,r0,r1=[],[],[],[]
            for q in self.Qubits:
                d = cfg[q]['cali']['singleShot']
                c0.append(d['c0'])
                c1.append(d['c1'])
                r0.append(d['r0'])
                r1.append(d['r1'])
            c0 = np.asarray(c0)
            c1 = np.asarray(c1)
            r0 = np.asarray(r0)
            r1 = np.asarray(r1)

            S = chA + 1j*chB
            ret = getState(S, c0, c1, r0, r1)
            return ret
        elif self.mode in ['singleShot_ref']:
            c0,c1,r0,r1=[],[],[],[]
            for q in self.Qubits:
                d = cfg[q]['cali']['singleShot']
                c0.append(d['c0'])
                c1.append(d['c1'])
                r0.append(d['r0'])
                r1.append(d['r1'])
            c0 = np.asarray(c0)
            c1 = np.asarray(c1)
            r0 = np.asarray(r0)
            r1 = np.asarray(r1)

            S = chA / chB * np.abs(chB)
            ret = getState(S, c0, c1, r0, r1)
            return ret
        else:
            freqList=cfg['ADC_Meas'][self.PROB]['Multi_Readout']['carryFreqList']
            z = list(self.DataProcess(chA, chB, freqList))
            return np.array(z)

    async def get_func(self,cfg,st,mask_state=True,**kw):
        ''''''
        if mask_state:
            res=await self.getS(cfg,st)
            return res
        else:
            res=np.full(self.metadata['zshape'],np.nan)
            return res


def acstarkpulse_wd_func(cfg, st):
    wdLen=cfg['ADC_Meas']['global']['timeSeq']['wdLen']
    probT0=cfg['ADC_Meas']['global']['timeSeq']['probT0']

    acstarkpulse_qubit = st['acstarkpulse']['qubit']
    acstarkpulse_width = st['acstarkpulse']['width']
    acstarkpulse_freq = st['acstarkpulse']['freq']
    acstarkpulse_amp = st['acstarkpulse']['amp']
    acstarkpulse_gap = st['acstarkpulse']['gap']

    scale_Q=cfg[acstarkpulse_qubit]['cali']['prob_scale_Q']
    phase_Q=cfg[acstarkpulse_qubit]['cali']['prob_phase_Q']
    PROB=cfg[acstarkpulse_qubit]['inst']['ADC_PROB']
    sr=cfg['ADC_Meas'][PROB]['para']['sRate']

    # acstarkpulse_wd_raw=WD.vIQmixer.carry_wave(acstarkpulse_freq,IQ=WD.DC(acstarkpulse_width,sr)*acstarkpulse_amp,phase=0,Q_scale=scale_Q,Q_degree=phase_Q)
    acstarkpulse_wd_raw=(WD.DC(acstarkpulse_width,sr)*acstarkpulse_amp).mixing(acstarkpulse_freq,phase=0,Q_scale=scale_Q,Q_phase=phase_Q)
    acstarkpulse_wd=acstarkpulse_wd_raw.setLen(wdLen)>>(probT0-acstarkpulse_gap-acstarkpulse_width)
    return acstarkpulse_wd

class ADC2PROBset(setClassTemplate):

    setting_template={
        'currentPROB':'PROB1',
    }
    config_template=config_template

    def exp_table(self,cfg,st,**kw):

        PROB=st.get('currentPROB')
        prob_wd,prob_switch,trig_wd=wd_prob(cfg,PROB)

        ###########################################################
        # AC Stark
        if st.get('acstarkpulse',None):
            acstarkpulse_wd=acstarkpulse_wd_func(cfg, st)
            prob_wd=prob_wd+acstarkpulse_wd

        ###############################################################

        e_t=[
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh']+'.Frequency',    cfg['ADC_Meas'][PROB]['para']['probLoFreq']),
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh']+'.Power',        cfg['ADC_Meas'][PROB]['para']['probLoPower']),
            (cfg['ADC_Meas'][PROB]['inst']['probLoCh']+'.Output',       'ON'),
            (cfg['ADC_Meas'][PROB]['inst']['probDAT']+'.ATT',           cfg['ADC_Meas'][PROB]['para']['probAtt']),

            (cfg['ADC_Meas'][PROB]['inst']['ADCTrigCh'],                trig_wd.real),
            (cfg['ADC_Meas'][PROB]['inst']['probSwitchCh'],             prob_switch.real),
            (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Waveform',      prob_wd.real),
            (cfg['ADC_Meas'][PROB]['inst']['probChQ']+'.Waveform',      prob_wd.imag),

            (cfg['ADC_Meas'][PROB]['inst']['probChI']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_I']),
            (cfg['ADC_Meas'][PROB]['inst']['probChQ']+'.Offset',        cfg['ADC_Meas'][PROB]['cali']['probIQcali']['off_Q']),
        ]

        adc_setting=cfg['ADC_Meas'][PROB]['setting']
        ADC_CH=cfg['ADC_Meas'][PROB]['inst']['ADCCh']
        e_t2=[(ADC_CH+'.'+k, v) for k,v in adc_setting.items()]

        e_t.extend(e_t2)
        return e_t