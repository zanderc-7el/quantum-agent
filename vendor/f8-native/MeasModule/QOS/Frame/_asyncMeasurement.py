# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .Template_set_get import getClassTemplate, setClassTemplate
from QOS.WorkSpace import QOS_WORKSPACE, getPara
from QOS.core import ConsManager, ensure_awaitable, asyncmethod
from QOS.Exceptions import QOSException
from QOS.Tools.utils import MeasProgressBar
from QOS.Collector import redisRecord
import asyncio
import time
import copy
import functools
import itertools
import numpy as np
from datetime import datetime
import logging
log = logging.getLogger(__name__)


__all__ = [
    'CartesianSweepIterator', 'asyncMeasurement',
]


def CartesianSweepIterator(sweep_config={}, sweep_setting={}):
    '''迭代函数，返回一个生成器

    Parameters:
        sweep_config: sweep_setting里key和其对应的地址以及额外的其他参数等，
            比如，{
                'name' : 'S21',

                'Time': 'config.Q1.Gate.pi.width',
                'Amplitude': 'setting.amp',
            }
        sweep_setting: 
            比如，{
                'Time': np.linspace(0,3,4),
                'Amplitude': np.linspace(0,3,4),
            }
    '''
    for arg in itertools.product(*sweep_setting.values()):
        keydict = {sweep_config[k]: v for k,
                   v in zip(sweep_setting.keys(), arg)}
        yield keydict


