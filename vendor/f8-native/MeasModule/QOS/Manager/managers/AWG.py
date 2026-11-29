# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from QOS.Manager import BaseManager
import logging
log = logging.getLogger(__name__)


class Manager(BaseManager):
    '''适用于 driver-Manager 这种构建路线'''
    __log__ = log

    support_models = ['PGAWG']

    manager_type = 'AWG'

    quants = [
        'Amplitude', 'Offset', 'Output', 'Waveform', 'triggerDelay', 'Delay', 'Marker1', 'Marker2', 'Marker3', 'Marker4'
    ]

    white_list = []
    '''已注册的quant的白名单，这里的元素不检查是否发生变化，直接设置到仪器'''

    gray_list = []
    '''未注册的quant灰名单，这里的元素直接设置到仪器，不弹出警告'''

    # async def performSetValue(self, ins_handle, quant_name, value, ch):
    #     model=ins_handle.model
    #     if quant_name in ['Marker1','Marker2','Marker3','Marker4']:
    #         pass
    #     else:
    #         await super().performSetValue(ins_handle, quant_name, value, ch)

    # async def performGetValue(self, ins_handle, quant_name, ch):
    #     model=ins_handle.model
    #     value=await super().performGetValue(ins_handle, quant_name, ch)
    #     return value

    async def reset(self):
        reset_dict = {CH: {'Offset': 0} for CH in self.CHs}
        await self.aset(reset_dict)
