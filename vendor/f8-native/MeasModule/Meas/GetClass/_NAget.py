# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio

from QOS.Register import config_template
from QOS.Frame import getClassTemplate

__all__ = [
    'NAget'
]

class NAget(getClassTemplate):
    ''''''
    setting_template={
        'freq_center':7.1054e9,
        'freq_span':100e6,
        'sweep_points':1001,

        'single_point_get':False, #只读一个点，sweep_points的中间点，即freq_center对应的振幅
        'single_point_background':0,
        'formated':False,
    }
    config_template=config_template
    
    def __init__(self,config=None,setting=None,Umanager=None):
        super().__init__(config,setting,Umanager)

        self.na_CH=config['NA_Meas']['NA']
        self.single_point_get=setting['single_point_get']
        self.single_point_background=setting['single_point_background']
        self.freq_span=setting['freq_span']
        self.sweep_points=setting['sweep_points']
        self.formated=setting.get('formated',False)

        z_unit = 'dB' if self.formated else 'V'
        freq_center=setting['freq_center']
        if setting['single_point_get']:
            if isinstance(freq_center,(float,np.ndarray)):
                freq_center=np.array([freq_center]).flatten()
                zshape=len(freq_center)
            elif isinstance(freq_center,(list, tuple, dict)):
                zshape=len(freq_center)
            else:
                raise Exception(f"freq_center {freq_center} should be float, list, tuple or np.ndarray!")
            self.metadata={
                'zshape':zshape,
                'z_label':['Amplitude'],
                'z_unit':[z_unit],
                'axis_get':[],
                'axis_unit':[],
            } 
        else:
            assert isinstance(freq_center,float),f"freq_center {freq_center} isn't float!"
            self.metadata={
                'zshape':1,
                'z_label':['S21'],
                'z_unit':[z_unit],
                'axis_get':['Frequency'],
                'axis_unit':['Hz'],
            }

    async def get_func(self,cfg=None,st=None,mask_state=True,**kw):
        ''''''
        if mask_state:
            if self.single_point_get:
                res = []
                freq_center=st['freq_center']
                if isinstance(freq_center,(float,np.ndarray)):
                    freq_center=np.array([freq_center]).flatten()
                elif isinstance(freq_center,dict):
                    freq_center=freq_center.values()
                for f_cen in freq_center:
                    await self.um.setValue(self.na_CH+'.Frequency center',f_cen)
                    if self.formated:
                        z = await self.um.getValue(self.na_CH+'.Trace')
                    else:
                        z = await self.um.getValue(self.na_CH+'.S')
                    if self.freq_span<1000:
                        _z=np.mean(z)-self.single_point_background
                    else:
                        idx = int(self.sweep_points/2)
                        _z = z[idx]-self.single_point_background
                    res.append(_z)
                return res
            else:
                await self.um.setValue(self.na_CH+'.Frequency center',st['freq_center'])
                # await self.um.setValue(f'NA.{self.na_CH}.Frequency center', st['freq_center'])
                if self.formated:
                    z = await self.um.getValue(self.na_CH+'.Trace')
                else:
                    z = await self.um.getValue(self.na_CH+'.S')
                freq = await self.um.getValue(self.na_CH+'.Frequencies')
                return freq,z
        else:
            if self.single_point_get:
                return [np.nan]*self.metadata['zshape']
            else:
                freq = await self.um.getValue(self.na_CH+'.Frequencies')
                z = np.full_like(freq,np.nan)
                return freq,z
    