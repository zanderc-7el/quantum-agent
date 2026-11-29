# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import matplotlib.pyplot as plt

from ._func import get_sRate, extract_data, get_ref, process, get_resFinal, plotfft


def process_file(file_rd, width=None, tol=1, plot=False, ax=None, qindex_offset=0, s21mode = 'max', **kw):
    '''
    Args:
        file_rd: 测量记录或者文件路径；
        width: 从记录中读取的数据长度，默认值None，即全部读取；
        tol: 相位误差的容忍度，理想情况下结果的相位只有0或pi两种，由于测量误差或噪声，相位误差在容忍度内认为数据可信，容忍度外认为窜扰为0
        plot: 布尔值，是否画出数据的FFT图像 
        ax: 画图使用的坐标轴，为None时内部建立图片和坐标轴
        s21mode: 'max' or 'min';取决于s21是峰/谷
    '''
    specdata, ct_setting = extract_data(file_rd, smooth=False, s21mode = s21mode)
    qnum = ct_setting['qnum']
    qindex = ct_setting['qindex']-qindex_offset
    sr_multiple = ct_setting['sr_multiple']
    width = ct_setting['width'] if width is None else width
    protocol = ct_setting['protocol']
    amplist = ct_setting['amplist']
    # offsetlist = ct_setting['offsetlist']
    sRate = get_sRate(qnum, sr_multiple, protocol)
    specdata = specdata[:np.around(sRate*width).astype(int)]
    ref = get_ref(qnum, sr_multiple, width, protocol, amplist)
    res = process(specdata, ref, qnum, qindex, sr_multiple, protocol)
    resFinal = get_resFinal(res, tol=tol)
    if plot:
        plotfft(specdata, qnum, qindex, sr_multiple, protocol, ax)
    return resFinal


def plot_crossTalkMatrix(crossTalkMatrix):
    '''画出窜扰矩阵的图片'''
    crossTalkMatrix_copy = crossTalkMatrix.copy()
    size=len(crossTalkMatrix_copy)
    for i in range(size):
        crossTalkMatrix_copy[i, i] = np.nan

    fig = plt.figure(figsize=(size*1,size*0.7))
    im = plt.imshow(crossTalkMatrix_copy, origin='upper')
    fig.colorbar(im)
    plt.title('crossTalkMatrix')
    for i in range(size):
        for j in range(size):
            plt.text(j,i,round(crossTalkMatrix[i,j],4),ha='center',va='center',fontsize=10)
    return fig
