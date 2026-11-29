# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .group_base import BaseGateGroup, _hash_para
from ..ctrlseq import CtrlSequence, concatenate_cSeqList
from .. import wavedata as WD
import re
import numpy as np
import logging
log = logging.getLogger(__name__)


class U_gates(BaseGateGroup):
    name = 'U_gates'

    def __init__(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
                 lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None):
        '''
        Parameter: 
            pi_len,pi_amp,z_amp: 分别为π脉冲的长度、幅度以及Z调制（默认方波）的幅度
            buff: 门的总长度为pi_len+buff, π脉冲两侧延展 buff/2 空白长度，Z调制脉冲宽度等于总长度
            shape: π脉冲的波形，本模块wavedata.ShapeIndex中可索引的wd func
            sRate: 单数字(xy与z共用采样率)或两元素列表元组(第一个为xyCH的采样率，第二个为zCH采样率)
            lamb: DRAG 虚部系数
            Delta: 非线性系数，f12 - f01
            detuning: 门的失谐量
            use_drag: 是否使用DRAG
            use_decompos: 是否使用分解，分解为两个pi/2门和一个Rz门
        '''
        super().__init__()
        self.renew(pi_len=pi_len, pi_amp=pi_amp, z_amp=z_amp, buff=buff, shape=shape, sRate=sRate,
                   lambda1=lambda1, Delta2=Delta2, detuning=detuning, use_drag=use_drag, use_decompos=use_decompos, shape_kw=shape_kw)

    def renew(self, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
              lambda1=0, Delta2=200e6, detuning=0, use_drag=False, use_decompos=False, shape_kw=None):
        ''''''
        self.para = dict(
            pi_len=pi_len,
            pi_amp=pi_amp,
            z_amp=z_amp,
            buff=buff,
            shape=shape,
            sRate=sRate,
            lambda1=lambda1,
            Delta2=Delta2,
            detuning=detuning,
            use_drag=use_drag,
            use_decompos=use_decompos,
            shape_kw=shape_kw
        )

    @staticmethod
    def is_contain(index=None):
        return bool(re.match('U_', index))

    def gate_width(self, index=None):
        pi_len = self.para['pi_len']
        buff = self.para['buff']
        use_decompos = self.para['use_decompos']

        theta_err = 1e-4

        _, _phi, _theta = index.split('_')
        phi, theta = float(_phi), float(_theta)

        length = pi_len+buff
        if not use_decompos or np.abs(np.abs(theta)-90) < theta_err:
            return length
        else:
            return length*2

    def gate(self, index=None):
        '''通过给定的索引和相关参数，产生相应的波形脉冲；
        index : 格式 U_phi_theta, phi/theta为两个数字，分别表示旋转轴与X夹角和旋转角度；
                phi=0 表示绕X轴，phi=90 表示绕Y轴，phi/theta为角度制
        '''
        cache_key = _hash_para(self.para, index)
        cSeq = self.cache.get(cache_key)

        if cSeq is None:
            pi_len = self.para['pi_len']
            pi_amp = self.para['pi_amp']
            z_amp = self.para['z_amp']
            buff = self.para['buff']
            shape = self.para['shape']
            sRate = self.para['sRate']
            lambda1 = self.para['lambda1']
            Delta2 = self.para['Delta2']
            detuning = self.para['detuning']
            use_drag = self.para['use_drag']
            use_decompos = self.para['use_decompos']
            shape_kw = self.para['shape_kw']

            theta_err = 1e-4

            _, _phi, _theta = index.split('_')
            phi, theta = float(_phi), float(_theta)

            if not use_decompos or np.abs(np.abs(theta)-90) < theta_err:
                cSeq = gen_U_cSeq(phi, theta, pi_len, pi_amp, z_amp, buff,
                                  shape, sRate, lambda1, Delta2, detuning, use_drag, shape_kw)
            else:
                # U(theta,phi) 可分解为(弧度制):
                # [
                #     U(pi/2, phi-pi/2),
                #     U(pi/2, phi-theta-pi*3/2),
                #     Rz(theta)
                # ]
                #
                phi1, theta1 = phi-90, 90
                cSeq1 = gen_U_cSeq(phi1, theta1, pi_len, pi_amp, z_amp, buff,
                                   shape, sRate, lambda1, Delta2, detuning, use_drag, shape_kw)
                phi2, theta2 = phi-theta-270, 90
                cSeq2 = gen_U_cSeq(phi2, theta2, pi_len, pi_amp, z_amp, buff,
                                   shape, sRate, lambda1, Delta2, detuning, use_drag, shape_kw)
                phase = cSeq1.phase + cSeq2.phase + theta/180*np.pi
                cSeq = concatenate_cSeqList([cSeq1, cSeq2])
                cSeq.phase = phase
            self.cache.set(cache_key, cSeq)
        else:
            log.info(f'{self.name} use cache {cache_key}')
        return cSeq


DRAG_METHOD = 1


