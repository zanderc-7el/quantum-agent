from QOS.Tools.waveform import step
from .group_base import BaseGateGroup, _hash_para
from ..ctrlseq import CtrlSequence
from .. import wavedata as WD

import numpy as np
import re
import logging
log = logging.getLogger(__name__)


def X_12(width, sRate, amp, Ec, buff=0, shape = 'CosPulse'):
    ## 目前测试，仅支持cospulse 2024.11.22
    # SHAPE = WD.ShapeIndex(shape)
    wd_buff = WD.Blank(buff/2, sRate[0])
    wd_xyCH_raw = amp*WD.CosPulse(width, sRate[0]).mixing(carry_freq = Ec)
    wd_zCH = WD.Blank(width+buff, sRate[1])
    wd_xyCH = wd_buff | wd_xyCH_raw | wd_buff
    cSeq = CtrlSequence(wd_xyCH, wd_zCH, phase = 0)
    return cSeq



