# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
from scipy import interpolate


# def _to_array(ufunc):
#     '''将np.frompyfunc生成的ufunc返回的结果，转化为纯np.array'''
#     def new_ufunc(*arg):
#         res=ufunc(*arg)
#         new_res=np.array(res.tolist())
#         return new_res
#     return new_ufunc

def getExp(freq, sRate, pointNum, phi=0):
    '''
    Parameters:
        freq: 频率
        sRate: 采样率
        pointNum: 解调点数
        phi: 角度制，解调的相位参数
    '''
    t = np.arange(0, pointNum, 1) / sRate
    e = np.exp(-1j * 2 * np.pi * (freq*t + phi/360))
    return e


def u_getExp(freq, sRate, pointNum, phi=0):
    ufunc = np.frompyfunc(getExp, 4, 1)
    res = ufunc(freq, sRate, pointNum, phi)
    new_res = np.array(res.tolist())
    return new_res

# u_getExp = _to_array(np.frompyfunc(getExp,3,1))


def getMask(pointStart, pointLen, pointNum):
    msk = np.zeros(pointNum)
    _m = np.ones(pointLen)
    msk[pointStart:pointStart+pointLen] = _m
    return msk


def u_getMask(pointStart, pointLen, pointNum):
    ufunc = np.frompyfunc(getMask, 3, 1)
    res = ufunc(pointStart, pointLen, pointNum)
    new_res = np.array(res.tolist())
    return new_res

# u_getMask = _to_array(np.frompyfunc(getMask,3,1))


def getWeight(weight, pointNum, kind='nearest'):
    '''weight: None/int/float/list'''
    if weight is None:
        return np.ones(pointNum)
    elif isinstance(weight, (int, float)):
        return np.ones(pointNum)*weight
    else:
        w_len = len(weight)
        if w_len == pointNum:
            return weight
        else:
            x0 = (np.array(range(w_len))+0.5)/w_len
            # 插值时增加起始点0和终点1，值为0
            x0 = np.append(x0, [-0.5/w_len, 1+0.5/w_len])
            weight = np.append(weight, [0, 0])
            f = interpolate.interp1d(x0, weight, kind=kind,
                                     bounds_error=False, fill_value=(0, 0))
            x_new = (np.array(range(pointNum))+0.5)/pointNum
            weight_new = f(x_new)
            return weight_new


def getWeightMatrix(weightlist, pointNum, kind='nearest'):
    if weightlist:
        res = np.array([getWeight(weight, pointNum, kind)
                        for weight in weightlist])
    else:
        res = 1
    return res


def getCoeff_zw(freqlist, phaselist, demolenlist):
    mul_f = []
    for i in range(len(freqlist)):
        mul_f_i = []
        mul_f_i.append(phaselist[i])
        mul_f_i.append(freqlist[i])
        mul_f_i.append(demolenlist[i])
        mul_f.append(mul_f_i)
    return mul_f


def softDemod(demod_start, data, freq, sRate, pointNum, demod_len=0, phi=0, norm=True):
    """
    demod_start:解模起点
    demod_len:解模长度
    data:待解模数据
    fre: 解模频率
    sRate: AD采样频率
    pointNum: 总采样点数
    """

    e=getExp(freq, sRate, pointNum, phi)
    e_reshaped = e.reshape(-1, 1)
    if norm:
        norm_factor = demod_len
    else:
        norm_factor = 1
    value = np.sum(e_reshaped[demod_start:demod_start+demod_len+1]*data[demod_start:demod_start+demod_len+1],axis = 0)/norm_factor


    return value