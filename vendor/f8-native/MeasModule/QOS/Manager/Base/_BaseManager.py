# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from QOS.core import ConsManager, asyncmethod, ensure_awaitable, seq_exe, sync_exe, flatten_dict, restore_dict, Namespace
from datetime import datetime
import asyncio
import logging
log = logging.getLogger(__name__)


class BaseManager(object):
    '''适用于 driver/server-Manager 构建路线'''

    __log__ = None

    @property
    def log(self):
        if self.__log__ is None:
            return log
        else:
            return self.__log__

    support_models = []
    """the confirmed models supported by this Manager"""

    manager_type = 'BaseManager'

    quants = []
    '''列表，元素为在Manager中注册的quant_name
    example: quants=['Offset','Output']
    '''

    white_list = []
    '''已注册的quant的白名单，这里的元素不检查是否发生变化，直接设置到仪器'''

    gray_list = []
    '''未注册的quant灰名单，这里的元素直接设置到仪器，不弹出警告'''

    def __init__(self, ins_pool={}, ch_table={}, loop=None, root=None):
        '''
        Parameters:
            ins_pool: 仪器池，仪器名[ins_name]-句柄 组成的字典
            ch_table: 重组通道名[CH]-(仪器名[ins_name]，通道[ch]) 组成的字典，
                        {
                            'CH1': ('dc1',1),
                            'CH2': ('dc1',2),
                            'CH3': ('dc2',1),
                            'CH4': ('dc2',2),
                        }
        '''

        self.ins_pool = ins_pool
        self.ch_table = ch_table
        self.CHs = list(ch_table.keys())
        self.ins_table = self._extract_ins_table(ch_table)
        self.handle = {}
        self.loop = asyncio.get_event_loop() if loop is None else loop
        self.root = root
        if isinstance(root, Namespace):
            self.cfg_backend = 'redis'
        else:
            self.cfg_backend = 'dict'
        self.updatecfg()

    def __getattr__(self, item):
        if item in self.handle:
            return self.handle[item]
        elif item in self.CHs:
            ins_handle, _ = self._get_handle_ch(CH=item)
            return ins_handle
        else:
            raise AttributeError(f'Not Find Attr: {item} !')

    @property
    def config(self):
        return self.cfg.todict()

    def _extract_ins_table(self, ch_table):
        '''ins_table: 反向的仪器名和重组通道的表，格式为 {
            'dc1':['CH1','CH2'],
            'dc2':['CH3','CH4'],
        }
        '''
        ins_table = {}
        for v in ch_table.values():
            ins_name, _ = v
            ins_table.update({ins_name: []})
        for k, v in ch_table.items():
            ins_name, _ = v
            ins_table[ins_name].append(k)
        return ins_table

    def _get_handle_ch(self, CH):
        ins_name, ch = self.ch_table[CH]
        ins_handle = self.handle[ins_name]
        return ins_handle, ch

    @staticmethod
    def newconfig(CHs=[], quantnamelist=[], init_config={}):
        '''generate a new config
        CHs: e.g. ['CH1','CH2','CH3','CH4']
        quantnamelist: e.g. ['Offset','Output']
        init_config: e.g. {'CH1':{'Offset':1}}
        '''
        config = {}
        for i in CHs:
            _cfg = {}
            for qnm in quantnamelist:
                v = init_config.get(i, {}).get(qnm, None)
                _cfg.update({qnm: v})
            config.update({i: _cfg})
        return config

    def updatecfg(self, conf=None):
        if conf is None:
            config = self.newconfig(self.CHs, self.quants)
        else:
            flat_config = flatten_dict(self.config)
            flat_conf = flatten_dict(conf)
            flat_config.update(flat_conf)
            config = restore_dict(flat_config)
        if self.cfg_backend == 'redis':
            self.root['UManager'][self.manager_type] = config
            self.cfg = ConsManager(self.root['UManager'][self.manager_type])
        else:
            self.cfg = ConsManager(config)

    async def get_attr(self, attr='config'):
        assert hasattr(self, attr), f'Not Find attr: {attr}'
        return getattr(self, attr)

    async def performOpen(self, **kw):
        for k in self.ins_table.keys():
            h = self.ins_pool.get(k)
            self.handle.update({k: h})

    async def performClose(self, **kw):
        self.handle = {}

    async def open(self, **kw):
        await self.performOpen(**kw)
        self.log.info(
            f'{datetime.now()}    Open Instrument Manager: {self.manager_type}')

    async def close(self, **kw):
        await self.performClose(**kw)
        self.log.info(
            f'{datetime.now()}    Close Instrument Manager: {self.manager_type}')

    async def beforeSet(self):
        handle_list = [self.ins_pool[k] for k in self.ins_table.keys()]
        tasklist = [asyncmethod(self.loop, handle.beforeSet)
                    for handle in handle_list]
        await asyncio.gather(*tasklist)

    async def afterSet(self):
        handle_list = [self.ins_pool[k] for k in self.ins_table.keys()]
        tasklist = [asyncmethod(self.loop, handle.afterSet)
                    for handle in handle_list]
        await asyncio.gather(*tasklist)

    async def beforeGet(self):
        handle_list = [self.ins_pool[k] for k in self.ins_table.keys()]
        tasklist = [asyncmethod(self.loop, handle.beforeGet)
                    for handle in handle_list]
        await asyncio.gather(*tasklist)

    async def afterGet(self):
        handle_list = [self.ins_pool[k] for k in self.ins_table.keys()]
        tasklist = [asyncmethod(self.loop, handle.afterGet)
                    for handle in handle_list]
        await asyncio.gather(*tasklist)

    async def performSetValue(self, ins_handle, quant_name, value, ch, **kw):
        await asyncmethod(self.loop, ins_handle.setValue, quant_name, value, ch=ch, **kw)

    async def performGetValue(self, ins_handle, quant_name, ch, **kw):
        res = await asyncmethod(self.loop, ins_handle.getValue, quant_name, ch=ch, **kw)
        return res

    async def setValue(self, quant_name, value, CH=None, **kw):
        if CH is None:
            assert quant_name.count(
                '.') == 1, f'{quant_name} should contain CH !'
            CH, quant_name = quant_name.split('.')
        if value is not None:
            if quant_name in self.quants:
                check = False if quant_name in self.white_list else True  # 如果在白名单里，则不检查是否发生变化
                b1 = self.cfg.set([CH, quant_name], value,
                                  check=check)  # True表示参数改变
            else:  # 未在 quants 里注册的参量直接设入仪器，并发出警告
                b1 = True
                if quant_name not in self.gray_list:  # 如果不在灰名单里，则弹出警告，后面仍然向仪器设置
                    self.log.warning(
                        f'WARNING: quant {CH}.{quant_name} not register in {self.manager_type}-Manager!')
            if b1:  # 根据参数变化情况确定是否设入仪器
                ins_handle, ch = self._get_handle_ch(CH)
                if ins_handle is None:
                    print(f"ERROR:ins_handle is None, {self.manager_type}.{CH}.{quant_name}")
                await self.performSetValue(ins_handle, quant_name, value, ch, **kw)
                self.log.info('%s    Set Value of CH-%s: %s --> %s' %
                              (datetime.now(), CH, quant_name, value))
            else:
                self.log.info('%s    Set Value of CH-%s: %s remain %s' %
                              (datetime.now(), CH, quant_name, value))
        else:
            pass

    async def getValue(self, quant_name, CH=None, **kw):
        if CH is None:
            assert quant_name.count(
                '.') == 1, f'{quant_name} should contain CH !'
            CH, quant_name = quant_name.split('.')
        is_reg = (quant_name in self.quants)
        ins_handle, ch = self._get_handle_ch(CH)
        # print(f'basemanager getvalue {ins_handle}, {ch}')
        value = await self.performGetValue(ins_handle, quant_name, ch, **kw)
        if value is None and is_reg:  # 如果参数读取返回None，且已注册，则直接从cfg读取
            value = self.cfg.get([CH, quant_name])
            self.log.info('%s    Get Value of CH-%s: %s <-- %s (from config)' %
                          (datetime.now(), CH, quant_name, value))
        elif is_reg:  # 如果参数可读，并且已注册，则更新cfg
            self.cfg.set([CH, quant_name], value, check=False)
            self.log.info('%s    Get Value of CH-%s: %s <-- %s (update config)' %
                          (datetime.now(), CH, quant_name, value))
        else:
            if quant_name not in self.gray_list:  # 如果不在灰名单里，则弹出警告
                self.log.warning(
                    f'WARNING: quant {CH}.{quant_name} not register in {self.manager_type}-Manager!')
        return value

    def set_Taskdict(self, setting):
        '''
        Parameters:
            setting: 字典
            {
                CH:{
                    quant_name:value
                }
            }
        '''
        taskdict = {}
        for CH, qv in setting.items():
            ins_name = self.ch_table[CH][0]
            if ins_name not in taskdict.keys():
                taskdict[ins_name] = {}
            for quant_name, value in qv.items():
                taskdict[ins_name].update(
                    {(CH, quant_name): self.setValue(quant_name, value, CH)})
        return taskdict

    def get_Taskdict(self, getting):
        '''
        Parameters:
            getting: 字典
            {
                CH:[
                    quant_name1, quant_name1, ...
                ]
            }
        '''
        taskdict = {}
        for CH, ql in getting.items():
            ins_name = self.ch_table[CH][0]
            if ins_name not in taskdict.keys():
                taskdict[ins_name] = {}
            for quant_name in ql:
                taskdict[ins_name].update(
                    {(CH, quant_name): self.getValue(quant_name, CH)})
        return taskdict

    async def aset(self, setting):
        '''
        Parameters:
            setting: 参考set_Tasklist注释
        '''
        taskdict = self.set_Taskdict(setting)
        sync_taskdict = {ins_name: seq_exe(
            ins_taskdict) for ins_name, ins_taskdict in taskdict.items()}
        await sync_exe(sync_taskdict)

    async def aget(self, getting):
        '''
        Parameters:
            getting: 参考get_Tasklist注释
        Return:
            结果字典，格式如下
                {
                    CH:{
                        quant_name:value
                    }
                }
        '''
        taskdict = self.get_Taskdict(getting)
        sync_taskdict = {ins_name: seq_exe(
            ins_taskdict) for ins_name, ins_taskdict in taskdict.items()}
        res_raw = await sync_exe(sync_taskdict)

        _res1 = {}
        for ins_name, _res0 in res_raw.items():
            for k_tuple, v in _res0:
                _res1.update({'.'.join(k_tuple): v})
        res = restore_dict(_res1)
        return res

    async def reset(self):
        pass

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
