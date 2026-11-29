# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .group_base import BaseGateGroup, _hash_para
from ._XY_gates import XY_gates
from ..ctrlseq.cSeq_func import Blank_cSeq
from QOS.Exceptions import QOSException
import re
import numpy as np
import logging
log = logging.getLogger(__name__)


class Exp_gates(BaseGateGroup):
    name = 'Exp_gates'

    def __init__(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
                 lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None,
                 time=0, rotation=0, xy_gates=None,):
        '''
        Parameter: 
            pi_len,pi_amp,z_amp: 分别为π脉冲的长度、幅度以及Z调制（默认方波）的幅度
            buff: 门的总长度为pi_len+buff, π脉冲两侧延展 buff/2 空白长度，Z调制脉冲宽度等于总长度
            shape: π脉冲的波形，本模块base.Shape中定义的wd func
            sRate: 单数字(xy与z共用采样率)或两元素列表元组(第一个为xyCH的采样率，第二个为zCH采样率)
        '''
        super().__init__()

        self.xy_gates = XY_gates() if xy_gates is None else xy_gates
        self.renew(pi_len=pi_len, pi_amp=pi_amp, z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
                   lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, use_decompos=use_decompos, shape_kw=shape_kw, Y_shift=Y_shift, half_pi_amp=half_pi_amp,
                   time=time, rotation=rotation)

    def renew(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
              lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None,
              time=0, rotation=0):
        ''''''
        xy_kw = dict(
            pi_len=pi_len,
            pi_amp=pi_amp,
            z_amp=z_amp,
            buff=buff,
            shape=shape,
            sRate=sRate,
            lambda1=lambda1,
            Delta2=Delta2,
            detuning=detuning,
            use_drag=use_drag,
            use_decompos=use_decompos,
            shape_kw=shape_kw,
            Y_shift=Y_shift,
            half_pi_amp=half_pi_amp,
        )
        self.xy_gates.renew(**xy_kw)

        _kw = dict(
            time=time,
            rotation=rotation,
        )
        self.para = dict(**xy_kw, **_kw)

    @staticmethod
    def is_contain(index=None):
        return any([re.match(pat, index) for pat in ['CP_', 'CPMG_', 'UDD_']]) or (index in ['Rabi', 'T1', 'Ramsey', 'Echo'])

    def gate_width(self, index=None):
        convert_dict = {
            'Ramsey': 'CP_0',
            'Echo': 'CP_1',
        }
        index = convert_dict.get(index) if index in convert_dict else index
        time = self.para['time']
        X_len = self.xy_gates.gate_width('X')
        X2_len = self.xy_gates.gate_width('X/2')
        if index in ['Rabi']:
            return X_len
        elif index in ['T1']:
            return X_len+time
        else:
            gtype, num = index.split('_')
            n = int(num)
            return X_len*n + X2_len*2 + time

    def gate(self, index='Rabi'):
        '''通过给定的索引和相关参数，产生相应的波形脉冲；
        index : Rabi/T1/Ramsey/Echo/CP_n/CPMG_n/UDD_n
        '''
        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            convert_dict = {
                'Ramsey': 'CP_0',
                'Echo': 'CP_1',
                'Ramsey_ef': 'CP_2',
            }
            index = convert_dict.get(index) if index in convert_dict else index

            if index in ['Rabi']:
                cSeq = self.xy_gates.gate(index='X')
            elif index in ['T1']:
                cSeq_pi = self.xy_gates.gate(index='X')
                cSeq_decay = Blank_cSeq(self.para['time'], cSeq_pi.sRate)
                cSeq = cSeq_pi | cSeq_decay
            elif any([re.match(pat, index) for pat in ['CP_', 'CPMG_', 'UDD_']]):
                gtype, num = index.split('_')
                n = int(num)
                if gtype in ['CP']:
                    cSeq_pi = self.xy_gates.gate(index='X')
                elif gtype in ['CPMG', 'UDD']:
                    cSeq_pi = self.xy_gates.gate(index='Y')
                cSeq_halfpi = self.xy_gates.gate(index='X/2')

                time = self.para['time']
                rotation = self.para['rotation']
                phase_factor = np.exp(1j*2*np.pi*rotation*time)
                sRate = cSeq_pi.sRate

                if n == 0:
                    b = Blank_cSeq(time, sRate)
                    cSeq = cSeq_halfpi | b | (cSeq_halfpi*(phase_factor, 1))
                elif gtype == 'UDD':
                    cSeq = cSeq_halfpi
                    for j in range(1, n+1):
                        gap = np.sin(np.pi*j/(2*n+2)) ** 2 - \
                            np.sin(np.pi*(j-1)/(2*n+2)) ** 2
                        cSeq = cSeq | Blank_cSeq(time * gap, sRate) | cSeq_pi
                    j += 1
                    gap = np.sin(np.pi*j/(2*n+2)) ** 2 - \
                        np.sin(np.pi*(j-1)/(2*n+2)) ** 2
                    cSeq = cSeq | Blank_cSeq(
                        time * gap, sRate) | (cSeq_halfpi*(phase_factor, 1))
                else:
                    dt_half = time/n/2
                    b = Blank_cSeq(dt_half, sRate)
                    cSeq = cSeq_halfpi | (b | cSeq_pi | b) ^ n | (
                        cSeq_halfpi*(phase_factor, 1))
            else:
                raise QOSException(f'{index} not in Exp_gates !')
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq
