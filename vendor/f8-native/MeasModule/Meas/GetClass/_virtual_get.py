# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio

from QOS.Register import config_template
from QOS.Frame import getClassTemplate

__all__ = [
    'virtual_get',
]

class virtual_get(getClassTemplate):
    '''
    '''
    setting_template={
        'i':0,
        'j':0,
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        super().__init__(config,setting,Umanager)
        self.metadata={
                'zshape':2,
                'z_label':['Cos','Sin'],
                'z_unit':['a.u.','a.u.'],
                'axis_get':[],
                'axis_unit':[],
            }

    def res_func(self,cfg,st):
        i=st.get('i',0)
        j=st.get('j',0)
        z1=np.cos(i*j)
        z2=np.sin(i*j)
        return z1,z2

    async def get_func(self,cfg,st,**kw):
        ''''''
        res=self.res_func(cfg,st)
        return res
