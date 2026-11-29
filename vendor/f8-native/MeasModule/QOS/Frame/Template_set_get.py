# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import numpy as np
from contextlib import asynccontextmanager

from QOS.core import restore_dict


__all__ = [
    'setClassTemplate', 'getClassTemplate'
]


class setClassTemplate(object):
    '''在新版的QOS包里，传入的cfg/st等都为NameSpace实例，注意与字典的差别'''
    setting_template = {}
    config_template = {}

    def __init__(self, config=None, setting=None, Umanager=None):
        self.config_init = config
        self.setting_init = setting
        self.um = Umanager

    @asynccontextmanager
    async def start_end(self, **kw):
        await self.start(**kw)
        yield
        await self.end(**kw)

    async def start(self, **kw):
        # await self.set_func(self.config_init, self.setting_init)
        pass

    async def end(self, **kw):
        # await self.set_func(self.config_init, self.setting_init)
        pass

    def exp_table(self, cfg, st, **kw):
        '''exp_table=[((lambda cfg,st:cfg.CH+'.Offset'),(lambda cfg,st:st.Offset))]'''
        e_t = []
        return e_t

    async def _set(self, e_t):
        _ins_setting = {}
        for k, v in e_t:
            if (k is None) or (v is None):
                pass
            elif k.count('.') == 2:
                _ins_setting.update({k: v})
        ins_setting = restore_dict(_ins_setting)
        await self.um.aset(ins_setting)

    async def set_func(self, cfg=None, st=None, **kw):
        cfg = self.config_init if cfg is None else cfg
        st = self.setting_init if st is None else st
        e_t = self.exp_table(cfg, st, **kw)
        await self._set(e_t)


class getClassTemplate(object):
    '''在新版的QOS包里，传入的cfg/st等都为NameSpace实例，注意与字典的差别'''
    setting_template = {}
    config_template = {}

    def __init__(self, config={}, setting={}, Umanager=None):
        '''doc'''
        self.config_init = config
        self.setting_init = setting
        self.um = Umanager

        self.metadata = {
            'zshape': 1,
            'z_label': [],
            'z_unit': [],
            'axis_get': [],
            'axis_unit': [],
        }

    @asynccontextmanager
    async def start_end(self, **kw):
        await self.start(**kw)
        yield
        await self.end(**kw)

    async def start(self, **kw):
        pass

    async def end(self, **kw):
        pass

    async def _set(self, e_t):
        _ins_setting = {}
        for k, v in e_t:
            if (k is None) or (v is None):
                pass
            elif k.count('.') == 2:
                _ins_setting.update({k: v})
        ins_setting = restore_dict(_ins_setting)
        await self.um.aset(ins_setting)

    async def get_func(self, cfg=None, st=None, mask_state=True, **kw):
        '''必要的方法 '''
        if mask_state:
            cfg = self.config_init if cfg is None else cfg
            st = self.setting_init if st is None else st
            res = np.ones(self.metadata['zshape'])
        else:
            res = np.full(self.metadata['zshape'], np.nan)
        return res
