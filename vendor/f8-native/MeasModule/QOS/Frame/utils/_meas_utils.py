# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import time

from QOS.Tools.utils import MeasProgressBar
from QOS.Collector import redisRecord

__all__ = [
    'repeat_measure', 'iter_measure',
]


async def repeat_measure(meas, meas_arg=[], meas_kw={}, repeats=1e6, delta_time=240, wait=0, bar_mode='jupyter', **rd_kw):
    '''简单的重复一个测量多次
    Parameters: 
        meas: 一个异步测量函数，要求返回结果为redisRecord实例
        meas_arg, meas_kw: meas函数的参数
        repeat: 重复次数
        delta_time: 测量最大时间，单位 小时，达到重复次数或者最大测量时间则停止测量
        wait: 重复测量之间的间隔,单位 秒
    Return:
        返回一个redisRecord实例
    '''
    try:
        start_tick = time.time()
        _delta = delta_time*3600

        bar = MeasProgressBar(
            max_value=repeats, description='Repeat Measure', hiden=False, mode=bar_mode)
        with bar:
            idx, tick = 0, time.time()
            while idx < repeats and tick-start_tick < _delta:
                rd = await meas(*meas_arg, **meas_kw)
                if idx == 0:
                    name = 'Repeat_'+rd.name
                    rdn = redisRecord(name, rd.collector.dim+1,
                                      rd.collector.zshape, **rd_kw)
                    rdn.delete()

                    ParaSpace = rd.ParaSpace
                    tags = [*rd.tags, 'Repeat Measure']
                    ParaSpace.update(tags=tags)
                    rdn.updateParaSpace(**ParaSpace)

                    axis_label, z_label = rd.label
                    axis_label.insert(0, 'repeat')
                    axis_unit, z_unit = rd.unit
                    axis_unit.insert(0, 'num')

                    rdn.set_label(axis_label=axis_label, z_label=z_label)
                    rdn.set_unit(axis_unit=axis_unit, z_unit=z_unit)
                rdn.collect(idx, *rd.data)
                idx, tick = idx+1, time.time()
                bar.next()
                await asyncio.sleep(wait)
        return rdn
    except Exception as e:
        raise e
    finally:
        rdn.save()


async def iter_measure(iter_func, iter_list, meas, meas_arg=[], meas_kw={}, wait=0, bar_mode='jupyter', **rd_kw):
    try:
        bar = MeasProgressBar(max_value=len(
            iter_list), description='Iter Measure', hiden=False, mode=bar_mode)
        with bar:
            for i, (k, v, u) in enumerate(iter_func(iter_list)):  # k是字符串，v是一个数，不能是列表元组等，u是单位
                rd = await meas(*meas_arg, **meas_kw)
                if i == 0:
                    name = rd.name+f'_{k}'
                    rdn = redisRecord(name, rd.collector.dim+1,
                                      rd.collector.zshape, **rd_kw)
                    rdn.delete()

                    ParaSpace = rd.ParaSpace
                    tags = [*rd.tags, 'Iter Measure']
                    ParaSpace.update(tags=tags)
                    rdn.updateParaSpace(**ParaSpace)

                    axis_label, z_label = rd.label
                    axis_label.insert(0, k)
                    axis_unit, z_unit = rd.unit
                    axis_unit.insert(0, u)

                    rdn.set_label(axis_label=axis_label, z_label=z_label)
                    rdn.set_unit(axis_unit=axis_unit, z_unit=z_unit)
                rdn.collect(v, *rd.data)
                bar.next()
                await asyncio.sleep(wait)
        return rdn
    except Exception as e:
        raise e
    finally:
        rdn.save()
