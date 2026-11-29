# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import re
import numpy as np
import matplotlib.pyplot as plt

import QOS.Gate.wavedata as WD

__all__ = [
    'protocol_freq', 'get_sRate', 'gen_wds', 'get_fluxdata_from_wds', 'get_ref_from_wds',
    'get_fluxdata', 'get_ref', 'extract_data', 'process', 'plotfft', 'get_resFinal',
    'NormalizeFactor'
]


def protocol_freq(qnum, protocol='prime'):
    '''
    返回一组协议频率
    mode: integer/integer@xx/prime/prime@xx
    '''
    if re.match('integer', protocol):
        if '@' in protocol:
            _, _start = protocol.split('@')
            start = int(_start)
        else:
            start = 1
        return list(range(start, start + qnum))
    elif re.match('prime', protocol):
        if '@' in protocol:
            _, _start = protocol.split('@')
            start = int(_start)
        else:
            start = 1
        from QOS.Math.prime import Primes
        return list(Primes.take(qnum, start))
    else:
        raise Exception(f'Protocol "{protocol}" Not Support!')


def get_sRate(qnum, sr_multiple=2.5, protocol='prime'):
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    return sRate


def gen_wds(qnum,
            sr_multiple=2.5,
            width=2,
            protocol='prime',
            amplist=None,
            offsetlist=None, **kw):
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    amplist = np.ones(qnum) if amplist is None else amplist
    offsetlist = np.zeros(qnum) if offsetlist is None else offsetlist
    wds = np.array(
        [WD.Sin(2 * np.pi * f, 0, width=width, sRate=sRate)
         for f in freq]) * amplist + offsetlist
    return wds


def get_fluxdata_from_wds(wds):
    fluxdata = np.array([wd.data for wd in wds]).T
    return fluxdata


def get_ref_from_wds(wds, protocol='prime'):
    qnum = len(wds)
    freq = protocol_freq(qnum, protocol)
    ref = np.array([wd.getFFT(f) for f, wd in zip(freq, wds)])
    return ref


def get_fluxdata(qnum,
                 sr_multiple=2.5,
                 width=2,
                 protocol='prime',
                 amplist=None,
                 offsetlist=None, **kw):
    '''
    Args:
        qnum: 窜扰比特数量；
        sr_multiple: 采样率对协议最大频率的倍数，根据奈奎斯特采样定理，至少为2倍；
        width: 产生数据的宽度，由于需要所有频率的震荡都是整周期，宽度必须为正整数；
        protocol: 频率的协议，支持'prime'、'integer'两种；
        amplist: 每个比特偏置电压的幅度列表，元素数量与qnum相等
        offsetlist: 每个比特偏置电压的补偿列表，元素数量与qnum相等
    '''
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    amplist = np.ones(qnum) if amplist is None else amplist
    offsetlist = np.zeros(qnum) if offsetlist is None else offsetlist
    wds = np.array(
        [WD.Sin(2 * np.pi * f, 0, width=width, sRate=sRate)
         for f in freq]) * amplist + offsetlist
    fluxdata = np.array([wd.data for wd in wds]).T
    return fluxdata


def get_ref(qnum,
            sr_multiple=2.5,
            width=2,
            protocol='prime',
            amplist=None, **kw):
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    amplist = np.ones(qnum) if amplist is None else amplist
    wds = np.array(
        [WD.Sin(2 * np.pi * f, 0, width=width, sRate=sRate)
         for f in freq]) * amplist
    ref = np.array([wd.getFFT(f) for f, wd in zip(freq, wds)])
    return ref


def extract_data(file_rd, smooth=False, s21mode = 'max'):
    if isinstance(file_rd, str):
        rd = np.load(file_rd, allow_pickle=True)
    elif isinstance(file_rd, dict):
        rd = file_rd
    else:
        rd = file_rd.dict()
    _, freq, s21 = rd['data']

    if smooth:
        import scipy
        from QOS.Gate.wavedata import F
        halfsize = 3
        ker = F.GaussKernal2D(halfsize, a=2, factor=0.00001, xy='X',)
        s21_1 = scipy.signal.convolve2d(np.abs(s21[:, :, 0]), ker, mode='same')
    else:
        # s21_1 = np.abs(s21[:, :, 0])
        s21_1 = s21[:, :, 0]
    if s21mode == 'max':
        idx = s21_1.argmax(axis=1)
    elif s21mode == 'min':
        idx = s21_1.argmin(axis=1)

    specdata = freq[idx]
    
    CrossTalkSetting = rd['ParaSpace']['setting']['CrossTalkSetting']
    return specdata, CrossTalkSetting


def process(
        specdata,
        ref,
        qnum,
        qindex=0,
        sr_multiple=2.5,
        protocol='prime',
):
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    res_wd = WD.Wavedata(specdata - specdata.mean(), sRate=sRate)
    fftamp = res_wd.getFFT(freq)
    a = fftamp / ref
    res = a / np.abs(a[qindex])
    return res


def plotfft(
        specdata,
        qnum,
        qindex=None,
        sr_multiple=2.5,
        protocol='prime',
        ax=None,
):
    freq = protocol_freq(qnum, protocol)
    sRate = max(freq) * sr_multiple
    wd = WD.Wavedata(specdata - specdata.mean(), sRate=sRate)
    wdfft = wd.FFT('abs', half=True)
    if ax is None:
        _, ax = plt.subplots()
    for f in freq:
        ax.plot([f, f], [wdfft.max(), 0], 'c--')
    title = f'FFT qindex:{qindex}' if qindex is not None else 'FFT'
    wdfft.plot(isfft=True, ax=ax)
    ax.set_title(title)


def _get_resSign(res, tol=1):
    '''tol: 角度误差容忍度'''
    assert 0 < tol <= np.pi/2, f'"tol" should in (0,pi/2]'
    resAngle = np.abs(np.angle(res))
    sign = np.where(resAngle > (np.pi-tol), -1, 0) + \
        np.where(resAngle <= tol, 1, 0)
    return sign


def get_resFinal(res, tol=1):
    resAmp = np.abs(res)
    resSign = _get_resSign(res, tol)
    _res = resSign * resAmp
    idx = np.argmax(resAmp)
    sign_fix = np.sign(_res[idx])
    resFinal = sign_fix * _res
    return resFinal


def NormalizeFactor(Period):
    '''根据周期列表产生归一化系数
    Args:    
        Period: 磁通调制周期的列表
    Return:
        归一化系数
    '''
    P = np.asarray(Period).reshape(1, -1)
    return (1/P.T).dot(P)
