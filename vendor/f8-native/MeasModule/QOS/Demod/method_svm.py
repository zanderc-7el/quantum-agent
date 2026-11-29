# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/05/31

import numpy as np
from .iq_cloud import getThresholdInfo, classify
from .method_original import _count_Data


def getThresholdParameters(S000, S111):
    '''S000/S111: 所有比特都为0态和都为1态的散点数据，shape为 (shots, qnum)'''
    qnum = S000.shape[-1]
    thr, phi = [], []
    for i in range(qnum):
        ThresholdInfo = getThresholdInfo(S000[:, i], S111[:, i])
        thr.append(ThresholdInfo['threshold'])
        phi.append(ThresholdInfo['phi'])
    return np.array(thr), np.array(phi)


def getCount_svm(S, thr, phi):
    N = len(thr)
    SS = classify(S, thr, phi) @ (2**np.arange(N-1, -1, -1))
    return _count_Data(SS, N)
