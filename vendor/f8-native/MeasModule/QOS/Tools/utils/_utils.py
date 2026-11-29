# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np


def norm(z, axis=1, mode='mean'):
    '''对序列z沿axis轴进行归一化
    Parameters:
        z: 待归一化的序列
        axis: 归一化的轴向
        mode: 模式，包括 mean、max、min
    Return:
        归一化的序列
    '''
    z = np.array(z)
    if mode in ['mean']:
        n = np.mean(np.abs(z), axis=axis)
    elif mode in ['max']:
        n = np.max(np.abs(z), axis=axis)
    elif mode in ['min']:
        n = np.min(np.abs(z), axis=axis)
    zshape = list(z.shape)
    n_list = [n]*zshape[axis]
    n_array = np.stack(n_list, axis=axis)
    z_norm = z/n_array
    return z_norm