def gen_U_cSeq(phi, theta, pi_len=0.1e-6, pi_amp=0.5, z_amp=0, buff=0, shape='Gaussian', sRate=2e9,
               lambda1=0, Delta2=200e6, detuning=0, use_drag=False, shape_kw=None):
    SHAPE = WD.ShapeIndex(shape)
    if shape_kw is None:
        shape_kw = {}
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    wd_buff_hf = WD.Blank(buff/2, sRate_xy)

    I_amp = (theta/180)*pi_amp
    if not use_drag:
        wd_xyCH_kernal = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
        phase = 0
    else:
        # SHAPE_der = WD.ShapeIndex(shape+'_der')
        # Omega_x = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
        # Omega_y = -lambda1/2/Delta2 * I_amp * \
        #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
        if DRAG_METHOD == 0:
            ##############################################################################
            # arXiv:1011.1949
            SHAPE_der = WD.ShapeIndex(shape+'_der')
            Omega_x = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
            Omega_y = -lambda1/2/Delta2 * I_amp * \
                SHAPE_der(pi_len, sRate_xy, **shape_kw)

            a = np.pi/pi_len/pi_amp
            phase_wd = (a*I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
                        )**2/4/Delta2*(lambda1**2-lambda1*2)  # 相位函数
            # phase_cum=np.cumsum(phase_wd.data)/phase_wd.sRate #相位的积分
            phase_cum_wd = phase_wd.integrate()
            phase = phase_cum_wd.data[-1]
            delta = phase_cum_wd
            # wd_xyCH_kernal=I_amp*SHAPE(pi_len,sRate_xy,**shape_kw)-1j*lambda1/2/Delta2*I_amp*SHAPE_der(pi_len,sRate_xy,**shape_kw)*np.exp(-1j*phase_cum_wd)
            wd_xyCH_kernal = (Omega_x + 1j * Omega_y) * np.exp(-1j * delta)
        elif DRAG_METHOD == 1:
            ############################################################################
            # 使用UCSB的DRAG方法，不计算相位，调节频率，Phys.Rev.Lett. 116,020501
            SHAPE_der = WD.ShapeIndex(shape+'_der')
            Omega_x = SHAPE(pi_len, sRate_xy, **shape_kw)
            # Omega_y = -lambda1/2/(Delta2-detuning) * I_amp * \
            #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
            # Omega_y = -lambda1/((Delta2-detuning)*2*np.pi) * I_amp * \
            #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
            Omega_y = -lambda1/(Delta2*2*np.pi) *\
                SHAPE_der(pi_len, sRate_xy, **shape_kw)
            phase = 0
            wd_xyCH_kernal = I_amp*(Omega_x+1j*Omega_y) *\
                WD.Exp(2*np.pi*detuning, phi=0, width=pi_len, sRate=sRate_xy)

    wd_xyCH_raw = np.exp(1j*phi/180*np.pi)*wd_xyCH_kernal
    wd_xyCH = wd_buff_hf | wd_xyCH_raw | wd_buff_hf

    wd_zCH = z_amp * WD.DC(pi_len+buff, sRate_z)

    cSeq = CtrlSequence(wd_xyCH, wd_zCH, phase=phase)  # phase是弧度制
    return cSeq

# 2024.12.18 动态测试自定义门
def U_gates11(phi, pi_len, pi_amp, z_amp=0, buff=1e-08, shape='Gaussian', sRate=2e9,
               lambda1=0, Delta2=200e6, use_drag=False, shape_kw=None):
    SHAPE = WD.ShapeIndex(shape)
    if shape_kw is None:
        shape_kw = {}
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    wd_buff_hf = WD.Blank(buff/2, sRate_xy)

    I_amp = pi_amp
    if not use_drag:
        wd_xyCH_kernal = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
        phase = 0
    else:
        # SHAPE_der = WD.ShapeIndex(shape+'_der')
        # Omega_x = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
        # Omega_y = -lambda1/2/Delta2 * I_amp * \
        #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
        if DRAG_METHOD == 0:
            ##############################################################################
            # arXiv:1011.1949
            SHAPE_der = WD.ShapeIndex(shape+'_der')
            Omega_x = I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
            Omega_y = -lambda1/2/Delta2 * I_amp * \
                SHAPE_der(pi_len, sRate_xy, **shape_kw)

            a = np.pi/pi_len/pi_amp
            phase_wd = (a*I_amp*SHAPE(pi_len, sRate_xy, **shape_kw)
                        )**2/4/Delta2*(lambda1**2-lambda1*2)  # 相位函数
            # phase_cum=np.cumsum(phase_wd.data)/phase_wd.sRate #相位的积分
            phase_cum_wd = phase_wd.integrate()
            phase = phase_cum_wd.data[-1]
            delta = phase_cum_wd
            # wd_xyCH_kernal=I_amp*SHAPE(pi_len,sRate_xy,**shape_kw)-1j*lambda1/2/Delta2*I_amp*SHAPE_der(pi_len,sRate_xy,**shape_kw)*np.exp(-1j*phase_cum_wd)
            wd_xyCH_kernal = (Omega_x + 1j * Omega_y) * np.exp(-1j * delta)
        elif DRAG_METHOD == 1:
            ############################################################################
            # 使用UCSB的DRAG方法，不计算相位，调节频率，Phys.Rev.Lett. 116,020501
            SHAPE_der = WD.ShapeIndex(shape+'_der')
            Omega_x = SHAPE(pi_len, sRate_xy, **shape_kw)
            # Omega_y = -lambda1/2/(Delta2-detuning) * I_amp * \
            #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
            # Omega_y = -lambda1/((Delta2-detuning)*2*np.pi) * I_amp * \
            #     SHAPE_der(pi_len, sRate_xy, **shape_kw)
            Omega_y = -lambda1/(Delta2*2*np.pi) *\
                SHAPE_der(pi_len, sRate_xy, **shape_kw)
            phase = 0
            wd_xyCH_kernal = I_amp*(Omega_x+1j*Omega_y) *\
                WD.Exp(2*np.pi, phi=0, width=pi_len, sRate=sRate_xy)

    wd_xyCH_raw = np.exp(1j*phi/180*np.pi)*wd_xyCH_kernal
    wd_xyCH = wd_buff_hf | wd_xyCH_raw | wd_buff_hf

    wd_zCH = z_amp * WD.DC(pi_len+buff, sRate_z)

    cSeq = CtrlSequence(wd_xyCH, wd_zCH, phase=phase)  # phase是弧度制
    return cSeq