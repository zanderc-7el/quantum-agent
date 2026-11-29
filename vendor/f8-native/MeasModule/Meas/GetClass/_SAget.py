# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio

from QOS.Register import config_template
from QOS.Frame import getClassTemplate

__all__ = [
    'SAget'
]

class SAget(getClassTemplate):
    '''description doc'''
    setting_template={
        'Frequency center':6.5e9,
        'Frequency span':500e6,
        'Sweep Points':1001,

        'signalfreq':6.5e9, 
        'signalbandwidth':10e6, 
        'average':1,

        'mode':'AMP',
        'sign':1, #往小优化正号，往大优化负号
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        '''docstr'''
        super().__init__(config,setting,Umanager)
        self.mode=setting['mode']
        self.sign=setting['sign']
        
        if self.mode in ['Trace']:
            self.metadata={
                'zshape':1,
                'z_label':['Spec Power'],
                'z_unit':['dBm'],
                'axis_get':['Frequency'],
                'axis_unit':['Hz'],
            }
        elif self.mode in ['AMP']:
            self.metadata={
                'zshape':1,
                'z_label':['AMP'],
                'z_unit':['dBm'],
                'axis_get':[],
                'axis_unit':[],
            }
        elif self.mode in ['SNR']:
            self.metadata={
                'zshape':1,
                'z_label':['SNR'],
                'z_unit':['dB'],
                'axis_get':[],
                'axis_unit':[],
            }
    
    # async def start(self):
    #     e_t=[
    #         ('SA.CH1.Frequency center',         self.setting_init['Frequency center']),
    #         ('SA.CH1.Frequency span',           self.setting_init['Frequency span']),
    #         ('SA.CH1.Sweep Points',             self.setting_init['Sweep Points']),
    #         ('SA.CH1.signalfreq',               self.setting_init['signalfreq']),
    #         ('SA.CH1.signalbandwidth',          self.setting_init['signalbandwidth']),
    #         ('SA.CH1.average',                  self.setting_init['average']),
    #     ]
    #     await self._set(e_t)
    #     await asyncio.sleep(6)

    async def get_func(self,cfg=None,st=None,mask_state=True,**kw):
        '''必要的方法 
        '''
        e_t=[
            ('SA.CH1.Frequency center',         st['Frequency center']),
            ('SA.CH1.Frequency span',           st['Frequency span']),
            ('SA.CH1.Sweep Points',             st['Sweep Points']),
            ('SA.CH1.signalfreq',               st['signalfreq']),
            ('SA.CH1.signalbandwidth',          st['signalbandwidth']),
            ('SA.CH1.average',                  st['average']),
        ]
        await self._set(e_t)

        if mask_state:
            if self.mode in ['Trace']:
                freq=await self.um.getValue(f'SA.CH1.Frequency')
                trace=await self.um.getValue(f'SA.CH1.Trace')
                res=freq,trace
            else:
                res=await self.um.getValue(f'SA.CH1.{self.mode}')
                res=res*self.sign
            return res
        else:
            if self.mode in ['Trace']:
                freq=await self.um.getValue(f'SA.CH1.Frequency')
                trace=np.full_like(freq,np.nan)
                return freq,trace
            else:
                return np.nan
