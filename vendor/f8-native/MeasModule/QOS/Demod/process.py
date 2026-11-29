# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np

from QOS.Exceptions import QOSException
from .demod_func import getCount


def preprocess(data, para=None, mode=None):
    '''数据预处理
    Parameters:
        data: 待处理数据
        para: 字典，处理数据使用的参数，不同模式需要的参数不同
        mode: 处理模式，支持 None/original/ref/cali
    Return:
        处理后的数据
    '''
    if mode is None:
        return data
    elif mode in ['original']:
        res_data = data.take(0, axis=-1) + 1j*data.take(1, axis=-1)
        return res_data
    elif mode in ['ref']:
        res_data = data.take(0, axis=-1)/data.take(1,
                                                   axis=-1)*np.abs(data.take(1, axis=-1))
        return res_data
    elif mode in ['cali']:
        # phas_err 角度制
        scal_i, scal_q, phas_err = para['scal_i'], para['scal_q'], para['phas_err']
        res_data = scal_i*data.take(0, axis=-1) \
            + 1j*scal_q*np.exp(1j*np.pi*phas_err/180)*data.take(1, axis=-1)
        return res_data
    else:
        raise QOSException(f'Process Mode {mode} Not Support !')


def singleShot_process(data, para=None, mode=None):
    '''singleShot数据处理，获得每个态的计数
    Parameters:
        data: 待处理数据
        para: 字典，处理数据使用的参数，不同模式需要的参数不同
        mode: 处理模式，参考getCount函数
    Return:
        处理后的数据
    '''
    if mode is None:
        return data
    else:
        # params字典需要 c0/c1/r0/r1/thr/phi
        return getCount(data, mode=mode, params=para)


def populationConvert_process(countData, para=None, mode=None):
    '''概率转化数据处理，获得每个态的概率
    Parameters:
        countData: 待处理数据
        para: 字典，处理数据使用的参数，不同模式需要的参数不同
        mode: 处理模式，支持 None/original/matrixCali
    Return:
        处理后的数据
    '''
    if mode is None:
        return countData
    elif mode in ['original']:
        return populationConvert(countData)
    elif mode in ['matrixCali']:
        # para字典需要 Matrix
        return populationConvert(countData, Matrix=para['Matrix'])
    else:
        raise QOSException(f'Process Mode {mode} Not Support !')


def populationConvert(countData, axis=-1, Matrix=None):
    """
    将数据沿着轴 axis 归一化
    Matrix: 读取保真度矩阵，readoutM矩阵
    """
    data = np.moveaxis(countData, axis, 0) / countData.sum(axis=axis)
    data = np.moveaxis(data, 0, axis)
    if Matrix is not None:
        readoutM_inv = np.linalg.inv(Matrix)
        data = data @ readoutM_inv
        # if (np.any(data < 0) | np.any(data > 1)):
        #     a = 1 / (np.max(data)-np.min(data))
        #     b = -np.min(data) *a
        #     linf = a * data + b
        #     data = linf / np.sum(linf)
        #     print('读取校正矩阵需重新校准')
        # elif not np.isclose(np.sum(data),1):
        #     data = data / np.sum(data)
    """
    新加
    """
    return data
