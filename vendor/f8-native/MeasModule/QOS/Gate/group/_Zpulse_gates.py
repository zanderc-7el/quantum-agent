# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .group_base import BaseGateGroup, _hash_para
from ..ctrlseq.cSeq_func import Zpulse_cSeq, Blank_cSeq
from QOS.Exceptions import QOSException
import numpy as np
import re
import logging
log = logging.getLogger(__name__)


class Zpulse_gates(BaseGateGroup):
    name = 'Zpulse_gates'

    def __init__(self, shape='DC', sRate=2e9,):
        super().__init__()
        self.renew(shape=shape, sRate=sRate)

    def renew(self, shape='DC', sRate=2e9):
        ''''''
        self.para = dict(shape=shape, sRate=sRate)

    @staticmethod
    def is_contain(index=None):
        return any([re.match(pat, index) for pat in ['Blank_', 'Sleep_', 'Zpulse_', 'Rz_']]) or (index in ['Z', 'Z/2', '-Z/2', 'S', '-S', 'T', '-T']) or (index.count(':'))

    def gate_width(self, index=None):
        if any([re.match(pat, index) for pat in ['Rz_']]) or (index in ['Z', 'Z/2', '-Z/2', 'S', '-S', 'T', '-T']) or index.count(':'):
            return 0
        elif any([re.match(pat, index) for pat in ['Blank_', 'Sleep_', 'Zpulse_', ]]):
            gtype, *p = index.split('_')
            width = float(p[0])
            return width

    def gate(self, index='Blank_1e-6'):
        '''index: Blank_width / Zpulse_width_amp / Rz_phase / (Z/S/-S) / 对齐锚点(以':'开始)'''

        convert_dict = {'Z': f'Rz_{np.pi}',
                        'Z/2': f'Rz_{np.pi/2}', '-Z/2': f'Rz_{-np.pi/2}',
                        'S': f'Rz_{np.pi/2}', '-S': f'Rz_{-np.pi/2}',
                        'T': f'Rz_{np.pi/4}', '-T': f'Rz_{-np.pi/4}'}
        if index in convert_dict.keys():
            index = convert_dict[index]
        if index.count(':'):
            index = 'Blank_0'

        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            gtype, *p = index.split('_')
            if gtype in ['Blank', 'Sleep']:
                width = float(p[0])
                cSeq = Blank_cSeq(width, self.para['sRate'])
            elif gtype in ['Zpulse']:
                width, zamp = float(p[0]), float(p[1])
                cSeq = Zpulse_cSeq(
                    width, self.para['sRate'], zamp=zamp, shape=self.para['shape'])
            elif gtype in ['Rz']:
                phase_in_arc = float(p[0])
                cSeq = Blank_cSeq(0, self.para['sRate'])
                # NOTE: phase是弧度制；经过测试，确定这里使用正号（在累计相位的位置改为了负号）
                cSeq.phase = phase_in_arc
            else:
                raise QOSException(f'{index} not in Zpulse_gates !')
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq
