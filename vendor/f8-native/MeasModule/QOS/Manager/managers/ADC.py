# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from QOS.Manager import BaseManager
import logging
log = logging.getLogger(__name__)


class Manager(BaseManager):
    '''适用于 driver-Manager 这种构建路线'''
    __log__ = log

    support_models = ['ATS9870']

    manager_type = 'ADC'

    quants = [
        'shots', 'triggerDelay', 'TraceIQ', 'avg', 'f_list', 'IQ', 'pointNum', 'coefficient', 'StartCapture','demodPhaseList','demodPointStartList','demodPointLenList'
    ]

    white_list = ['StartCapture']
    '''已注册的quant的白名单，这里的元素不检查是否发生变化，直接设置到仪器'''

    gray_list = [
        'ARange', 'BRange', 'bufferCount', 'repeats', 'trigLevel', 'triggerTimeout',
        'Frequency', 'Power', 'Output', 'Waveforms', 'input_range'
    ]
    '''未注册的quant灰名单，这里的元素直接设置到仪器，不弹出警告'''
