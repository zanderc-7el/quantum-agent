# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np

from .method_original import getClassifyParameters, getCount_original
from .method_svm import getThresholdParameters, getCount_svm
from .method_kmeans import getParameters_kmeans_multiq, getCount_nearest


def getCount(S, mode='svm', params=None):
    if params is None:
        params = {}
    if mode in ['circularRegion', 'linearSegmentation',
                'circularGround', 'linearSegmentation_byRadiusRatio']:
        c0 = params.get('c0', None)
        c1 = params.get('c1', None)
        r0 = params.get('r0', None)
        r1 = params.get('r1', None)
        return getCount_original(S, c0, c1, r0, r1, mode=mode)
    elif mode in ['svm']:
        thr = params.get('thr', None)
        phi = params.get('phi', None)
        return getCount_svm(S, thr, phi)
    elif mode in ['kmeans1q', 'nearest']:
        centers = []
        for i in range(10):
            c_i = params.get(f'c{i}', None)
            if c_i is None:
                break
            else:
                centers.append(c_i)
        centers = np.asarray(centers)
        return getCount_nearest(S, centers)
    else:
        raise Exception(f"Mode '{mode}' not support !")


def getReadoutM(SS, mode='svm', params=None):
    '''SS: 按照比特字符串顺序收集的每个态的散点数据，shape为 (level_n**qnum, shots, qnum)'''
    if params is None:
        if mode in ['circularRegion', 'linearSegmentation', 'circularGround',
                    'linearSegmentation_byRadiusRatio']:
            c0, c1, r0, r1 = getClassifyParameters(SS[0], SS[-1])
            params = dict(c0=c0, c1=c1, r0=r0, r1=r1)
        elif mode in ['svm']:
            thr, phi = getThresholdParameters(SS[0], SS[-1])
            params = dict(thr=thr, phi=phi)

    if mode in ['circularRegion', 'linearSegmentation', 'circularGround',
                'linearSegmentation_byRadiusRatio', 'svm', 'nearest']:
        M = np.asarray([
            getCount(S, params=params, mode=mode) for S in SS
        ])
    elif mode in ['kmeans1q']:
        assert SS.shape[-1] == 1, 'not support readout qubit > 1 !'
        centers, M = getParameters_kmeans_multiq(SS)
    else:
        raise Exception(f"Mode '{mode}' Not Support!")
    readoutM = np.diag(1/M.sum(axis=1)) @ M
    return readoutM
