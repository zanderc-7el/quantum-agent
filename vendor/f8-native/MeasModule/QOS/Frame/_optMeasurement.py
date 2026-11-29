# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.core import ensure_awaitable, asyncmethod
from QOS.Collector import redisRecord
from QOS.Tools.utils import MeasProgressBar
from QOS.Tools.optimize import Optimizer as defaultOptimizer

from ._asyncMeasurement import asyncMeasurement

__all__ = [
    'optMeasurement',
]


class optMeasurement(asyncMeasurement):
    '''
    '''
    async def measure(self, opt_config={}, opt_list=[], wait=0.001, bar_mode='default', disp=True, Optimizer=None, object_func=None,
                      initialize=None, finalize=None, before_set=None, after_set=None, before_get=None, after_get=None, **rd_kw):
        '''
        Parameters:
            opt_list: 
                比如，[
                    off_I,off_Q
                ]
            opt_config: opt_list里key和其对应的地址以及额外的其他参数，
                比如，{

                    'name' : 'IQ_cali' ,
                    'maxsize':1000,   # 最大迭代次数
                    'opt_kw':{
                        'start':[0,0],
                        'senstive':None,
                        'dec':None,
                        'high':None,
                        'low':None,
                        'fluctuation':0.1,
                    }

                    'off_I': 'st.off_I', # cfg/st中的key
                    'off_Q': 'st.off_Q',
                    'unit':{
                        'off_I':'V',
                        'off_Q':'V'
                    }
                }
            disp: bool，是否展示每步的优化结果
            before_set/after_set/before_get/after_get: 自定义的触发脚本，在一些特殊情况下使用，
                接收 key为(cfg,st,um,rd)的字典作为参数，返回值为 (cfg,st) 元组
        '''
        # UManager 信息
        if self.um is not None:
            # um_config = await ensure_awaitable(self.um.get_attr, 'config') #内容太大
            um_config = None
            um_ch_table = await ensure_awaitable(self.um.get_attr, 'ch_table')
            um_ins_info = await self.um.get_ins_info()
        else:
            um_config, um_ch_table, um_ins_info = None, None, None
        # Label/Unit 信息
        axis_label = ['Step']
        axis_unit = ['num']
        z_label = opt_list+self.get_class.metadata['z_label']
        z_unit = [opt_config.get('unit', {}).get(k, 'a.u.')
                  for k in opt_list]+self.get_class.metadata['z_unit']
        # redisRecord 信息
        name = opt_config['name']
        dim = 1
        zshape = len(z_label)
        rd = redisRecord(name, dim, zshape, **rd_kw)
        # 优化器
        Optimizer = defaultOptimizer if Optimizer is None else Optimizer
        optimizer = Optimizer(**opt_config['opt_kw'])
        # 进度条信息: 这里有两种模式 cmd/jupyter, jupyter模式在命令行运行时无效
        maxsize = opt_config['maxsize']
        bar = MeasProgressBar(
            max_value=maxsize, description=name, hiden=False, mode=bar_mode)
        # 插入点函数
        object_func = (
            lambda *arg: arg) if object_func is None else object_func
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
                    opt_config=opt_config, opt_list=opt_list
                )
                rd.updateParaSpace(**ParaSpace)
                rd.set_label(axis_label=axis_label, z_label=z_label)
                rd.set_unit(axis_unit=axis_unit, z_unit=z_unit)

                # 执行触发函数initialize
                cfg = self.temp.get('cfg')
                st = self.temp.get('st')
                cache = self.temp.get('cache')
                await asyncmethod(self.loop, initialize,
                                  cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                # 测量循环
                idx = 0
                # last_save_task = None
                while idx < maxsize:
                    suggested = optimizer.ask()
                    keydict = {opt_config[k]: v for k,
                               v in zip(opt_list, suggested)}

                    self.temp.update(keydict)
                    # 这里cfg,st为NameSpace实例或字典，用法与字典一致
                    cfg = self.temp.get('cfg')
                    st = self.temp.get('st')
                    cache = self.temp.get('cache')

                    # 执行触发函数before_set
                    await asyncmethod(self.loop, before_set,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                    key_changed = self.temp.key_changed if idx > 0 else None
                    await self.set_class.set_func(cfg, st, key_changed=key_changed)
                    self.temp.key_changed.clear()  # 清空key_changed集合
                    # 执行触发函数after_set
                    await asyncmethod(self.loop, after_set,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                    await asyncio.sleep(wait)
                    # 执行触发函数before_get
                    await asyncmethod(self.loop, before_get,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                    res = await self.get_class.get_func(cfg, st)
                    # 执行触发函数after_get
                    await asyncmethod(self.loop, after_get,
                                      idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)

                    est = object_func(res)
                    # if last_save_task is not None:
                    #     await last_save_task
                    if isinstance(est, tuple):
                        # 如果是元组，则认为返回值的第一个数是参数的评估结果
                        result = optimizer.tell(suggested, est[0])
                        rd.collect(idx, *suggested, *est)
                        # collect_coroutine = asyncmethod(self.loop, rd.collect,
                        #                                 idx, *suggested, *res)
                    else:
                        # 如果不是元组，则返回值直接为参数的评估结果
                        result = optimizer.tell(suggested, est)
                        rd.collect(idx, *suggested, est)
                        # collect_coroutine = asyncmethod(self.loop, rd.collect,
                        #                                 idx, *suggested, res)
                    # last_save_task = asyncio.create_task(collect_coroutine)
                    if disp:
                        print(idx, '  paras:', suggested, '  result:', res)
                    bar.next()
                    idx += 1
                # if last_save_task is not None:
                #     await last_save_task
                # 执行触发函数finalize
                cfg = self.temp.get('cfg')
                st = self.temp.get('st')
                cache = self.temp.get('cache')
                await asyncmethod(self.loop, finalize,
                                  cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
        if disp:
            print('optmize result: ', result)
        return optimizer.result
