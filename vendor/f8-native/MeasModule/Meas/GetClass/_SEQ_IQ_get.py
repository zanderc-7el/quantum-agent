# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from ..SetClass._SEQ_set import SEQ_normal_set
from ._IQ_get import IQ_get

__all__ = [
    'SEQ_IQ_get'
]

class SEQ_IQ_get(IQ_get):
    
    async def start(self,**kw):
        init_set_instance = SEQ_normal_set(self.config_init,self.setting_init,self.um)
        await init_set_instance._start_get(self.config_init,self.setting_init)

    async def end(self,**kw):
        init_set_instance = SEQ_normal_set(self.config_init,self.setting_init,self.um)
        await init_set_instance._start_get(self.config_init,self.setting_init)
