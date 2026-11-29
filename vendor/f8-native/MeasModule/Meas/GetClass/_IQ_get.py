# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio

from QOS.core import restore_dict
from QOS.Register import config_template
from QOS.Frame import getClassTemplate
from QOS.Exceptions import QOSException
from QOS.Demod.process import preprocess, singleShot_process, populationConvert_process

__all__ = [
    'IQ_get'
]

readout_mode_allowed = ['TraceIQ', 'IQ', 'SEQ_IQ', 'SEQ_TraceIQ']
preprocess_mode_allowed = [None, 'original', 'ref', 'cali']
singleShot_mode_allowed = [None, 'circularRegion', 'linearSegmentation',
                           'circularGround', 'linearSegmentation_byRadiusRatio',
                           'svm', 'kmeans1q', 'nearest']
populationConvert_mode_allowed = [None, 'original', 'matrixCali']


def assert_mode_valid(readout_mode, shots_avg, preprocess_mode, singleShot_mode, populationConvert_mode):
    assert readout_mode in readout_mode_allowed, f"readout_mode '{readout_mode}' not support !"
    assert shots_avg in [True, False], f"shots_avg '{shots_avg}' not support !"
    assert preprocess_mode in preprocess_mode_allowed, f"preprocess_mode '{preprocess_mode}' not support !"
    assert singleShot_mode in singleShot_mode_allowed, f"singleShot_mode '{singleShot_mode}' not support !"
    assert populationConvert_mode in populationConvert_mode_allowed, f"populationConvert_mode '{populationConvert_mode}' not support !"

    if readout_mode == 'TraceIQ':
        assert preprocess_mode is None and singleShot_mode is None, f"Mode '{readout_mode}': preprocess_mode and singleShot_mode must be None !"
    elif readout_mode in ['IQ', 'SEQ_IQ']:
        if singleShot_mode is None:
            pass
        elif singleShot_mode in singleShot_mode_allowed[1:]:
            assert not shots_avg and preprocess_mode is not None, f"Mode '{singleShot_mode}': shots_avg must be False and preprocess_mode must be not None !"
        else:
            pass
    else:
        pass

    if populationConvert_mode is not None:
        assert singleShot_mode is not None, f"Mode '{populationConvert_mode}': singleShot_mode must be not None !"


