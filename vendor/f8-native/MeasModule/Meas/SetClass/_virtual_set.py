# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.Register import config_template
from QOS.Frame import setClassTemplate

__all__ = [
    'virtual_set',
]

class virtual_set(setClassTemplate):
    
    setting_template={}
    config_template=config_template

    async def set_func(self,cfg=None,st=None,**kw):
        # cfg=self.config_init if cfg is None else cfg
        # st=self.setting_init if st is None else st
        # e_t=self.exp_table(cfg,st)
        # await self._set(e_t)
        pass