class asyncMeasurement(object):
    '''
    '''
    _set_class = setClassTemplate
    _get_class = getClassTemplate

    def __init__(self, constrains=[], temp_backend='default',
                 config=None, setting=None, tags=None, Umanager=None, loop=None):
        self.loop = asyncio.get_event_loop() if loop is None else loop
        log.info(f'{datetime.now()}    asyncMeasurement.__init__ begin')
        self.config, self.setting, self.tags, self.um = getPara(
            config, setting, tags, Umanager)
        # 以下过程提取至 getPara 函数
        # self.um = QOS_WORKSPACE['um'] if Umanager is None else Umanager
        root = QOS_WORKSPACE['root']

        # config = root.get('config') if config is None else config
        # self.config = config if isinstance(config,dict) else config.snapshot()
        # setting = root.get('setting') if setting is None else setting
        # self.setting = setting if isinstance(setting,dict) else setting.snapshot()
        # self.tags = root.get('tags') if tags is None else tags

        log.info(
            f'{datetime.now()}    asyncMeasurement.__init__ start generate temp')
        if root is None:  # 如果没有root，强制使用 dict 缓存后端
            temp_backend = 'dict'
        if temp_backend in ['redis']:
            log.info(
                f'{datetime.now()}    asyncMeasurement.__init__ start generate temp: redis 0')
            temp_dict = {'cfg': self.config, 'st': self.setting, 'cache': {}}
            root.set('temp', temp_dict)
            self.temp = ConsManager(root.get('temp'), constrains=constrains)
            log.info(
                f'{datetime.now()}    asyncMeasurement.__init__ start generate temp: redis 1')
        elif temp_backend in ['dict', 'default']:
            log.info(
                f'{datetime.now()}    asyncMeasurement.__init__ start generate temp: dict 0')
            temp_dict = {'cfg': copy.deepcopy(
                self.config), 'st': copy.deepcopy(self.setting), 'cache': {}}
            self.temp = ConsManager(temp_dict, constrains=constrains)
            log.info(
                f'{datetime.now()}    asyncMeasurement.__init__ start generate temp: dict 1')
        else:
            raise QOSException(f'temp_backend {temp_backend} not support !')
        log.info(
            f'{datetime.now()}    asyncMeasurement.__init__ end generate temp')

        # self.config = self.temp.get('cfg')
        # self.setting = self.temp.get('st')

        self.set_class = self._set_class(
            self.config, self.setting, Umanager=self.um)  # 实例化
        self.get_class = self._get_class(
            self.config, self.setting, Umanager=self.um)  # 实例化
        log.info(f'{datetime.now()}    asyncMeasurement.__init__ end')

    def prepare(self, **kw):
        self.meas_kw = kw
        return self

    async def run(self):
        return await self.measure(**self.meas_kw)

    async def measure(self, sweep_config={}, sweep_setting={}, wait=0.001, bar_mode='default', mask_func=None,
                      initialize=None, finalize=None, before_set=None, after_set=None, before_get=None, after_get=None, **rd_kw):
        '''
        Parameters:
            sweep_setting: 
                比如，{
                    'Time': np.linspace(0,3,4),
                    'Amplitude': np.linspace(0,3,4),
                }
            sweep_config: sweep_setting里key和其对应的地址以及额外的其他参数，
                比如，{

                    'name' : 'S21' ,

                    'Time': 'cfg.Q1.Gate.pi.width',
                    'Amplitude': 'st.amp',
                    'unit':{
                        'Time':'s',
                        'Amplitude':'V'
                    }
                }
            before_set/after_set/before_get/after_get: 自定义的触发脚本，在一些特殊情况下使用，
                接收 key为(cfg,st,um,rd)的字典作为参数，返回值为 (cfg,st) 元组
        '''
        log.info(f'{datetime.now()}    asyncMeasurement.measure begin')
        # UManager 信息
        if self.um is not None:
            # um_config = await ensure_awaitable(self.um.get_attr, 'config') #内容太大
            um_config = None
            um_ch_table = await ensure_awaitable(self.um.get_attr, 'ch_table')
            um_ins_info = await self.um.get_ins_info()
        else:
            um_config, um_ch_table, um_ins_info = None, None, None
        # Label/Unit 信息
        axis_label = list(sweep_setting.keys()) + \
            self.get_class.metadata['axis_get']
        axis_unit = [sweep_config.get('unit', {}).get(
            k, 'a.u.') for k in sweep_setting.keys()]+self.get_class.metadata['axis_unit']
        z_label = self.get_class.metadata['z_label']
        z_unit = self.get_class.metadata['z_unit']
        # redisRecord 信息
        name = sweep_config['name']
        dim = len(axis_label)
        zshape = self.get_class.metadata['zshape']
        # zshape = zshape[1:]
        rd = redisRecord(name, dim, zshape, **rd_kw)
        # 进度条信息: 这里有两种模式 cmd/jupyter, jupyter模式在命令行运行时无效
        barsize = functools.reduce(
            lambda a, b: a*b, [len(v) for v in sweep_setting.values()], 1)
        bar = MeasProgressBar(
            max_value=barsize, description=name, hiden=False, mode=bar_mode)
        # 掩模函数和插入点函数
        mask_func = (lambda *arg, **
                     kw: True) if mask_func is None else mask_func
        initialize = (
            lambda *arg, **kw: None) if initialize is None else initialize
        before_set = (
            lambda *arg, **kw: None) if before_set is None else before_set
        after_set = (lambda *arg, **
                     kw: None) if after_set is None else after_set
        before_get = (
            lambda *arg, **kw: None) if before_get is None else before_get
        after_get = (lambda *arg, **
                     kw: None) if after_get is None else after_get
        finalize = (lambda *arg, **kw: None) if finalize is None else finalize
        log.info(
            f'{datetime.now()}    asyncMeasurement.measure start measure process!')
        # 测量过程
        async with self.set_class.start_end(), self.get_class.start_end():
            await asyncio.sleep(wait)
            with rd, bar:
                # 初始化 信息收集
                ParaSpace = dict(
                    config=self.config,
                    setting=self.setting,
                    tags=[*self.tags, name],
                    um_config=um_config, um_ch_table=um_ch_table, um_ins_info=um_ins_info,
                    sweep_config=sweep_config, sweep_setting=sweep_setting
                )
                rd.updateParaSpace(**ParaSpace)
                rd.set_label(axis_label=axis_label, z_label=z_label)
                rd.set_unit(axis_unit=axis_unit, z_unit=z_unit)

                log.info(
                    f'{datetime.now()}    asyncMeasurement.measure start measure loop!')
                # 执行触发函数initialize
                cfg = self.temp.get('cfg')
                st = self.temp.get('st')
                cache = self.temp.get('cache')
                await asyncmethod(self.loop, initialize,
                                  cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                # 测量循环
                # last_save_task = None
                for idx, keydict in enumerate(CartesianSweepIterator(sweep_config, sweep_setting)):
                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: start loop!')
                    self.temp.update(keydict)
                    # 这里cfg,st为NameSpace实例或字典，用法与字典一致
                    cfg = self.temp.get('cfg')
                    st = self.temp.get('st')
                    cache = self.temp.get('cache')
                    mask_state = await asyncmethod(self.loop, mask_func,
                                                   *keydict.values(), idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)

                    if mask_state:  # 如果掩模状态为真，则执行set步骤
                        log.info(
                            f'{datetime.now()}    asyncMeasurement.measure measure-loop: start before_set !')
                        # 执行触发函数before_set
                        await asyncmethod(self.loop, before_set,
                                          idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                        log.info(
                            f'{datetime.now()}    asyncMeasurement.measure measure-loop: end before_set, start set_func !')
                        key_changed = self.temp.key_changed if idx > 0 else None
                        await self.set_class.set_func(cfg, st, key_changed=key_changed)
                        self.temp.key_changed.clear()  # 清空key_changed集合
                        log.info(
                            f'{datetime.now()}    asyncMeasurement.measure measure-loop: end set_func, start after_set !')
                        # 执行触发函数after_set
                        await asyncmethod(self.loop, after_set,
                                          idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                        log.info(
                            f'{datetime.now()}    asyncMeasurement.measure measure-loop: end after_set, start wait !')
                        await asyncio.sleep(wait)

                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: end wait, start before_get !')
                    # 执行触发函数before_get
                    await asyncmethod(self.loop, before_get,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: end before_get, start get_func !')
                    res = await self.get_class.get_func(cfg, st, mask_state=mask_state)
                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: end get_func, start after_get !')
                    # 执行触发函数after_get
                    await asyncmethod(self.loop, after_get,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: end after_get, start collect !')

                    # if last_save_task is not None:
                    #     await last_save_task
                    if isinstance(res, tuple):
                        rd.collect(*keydict.values(), *res)
                        # collect_coroutine = asyncmethod(self.loop, rd.collect,
                        #                                 *keydict.values(), *res)
                    else:
                        rd.collect(*keydict.values(), res)
                        # print(res[0].shape)
                        # collect_coroutine = asyncmethod(self.loop, rd.collect,
                        #                                 *keydict.values(), res)
                    # last_save_task = asyncio.create_task(collect_coroutine)
                    bar.next()
                    log.info(
                        f'{datetime.now()}    asyncMeasurement.measure measure-loop: end collect, next loop !')
                # if last_save_task is not None:
                #     await last_save_task
                # 执行触发函数finalize
                cfg = self.temp.get('cfg')
                st = self.temp.get('st')
                cache = self.temp.get('cache')
                await asyncmethod(self.loop, finalize,
                                  cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
        log.info(f'{datetime.now()}    asyncMeasurement.measure end measure!')
        return rd