class IQ_get(getClassTemplate):
    '''适用于单个采集卡，多个频率'''
    setting_template = {
        'readout_mode': 'IQ',        # IQ/TraceIQ/SEQ_IQ/SEQ_TraceIQ
        'preprocess_mode': None,     # None/original/ref/cali
        'shots_avg': False,
        # singleShot_mode: None/circularRegion/linearSegmentation/circularGround/svm/
        'singleShot_mode': None,
        'populationConvert_mode': None,  # None/original/matrixCali

        # shotsdata_level: 0(not clollect); 1(collect but not save); 2(collect and save); default is 0
        'shotsdata_level': 0,
        'energy_level_num': 2,  # 用于多能级singleShot解模，默认二能级
    }
    config_template = config_template

    def __init__(self, config=None, setting=None, Umanager=None):
        super().__init__(config, setting, Umanager)
        self.readout_mode = setting.get('readout_mode', 'IQ')
        self.shots_avg = setting.get('shots_avg', False)
        self.preprocess_mode = setting.get('preprocess_mode', None)
        self.singleShot_mode = setting.get('singleShot_mode', None)
        self.populationConvert_mode = setting.get(
            'populationConvert_mode', None)
        energy_level_num = setting.get('energy_level_num', 2)
        assert_mode_valid(self.readout_mode, self.shots_avg, self.preprocess_mode,
                          self.singleShot_mode, self.populationConvert_mode)
        # 按All_PROBs列表顺序读取所有的采集通道
        All_PROBs = config['ADC_Meas']['All_PROBs']
        All_PROBs_num = len(All_PROBs)
        freq_num_list = [len(config['ADC_Meas'][PROB]['Multi_Readout']
                             ['carryFreqList']) for PROB in All_PROBs]
        All_freq_num = sum(freq_num_list)
        self.All_ADC_CH = [config['ADC_Meas'][PROB]
                           ['inst']['ADCCh'] for PROB in All_PROBs]
        All_Readout_Qubits = []
        for PROB in All_PROBs:
            All_Readout_Qubits.extend(
                config['ADC_Meas'][PROB]['Multi_Readout']['Qubits'])

        scal_i, scal_q, phas_err = [], [], []
        for i, PROB in enumerate(All_PROBs):
            d = config['ADC_Meas'][PROB]['cali']['readoutIQcali']
            scal_i.extend([d['scal_i']]*freq_num_list[i])
            scal_q.extend([d['scal_q']]*freq_num_list[i])
            phas_err.extend([d['phas_err']]*freq_num_list[i])
        scal_i = np.asarray(scal_i)
        scal_q = np.asarray(scal_q)
        phas_err = np.asarray(phas_err)
        self.preprocess_para = dict(
            scal_i=scal_i, scal_q=scal_q, phas_err=phas_err)
        from collections import defaultdict
        params = defaultdict(list)
        for qubit in All_Readout_Qubits:
            d = config[qubit]['cali']['singleShot']
            for k in ['c0', 'c1', 'r0', 'r1', 'thr', 'phi']:
                params[k].append(d.get(k, None))
            if energy_level_num > 2:
                for i in range(2, energy_level_num):
                    k = f'c{i}'
                    params[k].append(d.get(k, None))
        self.singleShot_para = {k: np.asarray(v) for k, v in params.items()}
        self.populationConvert_para = dict(
            Matrix=config['ADC_Meas']['global']['readout']['Matrix'])

        # 两种模式下，各采集卡重复采集的次数要相等
        shots_list = [config['ADC_Meas'][PROB]['para']['shots']
                      for PROB in All_PROBs]
        assert max(shots_list) == min(
            shots_list), f'ADC shots Not Equal: {shots_list}'
        shots = max(shots_list)
        if self.readout_mode in ['TraceIQ', 'SEQ_TraceIQ']:
            # TraceIQ模式下，各采集卡采集的点数要相等
            pointNum_list = [config['ADC_Meas'][PROB]
                             ['para']['pointNum'] for PROB in All_PROBs]
            assert max(pointNum_list) == min(
                pointNum_list), f'ADC pointNum Not Equal: {pointNum_list}'
            pointNum = max(pointNum_list)
            # zshape: (I/Q,All_PROBs num,shots,pointNum)
            self.shots_axis = -2
            zshape = (2, All_PROBs_num, shots, pointNum) if not self.shots_avg else (
                2, All_PROBs_num, pointNum)
            if self.readout_mode == 'SEQ_TraceIQ':
                self.reshape_tuple = (2, All_PROBs_num, shots, -1, pointNum)
                self.moveaxis_sour_tagt = (-2, 0)
        elif self.readout_mode in ['IQ', 'SEQ_IQ']:
            # zshape: (shots,all_freq_num,I/Q)，不同处理模式有差别
            if self.readout_mode == 'SEQ_IQ':
                self.reshape_tuple = (2, shots, -1, All_freq_num)
                # 将I/Q轴(0)移至末尾(-1)，shots轴(1)移至倒数第三(-3)
                self.moveaxis_sour_tagt = ((0, 1), (-1, -3))
            else:
                self.moveaxis_sour_tagt = (0, -1)  # 将I/Q轴(0)移至末尾(-1)
            self.shots_axis = -3 if self.preprocess_mode is None else -2
            zshape_0 = (All_freq_num,)
            zshape_1 = (shots, *zshape_0) if not self.shots_avg else zshape_0
            zshape = (*zshape_1, 2) if self.preprocess_mode is None else zshape_1
        else:
            raise QOSException(
                f"Readout Mode '{self.readout_mode}' not support!")

        if self.singleShot_mode in singleShot_mode_allowed[1:]:
            zshape = energy_level_num**All_freq_num

        self.metadata = {
            'zshape': zshape,
            'z_label': ['Amplitude'],
            'z_unit': ['V'],
            'axis_get': [],
            'axis_unit': [],
        }

        self.shotsdata_level = setting.get('shotsdata_level', 0)
        if self.shotsdata_level > 0:
            assert self.readout_mode in [
                'IQ', 'SEQ_IQ'] and self.preprocess_mode is not None, f'save_shots requires suitable mode!'
            zshape_saveshots = (shots, All_freq_num)

            from QOS.Collector import redisRecord
            self.shots_rd = redisRecord('ShotsData', 1, zshape_saveshots)
            self.shotsdata_index = 0

    async def start(self, **kw):
        if self.shotsdata_level > 0:
            self.shots_rd.delete()
            self.shotsdata_index = 0

    async def end(self, **kw):
        if self.shotsdata_level > 1:
            self.shots_rd.save('dat')

    async def get_func(self, cfg=None, st=None, mask_state=True, **kw):
        ''''''
        if mask_state:
            if self.readout_mode in ['IQ', 'SEQ_IQ']:
                _getting_dict = {ADC_CH: ['IQ'] for ADC_CH in self.All_ADC_CH}
                read_keys = [(*ADC_CH.split('.'), 'IQ')
                             for ADC_CH in self.All_ADC_CH]
            elif self.readout_mode in ['TraceIQ', 'SEQ_TraceIQ']:
                _getting_dict = {ADC_CH: ['TraceIQ']
                                 for ADC_CH in self.All_ADC_CH}
                read_keys = [(*ADC_CH.split('.'), 'TraceIQ')
                             for ADC_CH in self.All_ADC_CH]
            else:
                raise QOSException(f'Mode {self.readout_mode} not support!')
            getting_dict = restore_dict(_getting_dict)
            getting_res = await self.um.aget(getting_dict)
            # print(read_keys)
            resA, resB = [], []
            for (k1, k2, k3) in read_keys:
                chA, chB = getting_res[k1][k2][k3]
                # print(len(chA), len(chA[0]))
                resA.append(chA)
                resB.append(chB)

            if self.readout_mode in ['TraceIQ', 'SEQ_TraceIQ']:
                _res = np.array([resA, resB])
                if self.readout_mode == 'SEQ_TraceIQ':
                    _res = _res.reshape(self.reshape_tuple)
                    _res = np.moveaxis(_res, *self.moveaxis_sour_tagt)
                _res = np.array(_res).mean(
                    axis=self.shots_axis) if self.shots_avg else np.array(_res)
                return _res
            else:
                resA = np.concatenate(resA, axis=1)
                resB = np.concatenate(resB, axis=1)
                _res = np.array([resA, resB])
                # 将I/Q轴移至末尾
                if self.readout_mode == 'SEQ_IQ':
                    _res = _res.reshape(self.reshape_tuple)
                res = np.moveaxis(_res, *self.moveaxis_sour_tagt)
                res = preprocess(res, para=self.preprocess_para,
                                 mode=self.preprocess_mode)
                if self.shotsdata_level > 0:
                    self.shots_rd.collect(self.shotsdata_index, res)
                    self.shotsdata_index += 1
                if self.shots_avg:
                    res = res.mean(axis=self.shots_axis)
                res = singleShot_process(
                    res, para=self.singleShot_para, mode=self.singleShot_mode)
                res = populationConvert_process(
                    res, para=self.populationConvert_para, mode=self.populationConvert_mode)
                return res
        else:
            res = np.full(self.metadata['zshape'], np.nan)
            return res
