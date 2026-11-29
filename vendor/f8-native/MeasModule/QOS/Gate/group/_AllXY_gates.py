# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .group_base import BaseGateGroup, _hash_para
from ._XY_gates import XY_gates
from ..ctrlseq import concatenate_cSeqList
import re
import logging
log = logging.getLogger(__name__)


class AllXY_gates(BaseGateGroup):
    name = 'AllXY_gates'
    indexlist_AllXY_singlequbit = [
        ['I', 'I'],
        ['X', 'X'],
        ['Y', 'Y'],
        ['X', 'Y'],
        ['Y', 'X'],

        ['X/2', 'I'],
        ['Y/2', 'I'],
        ['X/2', 'Y/2'],
        ['Y/2', 'X/2'],
        ['X/2', 'Y'],
        ['Y/2', 'X'],
        ['X', 'Y/2'],
        ['Y', 'X/2'],
        ['X/2', 'X'],
        ['X', 'X/2'],
        ['Y/2', 'Y'],
        ['Y', 'Y/2'],

        ['X', 'I'],
        ['Y', 'I'],
        ['X/2', 'X/2'],
        ['Y/2', 'Y/2'],
    ]

    def __init__(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
                 lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None, xy_gates=None,):
        '''参考XY_gates的参数含义'''
        super().__init__()

        self.xy_gates = XY_gates() if xy_gates is None else xy_gates
        self.renew(pi_len=pi_len, pi_amp=pi_amp, z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
                   lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, use_decompos=use_decompos, shape_kw=shape_kw, Y_shift=Y_shift, half_pi_amp=half_pi_amp)

    def renew(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
              lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None, Y_shift=0, half_pi_amp=None,):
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
        self.para = dict(**xy_kw)

    @staticmethod
    def is_contain(index=None):
        return bool(re.match('AllXY_', index) or re.match('DRAG_', index))

    def gate_width(self, index=None):
        trans_dict = {'DRAG_2': 'AllXY_12', 'DRAG_1': 'AllXY_11', }
        if index in trans_dict.keys():
            index = trans_dict[index]
        AllXY_n = int(index.split('_')[1])
        g_list = self.indexlist_AllXY_singlequbit[AllXY_n]
        g_len_list = [self.xy_gates.gate_width(idx) for idx in g_list]
        return sum(g_len_list)

    def gate(self, index='AllXY_0'):
        '''index: AllXY_0, AllXY_1, ... , AllXY_20'''
        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        trans_dict = {'DRAG_2': 'AllXY_12', 'DRAG_1': 'AllXY_11', }
        if index in trans_dict.keys():
            index = trans_dict[index]

        if cSeq is None:
            AllXY_n = int(index.split('_')[1])
            xy_list = [self.xy_gates.gate(
                index=xy_idx) for xy_idx in self.indexlist_AllXY_singlequbit[AllXY_n]]
            cSeq = concatenate_cSeqList(xy_list)
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq
