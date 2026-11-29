# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01
import numpy as np


def _count_Data(S, N, level_n=2):
    '''
    Parameters:
        level_n: 待区分的量子比特能级数，默认为2，即二能级
    '''
    shape = S.shape
    if len(shape) > 1:
        countData = []
        S = S.reshape((-1, shape[-1]))
        for _s in S:
            _countData = np.bincount(_s, minlength=level_n**N)
            countData.append(_countData)
        countData = np.array(countData)
    else:
        countData = np.bincount(S, minlength=level_n**N)
    return countData


def getCount_original(S, c0, c1, r0=None, r1=None, mode='linearSegmentation'):
    '''S的shape应为(:,shots,qubitnum)'''
    if mode in ['circularRegion']:
        # author: xuhuikai
        N = len(c0)
        # d = np.abs(c0-c1)
        # r0, r1 = d*r0/(r0+r1), d*r1/(r0+r1)
        mask = np.all((np.abs(S - c0) < r0) + (np.abs(S - c1) < r1), axis=-1)
        S = (1*(np.abs(S - c1) < r1)) @ (2**np.arange(N-1, -1, -1))

        shape = S.shape
        if len(shape) > 1:
            countData = []
            S = S.reshape((-1, shape[-1]))
            mask = mask.reshape((-1, shape[-1]))
            for _s, _mask in zip(S, mask):
                _s = _s[_mask]
                _countData = np.bincount(_s, minlength=2**N)
                countData.append(_countData)
            countData = np.array(countData)
        else:
            countData = np.bincount(S[mask], minlength=2**N)
        return countData
    elif mode in ['linearSegmentation']:
        # author: xuhuikai
        N = len(c0)
        S = 1*((np.abs(S - c1)-np.abs(S - c0)) <
               0) @ (2**np.arange(N-1, -1, -1))
        # countData = np.bincount(S, minlength=2**N)
        # return countData
        return _count_Data(S, N)
    elif mode in ['circularGround']:
        # author: lizhiyuan
        N = len(c0)
        S = 1*(np.abs(S - c0) > r0) @ (2**np.arange(N-1, -1, -1))
        # countData = np.bincount(S, minlength=2**N)
        # return countData
        return _count_Data(S, N)
    elif mode in ['linearSegmentation_byRadiusRatio']:
        # author：liupei
        N = len(c0)
        x0 = c0+r0/(r0+r1)*(c1-c0)  # 中间过程计算用
        # x1 = x0+(c1-c0)*1j #中间过程计算用，选定直线上的两个点坐标
        y0 = ((c1-c0)*1j).conj()
        y1 = S-x0
        SS = np.where((np.imag(y0*y1) < 0), 1, 0)@(2**np.arange(N-1, -1, -1))
        # 按照编码规则生成状态编码，d_i 表示第i个qubit上面状态为i，则编码为\sum_i d_i*2^(n-1-i)
        # countData = np.bincount(SS, minlength=2**N)
        # return countData
        return _count_Data(SS, N)
    else:
        raise Exception(f"Mode '{mode}' not support !")


def _dataFilter(S, center, radius):
    mask = np.all((np.abs(S - center) < 1*radius), axis=1)
    return S[mask, :]


def getCenter(S, filt_level=1):
    '''S: shape (shots, qnum)'''
    c = np.mean(S, axis=0)
    r = np.std(S, axis=0)
    while filt_level > 0:
        S = _dataFilter(S, c, r)
        c = np.mean(S, axis=0)
        r = np.std(S, axis=0)
        filt_level -= 1
    return c, r


def midperpendicular(x, p1, p2):
    '''两点的中垂线函数，p1/p2为两个复数点'''
    p_cent = (p1+p2)/2
    p_m = p1-p2
    k = -p_m.real/p_m.imag
    y = k*(x-p_cent.real)+p_cent.imag
    return y


def getClassifyParameters(S000, S111):
    '''S000/S111: 所有比特都为0态和都为1态的散点数据，shape为 (shots, qnum)'''
    # c0 = np.mean(S000, axis=0)
    # r0 = np.std(S000, axis=0)
    # c1 = np.mean(S111, axis=0)
    # r1 = np.std(S111, axis=0)

    # S000 = _dataFilter(S000, c0, r0)
    # S111 = _dataFilter(S111, c1, r1)

    # c0 = np.mean(S000, axis=0)
    # r0 = np.std(S000, axis=0)
    # c1 = np.mean(S111, axis=0)
    # r1 = np.std(S111, axis=0)

    # 等价于
    c0, r0 = getCenter(S000, filt_level=1)
    c1, r1 = getCenter(S111, filt_level=1)
    return c0, c1, r0, r1
