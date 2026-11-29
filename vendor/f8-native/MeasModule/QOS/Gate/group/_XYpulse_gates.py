# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2023/12/28

from .group_base import BaseGateGroup, _hash_para
from ..ctrlseq.cSeq_func import XYpulse_cSeq, Blank_cSeq
from ._U_gates import gen_U_cSeq
from QOS.Exceptions import QOSException
import numpy as np
import re
import logging
log = logging.getLogger(__name__)


class XYpulse_gates(BaseGateGroup):
    name = 'XYpulse_gates'

    def __init__(self, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
                 lambda1=0, Delta2=200e6, detuning=0, use_drag=False, shape_kw=None, **kw):
        '''
        参考U_gates
        '''
        super().__init__()
        self.renew(z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
                   lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, shape_kw=shape_kw, **kw)

    def renew(self, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
              lambda1=0, Delta2=200e6, detuning=0, use_drag=False, shape_kw=None, **kw):
        ''''''
        self.para = dict(
            z_amp=z_amp,
            buff=buff,
            shape=shape,
            sRate=sRate,
            lambda1=lambda1,
            Delta2=Delta2,
            detuning=detuning,
            use_drag=use_drag,
            shape_kw=shape_kw
        )

    @staticmethod
    def is_contain(index=None):
        return any([re.match(pat, index) for pat in ['XYpulse_', 'Upulse_']])

    def gate_width(self, index=None):
        gtype, *p = index.split('_')
        if gtype in ['XYpulse']:
            width = float(p[0])
        elif gtype in ['Upulse']:
            width = self.para['pi_len']+self.para['buff']
        else:
            raise QOSException()
        return width

    def gate(self, index='XYpulse_20e-9_0.5_0'):
        '''index: 
            XYpulse_width_amp/XYpulse_width_amp_phi: 无DRAG的波形
            Upulse_width_amp/Upulse_width_amp_phi: 使用Ugates参数
            phi:角度制
        '''
        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            gtype, *p = index.split('_')
            if len(p)==2:
                p = (*p, 0) #省略phi的情况下，默认phi=0
            width, xyamp, phi = float(p[0]), float(p[1]), float(p[2])
            if gtype in ['XYpulse']:
                sRate=self.para['sRate'] 
                _xyamp=xyamp*np.exp(1j*phi/180*np.pi)
                shape=self.para['shape']
                cSeq = XYpulse_cSeq(width, sRate, _xyamp, shape)
            elif gtype in ['Upulse']:
                z_amp=self.para['z_amp'],
                buff=self.para['buff'],
                shape=self.para['shape'],
                sRate=self.para['sRate'],
                lambda1=self.para['lambda1'],
                Delta2=self.para['Delta2'],
                detuning=self.para['detuning'],
                use_drag=self.para['use_drag'],
                shape_kw=self.para['shape_kw']
                cSeq = gen_U_cSeq(phi, 180, pi_len=width, pi_amp=xyamp, z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
               lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, shape_kw=shape_kw)
                pass
            else:
                raise QOSException()
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq
