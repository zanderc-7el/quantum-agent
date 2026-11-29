# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
from copy import deepcopy
import functools

from QOS.Gate.wavedata import ShapeIndex

__all__ = [
    'CtrlSequence', 'Pulse', 'concatenate_cSeqList', 'superposed_cSeqList'
]


def Pulse(paramDict):
    '''根据参数字典产生一个wd脉冲

    paramDict: 字典，格式如下：
        {
            'shape':'xxxx',
            'amp':1,

            'width':50e-9,
            'sRate':1e9,
            ## other kw
        }
    Return: 返回一个Wavedata实例
    '''
    kw = deepcopy(paramDict)
    shape = kw.pop('shape')
    amp = kw.pop('amp')
    wdfunc = ShapeIndex(shape)
    pulse = amp*wdfunc(**kw)
    return pulse


class CtrlSequence(object):
    '''
    参数字典（gateDict）的格式
    {
        ### X,Y为这两个通道的分别独立设置的参数，
        ### XY为以复数形式同时设置这两个通道，优先使用 XY
        'X':{
            'shape':'xxxx',
            'amp':1,
            'width':50e-9,
            'sRate':1e9,
            ## other kw
        },
        'Y':{
            'shape':'xxxx',
            'amp':1,
            'width':50e-9,
            'sRate':1e9,
            ## other kw
        },
        ### 如果有关键词'XY', 优先使用 XY 参数字典
        'XY':{ 
            'shape':'xxxx',
            'amp':1,
            'width':50e-9,
            'sRate':1e9,
            ## other kw
        },
        'Z':{
            'shape':'xxxx',
            'amp':1,
            'width':50e-9,
            'sRate':1e9,
            ## other kw
        },
    }
    '''

    def __init__(self, xyCH, zCH, phase=0, info=None):
        '''由三个通道的wd实例初始化, phase是弧度制'''
        # assert xyCH.len == zCH.len, 'xyCH length (%e) not equal to zCH (%e)' % (
        #     xyCH.len, zCH.len)
        self.xyCH = xyCH
        self.zCH = zCH
        self.phase = phase
        self.info = {'start_time': 0} if info is None else info

    @property
    def xCH(self):
        return self.xyCH.I()

    @property
    def yCH(self):
        return self.xyCH.Q()

    @property
    def len(self):
        return self.xyCH.len

    @property
    def sRate(self):
        sRate_xy, sRate_z = self.xyCH.sRate, self.zCH.sRate
        _sRate = sRate_xy if sRate_xy == sRate_z else (sRate_xy, sRate_z)
        return _sRate

    @staticmethod
    def generate_xyz(gateDict):
        if gateDict.get('XY', None):
            xyCH = Pulse(gateDict['XY'])
        else:
            xCH = Pulse(gateDict['X'])
            yCH = Pulse(gateDict['Y'])
            xyCH = xCH+1j*yCH
        zCH = Pulse(gateDict['Z'])
        return xyCH, zCH

    @classmethod
    def init(cls, gateDict):
        xyCH, zCH = cls.generate_xyz(gateDict)
        return cls(xyCH, zCH)

    def __pos__(self):
        '''正 +cSeq'''
        return self

    def __neg__(self):
        '''负 -cSeq'''
        cSeq = self.__class__(-self.xyCH, -self.zCH)
        return cSeq

    def __add__(self, other):
        '''加 cSeq+o
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        if isinstance(other, CtrlSequence):
            xyCH = self.xyCH+other.xyCH
            zCH = self.zCH+other.zCH
        else:
            assert len(other) == 2, f'加法运算的 {other} 不符合规范！'
            v_xy, v_z = other
            xyCH = self.xyCH+v_xy
            zCH = self.zCH+v_z
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __radd__(self, other):
        '''加 o+cSeq
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        return self+other

    def __sub__(self, other):
        '''减 cSeq-o
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        if isinstance(other, CtrlSequence):
            xyCH = self.xyCH-other.xyCH
            zCH = self.zCH-other.zCH
        else:
            assert len(other) == 2, f'减法运算的 {other} 不符合规范！'
            v_xy, v_z = other
            xyCH = self.xyCH-v_xy
            zCH = self.zCH-v_z
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __rsub__(self, other):
        '''减 o-cSeq
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        return other + (-self)

    def __mul__(self, other):
        '''乘 cSeq*o
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        if isinstance(other, CtrlSequence):
            xyCH = self.xyCH*other.xyCH
            zCH = self.zCH*other.zCH
        else:
            assert len(other) == 2, f'乘法运算的 {other} 不符合规范！'
            v_xy, v_z = other
            xyCH = self.xyCH*v_xy
            zCH = self.zCH*v_z
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __rmul__(self, other):
        '''乘 o*cSeq 波形值相乘
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        return self*other

    def __truediv__(self, other):
        '''除 cSeq/o
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        if isinstance(other, CtrlSequence):
            xyCH = self.xyCH/other.xyCH
            zCH = self.zCH/other.zCH
        else:
            assert len(other) == 2, f'除法运算的 {other} 不符合规范！'
            v_xy, v_z = other
            xyCH = self.xyCH/v_xy
            zCH = self.zCH/v_z
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __rtruediv__(self, other):
        '''除 v/cSeq 波形值相除
        other: 是cSeq，或者是一个二元素的元组、列表或者序列
        '''
        if isinstance(other, CtrlSequence):
            xyCH = other.xyCH/self.xyCH
            zCH = other.zCH/self.zCH
        else:
            assert len(other) == 2, '只能加一个二元素的元组、列表或者序列，分别加到xyCH/zCH ！'
            v_xy, v_z = other
            xyCH = v_xy/self.xyCH
            zCH = v_z/self.zCH
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __or__(self, other):
        '''或 cSeq|other 串联门序列'''
        assert isinstance(other, CtrlSequence)
        xyCH = self.xyCH | (other.xyCH*np.exp(-1j*self.phase))
        zCH = self.zCH | other.zCH
        phase = self.phase + other.phase
        cSeq = self.__class__(xyCH, zCH, phase)
        return cSeq

    def __xor__(self, n):
        '''异或 cSeq^n 串联n个门序列，n<=0时输出空门序列'''
        n = np.around(n).astype(int)
        xyCH = self.xyCH ^ n
        zCH = self.zCH ^ n
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __rshift__(self, t):
        '''右移 cSeq>>t 长度不变'''
        if isinstance(t, (int, float)):
            t_xy, t_z = t, t
        elif isinstance(t, (list, tuple, np.ndarray)):
            t = np.array(t)
            assert len(t) < 3, 'Shift Parameter Format Error!'
            if len(t) == 1:
                t_xy, t_z = t[0], t[0]
            elif len(t) == 2:
                t_xy, t_z = t[0], t[1]
        xyCH = self.xyCH >> t_xy
        zCH = self.zCH >> t_z
        cSeq = self.__class__(xyCH, zCH)
        return cSeq

    def __lshift__(self, t):
        '''左移 cSeq<<t 长度不变'''
        if isinstance(t, (int, float)):
            t_r = -t
        elif isinstance(t, (list, tuple, np.ndarray)):
            t_r = -np.array(t)
        cSeq = self >> t_r
        return cSeq

    def setLen(self, length):
        xyCH = self.xyCH.setLen(length)
        zCH = self.zCH.setLen(length)
        cSeq = self.__class__(xyCH, zCH)
        return cSeq


# def concatenate_cSeqList(cSeqList):
#     '''串联cSeq列表'''
#     phase_list = [cseq.phase for cseq in cSeqList]  # phase是弧度制
#     phase_cum = np.cumsum(phase_list)
#     _phase_cum = np.append([0], phase_cum[:-1])
#     c_phase = phase_cum[-1]

#     cSeqList2 = (cseq*(np.exp(-1j*phase), 1)
#                  for cseq, phase in zip(cSeqList, _phase_cum))
#     c_cSeq = functools.reduce(lambda a, b: a | b, cSeqList2)

#     c_cSeq = CtrlSequence(c_cSeq.xyCH, c_cSeq.zCH, phase=c_phase)
#     return c_cSeq

def concatenate_cSeqList(cSeqList):
    c_cSeq = functools.reduce(lambda a, b: a | b, cSeqList)
    return c_cSeq


def superposed_cSeqList(cSeqList):
    '''叠加cSeq列表'''
    phase_list = [cseq.phase for cseq in cSeqList]
    phase_sum = np.sum(phase_list)

    c_cSeq = functools.reduce(lambda a, b: a+b, cSeqList)
    c_cSeq = CtrlSequence(c_cSeq.xyCH, c_cSeq.zCH, phase=phase_sum)
    return c_cSeq
