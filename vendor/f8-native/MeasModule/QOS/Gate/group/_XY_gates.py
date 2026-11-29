# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .group_base import BaseGateGroup, _hash_para
from ._U_gates import U_gates
import re
import logging
log = logging.getLogger(__name__)


class XY_gates(BaseGateGroup):
    name = 'XY_gates'

    def __init__(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
                 lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None, u_gates=None,):
        '''
        Parameter: 
            pi_len,pi_amp,z_amp: 分别为π脉冲的长度、幅度以及Z调制（默认方波）的幅度
            buff: 门的总长度为pi_len+buff, π脉冲两侧延展 buff/2 空白长度，Z调制脉冲宽度等于总长度
            shape: π脉冲的波形，本模块base.Shape中定义的wd func
            sRate: 单数字(xy与z共用采样率)或两元素列表元组(第一个为xyCH的采样率，第二个为zCH采样率)
        '''
        super().__init__()
        self.u_gates = U_gates() if u_gates is None else u_gates
        self.renew(pi_len=pi_len, pi_amp=pi_amp, z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
                   lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, use_decompos=use_decompos, shape_kw=shape_kw, Y_shift=Y_shift, half_pi_amp=half_pi_amp)

    def renew(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
              lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None):
        ''''''
        ug_kw = dict(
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
        )
        self.u_gates.renew(**ug_kw)

        if half_pi_amp is not None:
            hf_pi_shift = half_pi_amp/pi_amp*180-90
        else:
            hf_pi_shift = 0
        _U_index = {
            'I':    (0,             0),  # 'U_0_0',
            'X':    (0,             180),  # 'U_0_180',
            'Y':    (90+Y_shift,    180),  # f'U_{90+Y_shift}_180',
            '-X':    (0,             -180),  # 'U_0_180',
            '-Y':    (90+Y_shift,    -180),  # f'U_{90+Y_shift}_180',
            # f'U_0_{90+hf_pi_shift}',
            'X/2':  (0,             90+hf_pi_shift),
            # f'U_0_-{90+hf_pi_shift}',
            '-X/2': (0,             -(90+hf_pi_shift)),
            # f'U_{90+Y_shift}_{90+hf_pi_shift}',
            'Y/2':  (90+Y_shift,    90+hf_pi_shift),
            # f'U_{90+Y_shift}_-{90+hf_pi_shift}',
            '-Y/2': (90+Y_shift,    -(90+hf_pi_shift)),
        }
        U_index = {k: f'U_{phi}_{theta}' for k,
                   (phi, theta) in _U_index.items()}
        self.para = dict(**ug_kw, Y_shift=Y_shift,
                         half_pi_amp=half_pi_amp, U_index=U_index)

    @staticmethod
    def is_contain(index=None):
        return index in ['I', 'X', 'Y', '-X', '-Y', 'X/2', '-X/2', 'Y/2', '-Y/2']

    def gate_width(self, index=None):
        u_index = self.para['U_index'][index]
        return self.u_gates.gate_width(u_index)

    def gate(self, index='X'):
        '''通过给定的索引和相关参数，产生相应的波形脉冲；
        index : I,X,Y,X/2,-X/2,Y/2,-Y/2
        '''
        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            u_index = self.para['U_index'][index]
            cSeq = self.u_gates.gate(index=u_index)

            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq
