# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/04/21

from QOS.Tools.waveform import step
from .group_base import BaseGateGroup, _hash_para
from ..ctrlseq import CtrlSequence
from .. import wavedata as WD

import numpy as np
import re
import logging
import scipy as sp
from scipy.special import erf
from scipy.signal import convolve


log = logging.getLogger(__name__)


# copy from GateCompiler._compile_func
def IndexParser(index):
    '''CRz(Q1,Q2)_90'''
    header, *params = index.split('_')
    pat = re.compile('(.+)\((.*)\)$')
    m = pat.search(header)
    if m:
        opreater = m.group(1)
        qubit = m.group(2).split(',')
    else:
        opreater = header
        qubit = []
    return opreater, qubit, params


class CZ_gates(BaseGateGroup):
    name = 'CZ_gates'

    def __init__(self, cz_cfg=None):
        super().__init__()
        self.renew(cz_cfg)

    def renew(self, cz_cfg):
        self.para = cz_cfg

    @staticmethod
    def is_contain(index=None):
        return bool(re.match('CZ\(', index))

    def gate_width(self, index=None):
        opreater, qubit, params = IndexParser(index)
        k = ''.join(qubit)
        return self.para[k]['width']

    def gate(self, index=None):
        opreater, qubit, params = IndexParser(index)
        k = ''.join(qubit)
        cz_para = self.para[k]

        cache_key = _hash_para(cz_para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            cSeq = CZ(**cz_para)
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq

def _check_required_params(params_dict, required_params, pulse_type):
    """检查必需参数是否存在"""
    missing = [param for param in required_params if param not in params_dict]
    if missing:
        raise ValueError(f"pulse_type='{pulse_type}' 需要参数: {missing}")

def invert_w_to_I(w1_t, I0, F_ge_max, Period, d):
    phi = np.arccos(np.sqrt(( (w1_t / F_ge_max)**4 - d**2 ) / (1 - d**2)))
    I_t = phi * Period / np.pi + I0
    return I_t

def theta_pulse_fuc(theta_coeff, t, tp, theta_i):
    lambda0, lambda1, lambda2 = theta_coeff
    theta_pulset = lambda0*(1-np.cos(2*np.pi*t/tp)) + lambda1*(1-np.cos(2*2*np.pi*t/tp)) + lambda2*(1-np.cos(2*3*np.pi*t/tp))
    theta_pulse = theta_pulset + theta_i
    return theta_pulse

def z_pulse_coupler_cos(t, scale, during, theta_coeff, omegac0, omega20, g2c0, F_ge_max, dc, periodc, I0c):
    '''
    lambda1, lambda2: 波形参数
    g1c: Q1与耦合器的耦合强度
    omegac0, omega10:耦合器和Q1的闲置频率
    F_ge_max, dc, periodc, I0c: 耦合器通谱参数
    taup, numtaup: 优化门参数
    '''
    
    theta_i = np.arctan(g2c0/(omegac0 - omega20))
    numtaup = 101
    tauplist = np.linspace(0, during, numtaup)
    theta_tau = []
    for tau in tauplist:
        theta_tau_temp = theta_pulse_fuc(theta_coeff, tau, during, theta_i)
        theta_tau.append(theta_tau_temp)

    omegac_list = g2c0/np.tan(theta_tau) + omega20

    flux_list = invert_w_to_I(omegac_list,I0c, F_ge_max, periodc, dc)

    flux_list_scale = scale*(flux_list - min(abs(flux_list)))

    # 映射到线性tduring上
    flux_func_during = sp.interpolate.interp1d(tauplist, flux_list_scale, kind='cubic', fill_value="extrapolate")

    z_pulse = flux_func_during(t)

    return z_pulse

def z_pulse_coupler_cosn(t, scale, during, theta_coeff, g1c, omegac0, omega10, F_ge_max, dc, periodc, I0c):
    '''
    lambda1, lambda2: 波形参数
    g1c: Q1与耦合器的耦合强度
    omegac0, omega10:耦合器和Q1的闲置频率
    F_ge_max, dc, periodc, I0c: 耦合器通谱参数
    taup, numtaup: 优化门参数
    '''
    
    Hx = g1c
    Hzi = 0.5*(omegac0-omega10)
    theta_i = np.arctan(Hx/Hzi)
    taup = 50e-9
    numtaup = 101
    tauplist = np.linspace(0, taup, numtaup)
    theta_tau = []
    for tau in tauplist:
        theta_tau_temp = theta_pulse_fuc(theta_coeff, tau, taup, theta_i)
        theta_tau.append(theta_tau_temp)

    dt_tau = np.sin(theta_tau)
    # 对dt(tau)积分，得到t(tau)
    t_tau_pulse = sp.integrate.cumtrapz(dt_tau, tauplist, initial=0)
    theta_tau = np.array(theta_tau)

    # 插值得到theta_t
    theta_t_interp_func = sp.interpolate.interp1d(t_tau_pulse, theta_tau, kind='cubic', fill_value="extrapolate") 
    theta_t_interp = theta_t_interp_func(t_tau_pulse)

    # 计算Hz/Hx
    frac_Hz_Hx = 1/np.tan(theta_t_interp)

    # 计算omegac
    Hz = frac_Hz_Hx * Hx
    omegac_list = 2*Hz + omega10

    # 计算flux
    omegac_list_calc = omegac_list
    flux_list = invert_w_to_I(omegac_list_calc,I0c, F_ge_max, periodc, dc)

    flux_list_uniform_temp = flux_list - min(abs(flux_list))
    scale_flux_list = scale * flux_list_uniform_temp

    t_min = t_tau_pulse[0]
    t_max = t_tau_pulse[-1]
    tnum_samples = len(t_tau_pulse)
    t_uniform = np.linspace(t_min, t_max, tnum_samples)

    flux_func = sp.interpolate.interp1d(t_tau_pulse, scale_flux_list, kind='cubic', fill_value="extrapolate")
    flux_func_list = flux_func(t_uniform)

    # 映射到线性tduring上
    t_during = np.linspace(0, during, tnum_samples)
    flux_func_during = sp.interpolate.interp1d(t_during, flux_func_list, kind='cubic', fill_value="extrapolate")

    z_pulse = flux_func_during(t)

    return z_pulse

def Zpulse_erf(t, amp, sigma, during):
    t_ramp = 4 * np.sqrt(2) * sigma
    term1 = erf((t - 0.5 * t_ramp) / (np.sqrt(2) * sigma))
    term2 = erf((t - during + 0.5 * t_ramp) / (np.sqrt(2) * sigma))
    amp_t = amp/ 2 * (term1 - term2)
    return amp_t\
    
def create_sine_square_pulse(t, edge, during, z0, sRate_z, r=0.3, sigma=7e-9):
    """
    创建正弦修饰的方波脉冲
    
    参数:
    during: 总脉冲时间 (ns) - 40 ns (30 ns门时间 + 前后各5 ns填充)
    edge: 前后填充
    z0: 幅度缩放因子 (需要优化的参数)
    r: 正弦调制强度 - 固定为0.3
    
    返回:
    pulse: 脉冲幅度数组
    """
    # 创建时间数组
    # t_total = t_gate + 2*edge
    t_gate = during - 2 * edge

    t_list = np.linspace(0, during, 201)
    dt = 1 / sRate_z
    
    # 初始化脉冲数组
    pulse = np.zeros_like(t_list)
    
    # 找到门操作时间段对应的索引
    gate_start_idx = np.argmin(np.abs(t_list - edge))
    gate_end_idx = np.argmin(np.abs(t_list - (edge + t_gate)))

    # 在门操作时间段内创建正弦修饰的方波
    t_gate_segment = t_list[gate_start_idx:gate_end_idx] - edge   # 相对时间，从0到t_gate

    # 应用正弦修饰公式: A = z0 × [1 − r + r sin(πt/tgate)]
    sine_component = 1 - r + r * np.sin(np.pi * t_gate_segment / t_gate)
    pulse[gate_start_idx:gate_end_idx] = z0 * sine_component

    kernel_half_width = int(3 * sigma / dt)
    kernel_t = np.arange(-kernel_half_width, kernel_half_width + 1) * dt
    gaussian_kernel = np.exp(-0.5 * (kernel_t / sigma) ** 2)
    gaussian_kernel /= np.sum(gaussian_kernel)  # 归一化
    
    # 对脉冲进行卷积
    smoothed_pulse = convolve(pulse, gaussian_kernel, mode='same')

    amp_func_during = sp.interpolate.interp1d(t_list, smoothed_pulse, kind='cubic', fill_value="extrapolate")
    z_pulse = amp_func_during(t)
    if z_pulse[0] or z_pulse[-1] !=0:
        z_pulse[0] = 0
        z_pulse[-1] = 0
    
    return z_pulse

    
def CZc(amp, during, shape = 'erf', buff=4e-9, edge=4e-9, sRate=2e9, phase=0, **kwargs):
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    width = during+buff

    if shape == 'erf':
        sigma = edge / (4 * np.sqrt(2))
        def timefunc(t):
            return Zpulse_erf(t, amp, sigma, during)
        
    elif shape == 'sin':
        required_params = ['r', 'sigma']
        _check_required_params(kwargs, required_params, 'sin')

        def timefunc(t):
            return create_sine_square_pulse(t, edge, during, amp, sRate_z, **kwargs)
        
    elif shape == 'step':
        # 第二个step实现
        pulse = ((step(edge) << (during / 2)) - 
                (step(edge) >> (during / 2))) >> (width / 2)
        timefunc =  amp * pulse
    elif shape == 'cosn':
        # 第三个cosn实现
        required_params = ['theta_coeff', 'g1c', 'omegac0', 'omega10', 
                          'F_ge_max', 'dc', 'periodc', 'I0c']
        _check_required_params(kwargs, required_params, 'cosn')
        
        def timefunc(t):
            return z_pulse_coupler_cosn(t, amp, during, **kwargs)
            
    elif shape == 'cos':
        # 第四个cos实现
        required_params = ['theta_coeff', 'g2c', 'omegac0', 'omega20', 
                          'F_ge_max', 'dc', 'periodc', 'I0c']
        _check_required_params(kwargs, required_params, 'cos')
        
        def timefunc(t):
            return z_pulse_coupler_cos(t, amp, during, **kwargs)
            
    else:
        raise ValueError(f"不支持的pulse_type: {shape}")        

    xy_wd = WD.Blank(width, sRate=sRate_xy)
    z_wd = WD.Wavedata.init(timefunc, domain=(0, during), sRate=sRate_z)
    buff_wd = WD.Blank(buff/2, sRate=sRate_z)
    z_wd = buff_wd|z_wd|buff_wd
    cSeq = CtrlSequence(xy_wd, z_wd, phase)
    return cSeq

def CZ(amp, during, width, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2, sRate=2e9, phase=0):
    #默认是给第二个比特Z脉冲
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    buff = width-during
    def timefunc(t):
        return z_pulse_test(t, amp, during, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2)
    xy_wd = WD.Blank(width, sRate=sRate_xy)
    z_wd = WD.Wavedata.init(timefunc, domain=(0, during), sRate=sRate_z)
    buff_wd = WD.Blank(buff/2, sRate=sRate_z)
    z_wd = buff_wd|z_wd|buff_wd
    cSeq = CtrlSequence(xy_wd, z_wd, phase)
    return cSeq

def z_pulse(t, amp, during, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2):

    theta_i=np.arctan(2*g12*np.sqrt(2)/(omega2-(omega1-alpha2)))

    lambda3 = 1-lambda1

    pulse = lambda1*(1-np.cos(2*np.pi*t/during)) + lambda2*(1-np.cos(4*np.pi*t/during)) + lambda3*(1-np.cos(6*np.pi*t/during))

    theta_pulse = 0.5*(theta_f-theta_i)*pulse+theta_i

    omega_pulse=(omega1-alpha2) +2*np.sqrt(2)*g12/np.tan(theta_pulse)

    cos_phi = np.sqrt( ( ( (omega_pulse-alpha2)/(omega_ss2-alpha2) )**4-d2**2) / (1-d2**2) )

    if np.any(np.abs(cos_phi)>1):
        raise ValueError('|cos_phi|>1 ,check the CZ dict in config file.')

    phi_pulse = np.arccos( cos_phi )

    z_pulse_max = np.max(phi_pulse*peroid2/np.pi)

    z_pulse = phi_pulse*peroid2/np.pi * (amp/z_pulse_max)

    return z_pulse


def CS(amp, during, width, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2, sRate=2.5e9,phase=0):
    #默认是给第二个比特Z脉冲
    buff = width-during
    def timefunc(t):
        return z_pulse(t, amp, during, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2)
    xy_wd = WD.Blank(width, sRate=sRate)
    z_wd = WD.Wavedata.init(timefunc, domain=(0, during), sRate=sRate)
    buff_wd = WD.Blank(buff/2, sRate=sRate)
    z_wd = buff_wd|z_wd|buff_wd
    cSeq = CtrlSequence(xy_wd, z_wd, phase)
    return cSeq

def CT(amp, during, width, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2, sRate=2.5e9,phase=0):
    #默认是给第二个比特Z脉冲
    buff = width-during
    def timefunc(t):
        return z_pulse(t, amp, during, lambda1, lambda2, theta_f, g12, omega1, omega2, alpha2, omega_ss2, d2, peroid2)
    xy_wd = WD.Blank(width, sRate=sRate)
    z_wd = WD.Wavedata.init(timefunc, domain=(0, during), sRate=sRate)
    buff_wd = WD.Blank(buff/2, sRate=sRate)
    z_wd = buff_wd|z_wd|buff_wd
    cSeq = CtrlSequence(xy_wd, z_wd, phase)
    return cSeq
