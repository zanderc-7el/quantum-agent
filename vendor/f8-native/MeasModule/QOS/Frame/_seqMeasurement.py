# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import functools

from QOS.core import ensure_awaitable, asyncmethod
from QOS.Collector import redisRecord
from QOS.Tools.utils import MeasProgressBar

from ._asyncMeasurement import asyncMeasurement, CartesianSweepIterator

__all__ = [
    'seqMeasurement',
]


class seqMeasurement(asyncMeasurement):

    async def measure(self, sweep_config={}, sweep_setting={}, wait=0.001, bar_mode='default', exec_mode='setget',
                      initialize=None, finalize=None, before_set=None, after_set=None, before_get=None, after_get=None, starting_gun=None, **rd_kw):
        '''
        Parameters:
            sweep_setting: 
                比如，{
                    'Time': np.linspace(0,3,4),
                    'Amplitude': np.linspace(0,3,4),
                }
            sweep_config: sweep_setting里key和其对应的地址以及额外的其他参数，
                比如，{

                    'name' : 'S21',

                    'countPerPlay': 64, #每次播放的轮数，可以整除shots，没有这个key时默认等于shots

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
        shots = self.config['ADC_Meas']['PROB1']['para']['shots']
        countPerPlay = sweep_config.get('countPerPlay', shots)
        # shots应为countPerPlay的整数倍
        assert not (
            shots % countPerPlay), f'shots {shots} is not an integer multiple of countPerPlay {countPerPlay} !'
        assert not (countPerPlay %
                    64), f'countPerPlay {countPerPlay} is not an integer multiple of 64!'
        run_num = int(shots/countPerPlay)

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
        rd = redisRecord(name, dim, zshape, **rd_kw)
        # 进度条信息: 这里有两种模式 cmd/jupyter, jupyter模式在命令行运行时无效
        sweep_size = functools.reduce(
            lambda a, b: a*b, [len(v) for v in sweep_setting.values()], 1)
        barsize_set = sweep_size
        barsize_get = run_num
        bar_set = MeasProgressBar(
            max_value=barsize_set, description=name+'_set', hiden=False, mode=bar_mode)
        bar_get = MeasProgressBar(
            max_value=barsize_get, description=name+'_get', hiden=False, mode=bar_mode)
        # 插入点函数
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
        starting_gun = (
            lambda *arg, **kw: None) if starting_gun is None else starting_gun
        # 测量过程
        # 执行触发函数initialize
        cfg = self.temp.get('cfg')
        st = self.temp.get('st')
        cache = self.temp.get('cache')
        await asyncmethod(self.loop, initialize,
                          cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
        if exec_mode in ['set', 'setget']:
            # 写入波形序列循环
            # set_start_end_kw = {'name':name,'step_num':barsize_set}
            # async with self.set_class.start_end(**set_start_end_kw):
            async with self.set_class.start_end():
                with bar_set:
                    for idx, keydict in enumerate(CartesianSweepIterator(sweep_config, sweep_setting)):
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
                        bar_set.next()

        await asyncio.sleep(wait)

        if exec_mode in ['get', 'setget']:
            # 采集数据循环
            async with self.get_class.start_end():
                with bar_get, rd:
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

                    last_save_task = None
                    for idx in range(run_num):
                        # axis_rpt=list(range(countPerPlay*idx,countPerPlay*(idx+1)))  # 重复次数的轴
                        axis_arg = [*sweep_setting.values()]           # 扫描参数的轴
                        cfg = self.temp.get('cfg')  # 为字典或Namespace
                        st = self.temp.get('st')   # 为字典或Namespace
                        cache = self.temp.get('cache')
                        # 执行触发函数before_get
                        await asyncmethod(self.loop, before_get,
                                          idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
                        await asyncmethod(self.loop, starting_gun,
                                               idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd, shots=countPerPlay*sweep_size)
                        res = await self.get_class.get_func(cfg, st)
                        # 执行触发函数after_get
                        await asyncmethod(self.loop, after_get,
                                          idx=idx, cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)

                        if last_save_task is not None:
                            await last_save_task
                        if isinstance(res, tuple):
                            # rd.collect(*axis_arg, *res)
                            collect_coroutine = asyncmethod(self.loop, rd.collect,
                                                            *axis_arg, *res)
                        else:
                            # rd.collect(*axis_arg, res)
                            collect_coroutine = asyncmethod(self.loop, rd.collect,
                                                            *axis_arg, res)
                        last_save_task = asyncio.create_task(collect_coroutine)
                        bar_get.next()
                    if last_save_task is not None:
                        await last_save_task
        # 执行触发函数finalize
        cfg = self.temp.get('cfg')
        st = self.temp.get('st')
        cache = self.temp.get('cache')
        await asyncmethod(self.loop, finalize,
                          cfg=cfg, st=st, cache=cache, um=self.um, rd=rd)
        return rd
