# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from QOS.core import seq_exe, sync_exe, ensure_awaitable, restore_dict, asyncmethod, Namespace
from datetime import datetime
import importlib
import asyncio
import logging
log = logging.getLogger(__name__)


class UManager(object):
    '''适用于 driver/server-Manager-UManager 构建路线，实现了 driver/server 构建路线的统一'''
    manager_type = 'UManager'

    __log__ = log

    @property
    def log(self):
        if self.__log__ is None:
            return log
        else:
            return self.__log__

    def __init__(self, ins_pool={}, ch_table={}, loop=None, root=None):
        '''
        Parameters:
            ins_pool: 仪器池，仪器名[ins_name]-句柄 组成的字典 
            ch_table: 
                {
                    'DC': {
                        'CH1': ('dc1',1),
                        'CH2': ('dc1',2),
                        'CH3': ('dc2',1),
                        'CH4': ('dc2',2),
                    },
                    'AWG':{
                        'CH1': ('awg1',1),
                        'CH2': ('awg1',2),
                        'CH3': ('awg1',3),
                        'CH4': ('awg1',4),
                    }
                }
        '''
        self.ins_pool = ins_pool
        self.ch_table = ch_table
        self.handle = {}
        self.loop = asyncio.get_event_loop() if loop is None else loop
        self.root = root
        if isinstance(root, Namespace):
            self.cfg_backend = 'redis'
            self.root['UManager'] = ch_table
        else:
            self.cfg_backend = 'dict'

    def __getattr__(self, item):
        if item in self.handle:
            return self.handle[item]
        else:
            raise AttributeError(f'Not Find Attr: {item} !')

    @property
    def config(self):
        if self.cfg_backend == 'redis':
            return self.root['UManager'].snapshot()
        else:
            conf = {}
            for k, h in self.handle.items():
                _conf = h.config
                conf.update({k: _conf})
            return conf

    async def get_ins_info(self):
        _ins_info = {}
        for name, ins in self.ins_pool.items():
            try:
                model = await ensure_awaitable(ins.get_attr, 'model')
                addr = await ensure_awaitable(ins.get_attr, 'addr')
                info = (model, addr)
            except:
                info = ('qurpc_server', '')
            _ins_info.update({name: info})
        return _ins_info

    def updatecfg(self, conf=None):
        if conf is None:
            for mgr_handle in self.handle.values():
                mgr_handle.updatecfg(conf=None)
        else:
            for mgr_name, mgr_handle in self.handle.items():
                mgr_conf = conf.get(mgr_name, None)
                if mgr_conf:
                    mgr_handle.updatecfg(conf=mgr_conf)

    def __loadManager(self, name):
        # mod = importlib.import_module(f'..{name}',package=__name__)
        mod = importlib.import_module(f'QOS.Manager.managers.{name}')
        manager = getattr(mod, 'Manager')
        return manager

    def _gen_mgr_handle(self, name):
        Manager = self.__loadManager(name)
        assert Manager is not None, f'Not Find Manager: {name}!'
        h = Manager(ins_pool=self.ins_pool,
                    ch_table=self.ch_table[name], loop=self.loop, root=self.root)
        return h

    def _get_handle_ch(self, CH=''):
        '''CH: 比如'DC.CH1', 则返回对应的handle和ch '''
        mgr, mgrCH = CH.split('.')
        driver_handle, ch = self.handle[mgr]._get_handle_ch(mgrCH)
        return driver_handle, ch

    async def get_attr(self, attr='config'):
        assert hasattr(self, attr), f'Not Find attr: {attr}'
        return getattr(self, attr)

    async def performOpen(self, **kw):
        for mgr_name in self.ch_table.keys():
            h = self._gen_mgr_handle(mgr_name)
            await h.open()
            self.handle.update({mgr_name: h})

    async def performClose(self, **kw):
        for h in self.handle.values():
            await h.close()
        self.handle = {}

    async def open(self, **kw):
        await self.performOpen(**kw)
        self.log.info(f'{datetime.now()}    Open U Manager!')

    async def close(self, **kw):
        await self.performClose(**kw)
        self.log.info(f'{datetime.now()}    Close U Manager!')

    async def beforeSet(self, **kw):
        tasklist = [asyncmethod(self.loop, ins.beforeSet)
                    for ins in self.ins_pool.values()]
        await asyncio.gather(*tasklist)

    async def afterSet(self, **kw):
        tasklist = [asyncmethod(self.loop, ins.afterSet)
                    for ins in self.ins_pool.values()]
        await asyncio.gather(*tasklist)

    async def beforeGet(self, **kw):
        tasklist = [asyncmethod(self.loop, ins.beforeGet)
                    for ins in self.ins_pool.values()]
        await asyncio.gather(*tasklist)

    async def afterGet(self, **kw):
        tasklist = [asyncmethod(self.loop, ins.afterGet)
                    for ins in self.ins_pool.values()]
        await asyncio.gather(*tasklist)

    async def performSetValue(self, mgr_handle, quant_name, value, CH, **kw):
        await mgr_handle.setValue(quant_name, value, CH=CH)

    async def performGetValue(self, mgr_handle, quant_name, CH, **kw):
        return await mgr_handle.getValue(quant_name, CH=CH)

    async def setValue(self, key, value, **kw):
        '''key: 例如 DC.CH1.Offset'''
        mgr_name, CH, quant_name = key.split('.')
        mgr_handle = self.handle[mgr_name]
        await self.performSetValue(mgr_handle, quant_name, value, CH, **kw)
        self.log.info('%s    Set Value of CH-(%s,%s): %s --> %s' %
                      (datetime.now(), mgr_name, CH, quant_name, value))

    async def getValue(self, key, **kw):
        '''key: 例如 DC.CH1.Offset'''
        mgr_name, CH, quant_name = key.split('.')
        mgr_handle = self.handle[mgr_name]
        value = await self.performGetValue(mgr_handle, quant_name, CH, **kw)
        self.log.info('%s    Get Value of CH-(%s,%s): %s <-- %s' %
                      (datetime.now(), mgr_name, CH, quant_name, value))
        return value

    def set_Taskdict(self, setting):
        '''
        Parameters:
            setting: 字典
                {
                    Manager:{
                        CH:{
                            quant_name:value
                        }
                    }
                }
        '''
        taskdict = {}
        for mg, _setting in setting.items():
            mg_handle = self.handle.get(mg, None)
            if mg_handle:  # 如果包含这个manager就正常收集任务
                _taskdict = mg_handle.set_Taskdict(_setting)
                for ins_name, ins_taskdict in _taskdict.items():
                    ins_taskdict_1 = {(mg, *k): v for k,
                                      v in ins_taskdict.items()}
                    if ins_name in taskdict.keys():
                        taskdict[ins_name].update(ins_taskdict_1)
                    else:
                        taskdict[ins_name] = ins_taskdict_1
            else:  # 如果找不到manager，则跳过收集任务
                self.log.warning('%s    Umanager中没有manager：%s！' %
                                 (datetime.now(), mg))
        return taskdict

    def get_Taskdict(self, getting):
        '''
        Parameters:
            getting: 字典
                {
                    Manager:{
                        CH:[
                            quant_name1, quant_name2, ...
                        ]
                    }
                }
        '''
        taskdict = {}
        for mg, _getting in getting.items():
            mg_handle = self.handle.get(mg, None)
            if mg_handle:  # 如果包含这个manager就正常收集任务
                _taskdict = mg_handle.get_Taskdict(_getting)
                for ins_name, ins_taskdict in _taskdict.items():
                    ins_taskdict_1 = {(mg, *k): v for k,
                                      v in ins_taskdict.items()}
                    if ins_name in taskdict.keys():
                        taskdict[ins_name].update(ins_taskdict_1)
                    else:
                        taskdict[ins_name] = ins_taskdict_1
            else:  # 如果找不到manager，则跳过收集任务
                self.log.warning('%s    Umanager中没有manager：%s！' %
                                 (datetime.now(), mg))
        return taskdict

    async def aset(self, setting):
        '''
        Parameters:
            setting: 参考set_Tasklist注释
        '''
        taskdict = self.set_Taskdict(setting)
        sync_taskdict = {ins_name: seq_exe(
            ins_taskdict) for ins_name, ins_taskdict in taskdict.items()}
        await self.beforeSet()
        await sync_exe(sync_taskdict)
        await self.afterSet()

    async def aget(self, getting):
        '''
        Parameters:
            getting: 参考get_Tasklist注释
        Return:
            结果字典，格式如下
                {
                    Manager:{
                        CH:{
                            quant_name:value
                        }
                    }
                }
        '''
        taskdict = self.get_Taskdict(getting)
        sync_taskdict = {ins_name: seq_exe(
            ins_taskdict) for ins_name, ins_taskdict in taskdict.items()}
        await self.beforeGet()
        res_raw = await sync_exe(sync_taskdict)
        await self.afterGet()

        _res1 = {}
        for ins_name, _res0 in res_raw.items():
            for k_tuple, v in _res0.items():
                _res1.update({'.'.join(k_tuple): v})
        res = restore_dict(_res1)
        return res

    async def reset(self):
        self.updatecfg()
        for mgr_handle in self.handle.values():
            await mgr_handle.reset()

    def set(self, setting, loop=None):
        '''
        Parameters:
            setting: 参考set_Tasklist注释
        '''
        task = asyncio.ensure_future(self.aset(setting))
        loop = self.loop if loop is None else loop
        loop.run_until_complete(task)

    def get(self, getting, loop=None):
        '''
        Parameters:
            getting: 参考get_Tasklist注释
        '''
        task = asyncio.ensure_future(self.aget(getting))
        loop = self.loop if loop is None else loop
        res = loop.run_until_complete(task)
        return res
