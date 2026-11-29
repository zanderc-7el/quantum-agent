# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np

__all__ = [
    'config_template',
]

config_template = {
    'Chip': {
        'name': 'chip_1',
        'All_Qubits': ['Q1', ],
        'current_Qubit': 'Q1',
        'crossTalk_Qubits': ['Q1', ],
        'crossTalkMatrix_bias': np.eye(1),      # 用于静态电压调制串校准，在归一化的情况下，两者相等
        'crossTalkMatrix_pulse': np.eye(1),     # 用于脉冲调制串扰校准，在归一化的情况下，两者相等
        'high_sRate': 10e9,
    },
    'NA_Meas': {
        'NA': 'NA.CH1',
        'DrivMW': 'MW.CH3',
    },
    'ADC_Meas': {
        'All_PROBs': ['PROB1', ],
        'current_PROB': 'PROB1',
        'global': {
            'master_ch': '',
            'timeSeq': {
                'period': 200e-6,
                'wdLen': 100e-6,
                'probT0': 50e-6,
                'gapTime': 0.2e-6,
                'switchGap': 0.2e-6,
            },
            'readout': {
                'Matrix': np.eye(1),
            },
        },

        'PROB1': {
            'Multi_Readout': {
                'Qubits': ['Q1'],
                'carryFreqList': [],
                'carryPhaseList': [],
                'carryScaleList': [],

                'demodPhaseList': [],
                'demodPointStartList': [],
                'demodPointLenList': [],
                'demodWeightList': [],
            },
            'inst': {
                'ADCCh': 'ADC.CH1',
                'DDS_Ch': '',
                'probLoCh': 'MW.CH1',
                'probChI': 'AWG.CH1',
                'probChQ': 'AWG.CH2',
                'probSwitchCh': 'AWG.CH1.Marker1',
                'ADCTrigCh': 'AWG.CH2.Marker1',
                'probDAT': 'DAT.CH2',
            },
            'para': {
                # ADC
                'ADC_sRate': 1e9,
                'pointNum': 1024,
                'shots': 2048,
                'triggerDelay': 0,

                # LO sour
                'probLoFreq': 7.06e9,
                'probLoPower': 5,

                # 数字衰减器
                'probAtt': 10,

                # AWG
                'triggerDelayAWG': 0,
                'shape': 'DC',
                'width': 2e-6,
                'sRate': 2e9,
                'shape_kw': {},
            },
            'cali': {
                'probIQcali': {
                    'off_I': 0,
                    'off_Q': 0,
                    'off_I_wd': 0,
                    'off_Q_wd': 0,
                },
                'readoutIQcali': {
                    'scal_i': 1,
                    'scal_q': 1,
                    'phas_err': 0,
                },
            },
            'setting': {},
        },
    },


    'Q1': {
        'index': 1,
        'type': 'Transmon',
        'para': {
            # qubit parameters
            'E_C': None,
            'F_ge_max': None,
            'F_ge_min': None,
            'F_cav_bare': None,             # 裸腔频
            'g_qr': None,                   # 谐振腔与量子比特的耦合常量，

            'd_squid': None,                # SQUID双结的不对称度参数，完全对称为0，完全不对称为1,
            'F_cav_dispersive': None,
            'F_ge': None,
            'F_ef': None,
            'E_J_max': None,

            # 仪器参数、实验参数
            'probLoFreq': 7e9,
            'probLoPower': 10,
            'probAtt': 0,

            'probFreq': 7.05e9,
            'probCarryFreq': 50e6,
            'probCarryPhase': 0,     # 角度
            'probCarryScale': 0.1,

            'demodPhase': 0,         # 解调的附加相位，角度
            'demodPointStart': 0,    # 解调的起始点
            'demodPointLen': 800,    # 解调的点数（从起始点开始）
            'demodWeight': 1,        # 解调的权重列表，为数值或列表

            'drivLoFreq': 5e9,
            'drivLoPower': 10,
            'drivAtt': 0,

            'drivFreq': 5.12e9,
            'drivCarryFreq': 120e6,

            'pulseAmpPeriod': 1,         # 一个磁通量子对应的脉冲幅度电压周期，用于脉冲调制串扰校准
            'biasPeriod': 1,             # 一个磁通量子对应的静态偏置电压周期，用于静态电压调制串校准
            'biasSweetPoint': 0,         # 即频率最高点对应的电压值
            'biasValue': 0,              # 实际的电压值，对应设入相应仪器
            'fluxValue': -0.2,           # 磁通量子数值
        },
        'gate': {
            'waveform': {
                'X': None,
                'Y': None,
                'Z': None,
            },
            'sRate': {
                'XY': 2e9,
                'Z': 2e9,
                'M': 2e9,
            },
            'U_gates': {
                'pi_len': 20e-9,
                'pi_amp': 0.905,
                'z_amp': 0,
                'buff': 0,
                'shape': 'Gaussian',
                'sRate': 2e9,
                'shape_kw': None,

                'lambda1': 0,
                'Delta2': 200e6,
                'use_drag': False
            },
            'XY_gates': {
                'Y_shift': 0,           # Y轴相对于 X+90 的夹角
                'half_pi_amp': None,    # half pi 的幅值
            },
            'Exp_gates': {
                'time': 0,
                'rotation': 2e6,
            },
            'Zpulse_gates': {
                'shape': 'DC',
                'sRate': 2e9,
                # other kw
            },

            # NOTE: cSeq_xxx 示例
            # 'cSeq_xxx':{
            #     'width':50e-9,
            #     'XY':{
            #         'shape':'xxxx',
            #         'amp':1,
            #         'width':50e-9,
            #         'sRate':1e9,
            #         ## other kw
            #     },
            #     'Z':{
            #         'shape':'xxxx',
            #         'amp':1,
            #         'width':50e-9,
            #         'sRate':1e9,
            #         ## other kw
            #     },
            # },
        },
        'inst': {
            'ADC_PROB': 'PROB1',

            'mwDrivSour': 'MW.CH2',
            'DDS_Ch': 'DDS.CH1',

            'xyGateChI': 'AWG.CH1',
            'xyGateChQ': 'AWG.CH2',
            'zGateCh': 'AWG.CH15',

            'xySwitchCh': 'AWG.CH1.Marker1',

            'fluxCH': 'DC.CH1',

            'drivDAT': 'DAT.CH1',
        },
        'cali': {
            'probIQcali': {
                'scale_Q': 1,
                'phase_Q': 0,
            },

            'drivIQcali': {
                'scale_Q': 1,
                'phase_Q': 0,
                'off_I': 0,
                'off_Q': 0,
                'off_I_wd': 0,
                'off_Q_wd': 0,
            },

            'Delay': {
                'XY': 0,
                'Z': 0,
                'M': 0,
            },

            'xyReflection': {
                'tau': 0,
                'A': 0,
                'phi': 0
            },

            'zCali': {
                'tau1': 0,
                'A1': 0,
                'tau2': 0,
                'A2': 0,
                'tau3': 0,
                'A3': 0,
                'tau4': 0,
                'A4': 0,
                'tau5': 0,
                'A5': 0,
            },  # [2.55e-9, -28e-3, 8.02e-9, -28e-3, 101.5e-9, -14.5e-3,369.7e-9,-6.2e-3]

            'singleShot': {
                'c0': 0,
                'c1': 0,
                'r0': 0.5,
                'r1': 0.5,
            },
        }
    },

    'QuantumRegister': {
        'Nodes': {
            'Q1': {
                'type': 'Qubit',
            },
            'C1': {
                'type': 'Coupler',
            },
            'R1': {
                'type': 'Reasonator',
            }
        },
        'Edges': {
            ('Q1', 'C1'): {
                'para': {
                    'couplingStrength': 50e6,
                },
                'gate': {
                    'CZ': {
                        'Amp': 0.2,
                        'during': 20e-9,
                    },
                },
            },
        },
    }
}
