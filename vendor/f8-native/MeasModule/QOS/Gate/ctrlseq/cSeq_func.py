# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from ._CtrlSequence import CtrlSequence

__all__ = ['Blank_cSeq', 'Zpulse_cSeq', 'XYpulse_cSeq']


def Blank_cSeq(width=0, sRate=1):
    if isinstance(sRate, (float, int)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        assert len(sRate) == 2, f'{sRate} is illegal !'
        sRate_xy, sRate_z = sRate
    gate_dict = {
        'XY': {
            'shape': 'Blank',
            'amp': 1,
            'width': width,
            'sRate': sRate_xy,
        },
        'Z': {
            'shape': 'Blank',
            'amp': 1,
            'width': width,
            'sRate': sRate_z,
        },
    }
    return CtrlSequence.init(gate_dict)


def Zpulse_cSeq(width=0, sRate=1, zamp=1, shape='DC'):
    if isinstance(sRate, (float, int)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        assert len(sRate) == 2, f'{sRate} is illegal !'
        sRate_xy, sRate_z = sRate
    gate_dict = {
        'XY': {
            'shape': 'Blank',
            'amp': 1,
            'width': width,
            'sRate': sRate_xy,
        },
        'Z': {
            'shape': shape,
            'amp': zamp,
            'width': width,
            'sRate': sRate_z,
        },
    }
    return CtrlSequence.init(gate_dict)

def XYpulse_cSeq(width=0, sRate=1, xyamp=1, shape='DC'):
    if isinstance(sRate, (float, int)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        assert len(sRate) == 2, f'{sRate} is illegal !'
        sRate_xy, sRate_z = sRate
    gate_dict = {
        'XY': {
            'shape': shape,
            'amp': xyamp,
            'width': width,
            'sRate': sRate_xy,
        },
        'Z': {
            'shape': 'Blank',
            'amp': 1,
            'width': width,
            'sRate': sRate_z,
        },
    }
    return CtrlSequence.init(gate_dict)
