# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio
import time
import copy
import functools
from scipy.optimize.optimize import OptimizeResult

from QOS.core import ConsManager
from QOS.Tools.utils import MeasProgressBar
from QOS.Collector import redisRecord
from .._asyncMeasurement import CartesianSweepIterator

from QOS.Tools.optimize import Optimizer as defaultOptimizer

__all__ = [
    'sweep_experiment', 'optimize_experiment', 'repeat_experiment'
]


async def sweep_experiment(sweep_config, sweep_setting, exp_func,
                           config=None, setting=None, tags=[], constrains=[], bar_mode='jupyter', wait=0, **rd_kw):
    '''exp_func: 除了config和setting需要传入之外，其他参数已经固定的测量函数，并且返回值是rd。例如，
            functools.partial(ADC2.Experiment,sweep_config=sweep_config0,sweep_setting=sweep_setting0,constrains=[],temp_backend='redis',tags=None,Umanager=None,**kw)
    '''
    try:
        name = sweep_config['name']
        # 缓存的约束管理器
        temp_dict = {'cfg': copy.deepcopy(
            config), 'st': copy.deepcopy(setting)}
        sweep_temp = ConsManager(temp_dict, constrains=constrains)
        # 进度条信息: 这里有两种模式 cmd/jupyter, jupyter模式在命令行运行时无效
        barsize = functools.reduce(
            lambda a, b: a*b, [len(v) for v in sweep_setting.values()], 1)
        bar = MeasProgressBar(
            max_value=barsize, description=name, hiden=False, mode=bar_mode)
        # Sweep循环
        with bar:
            for idx, keydict in enumerate(CartesianSweepIterator(sweep_config, sweep_setting)):
                sweep_temp.update(keydict)
                config_exp = sweep_temp.get('cfg')
                setting_exp = sweep_temp.get('st')
                rd = await exp_func(config=config_exp, setting=setting_exp)
                if idx == 0:
                    axis_label_exp, z_label_exp = rd.label
                    axis_unit_exp, z_unit_exp = rd.unit
                    axis_label_swp = list(sweep_setting.keys())
                    axis_unit_swp = [sweep_config.get('unit', {}).get(
                        k, 'a.u.') for k in sweep_setting.keys()]

                    axis_label = axis_label_swp+axis_label_exp
                    axis_unit = axis_unit_swp+axis_unit_exp
                    z_label, z_unit = z_label_exp, z_unit_exp

                    dim = len(axis_label)
                    zshape = rd.collector.zshape
                    rdn = redisRecord(name, dim, zshape, **rd_kw)
                    rdn.delete()

                    ParaSpace_experiment = rd.ParaSpace
                    tags = [*tags, name, 'Sweep Experiment']
                    ParaSpace = dict(
                        sweep_config=sweep_config,
                        sweep_setting=sweep_setting,
                        Experiment=ParaSpace_experiment,
                        tags=tags
                    )

                    rdn.updateParaSpace(**ParaSpace)
                    rdn.set_label(axis_label=axis_label, z_label=z_label)
                    rdn.set_unit(axis_unit=axis_unit, z_unit=z_unit)
                rdn.collect(*keydict.values(), *rd.data)
                bar.next()
                await asyncio.sleep(wait)
        return rdn
    except Exception as e:
        raise e
    finally:
        rdn.save()


async def optimize_experiment(opt_config, opt_list, exp_func, process_func, disp=True, Optimizer=None, optimizer=None,
                              config=None, setting=None, tags=[], constrains=[], bar_mode='jupyter', wait=0, **rd_kw):
    '''
        exp_func: 除了config和setting需要传入之外，其他参数已经固定的测量函数，并且返回值是rd。例如，
            functools.partial(ADC2.Experiment,sweep_config=sweep_config0,sweep_setting=sweep_setting0,constrains=[],temp_backend='redis',tags=None,Umanager=None,**kw)
        process_func: 接收rd对象，返回一个评估值
    '''
    try:
        name = opt_config['name']
        # 缓存的约束管理器
        temp_dict = {'cfg': copy.deepcopy(
            config), 'st': copy.deepcopy(setting)}
        sweep_temp = ConsManager(temp_dict, constrains=constrains)
        # 优化器
        Optimizer = defaultOptimizer if Optimizer is None else Optimizer
        optimizer = Optimizer(
            **opt_config['opt_kw']) if optimizer is None else optimizer
        # 进度条信息: 这里有两种模式 cmd/jupyter, jupyter模式在命令行运行时无效
        maxsize = opt_config['maxsize']
        bar = MeasProgressBar(
            max_value=maxsize, description=name, hiden=False, mode=bar_mode)
        # Sweep循环
        with bar:
            # 测量循环
            idx = 0
            while idx < maxsize:
                suggested = optimizer.ask()
                keydict = {opt_config[k]: v for k,
                           v in zip(opt_list, suggested)}

                sweep_temp.update(keydict)
                config_exp = sweep_temp.get('cfg')
                setting_exp = sweep_temp.get('st')
                rd = await exp_func(config=config_exp, setting=setting_exp)
                if idx == 0:
                    axis_label = ['Step']
                    axis_unit = ['num']
                    z_label = opt_list
                    z_unit = [opt_config.get('unit', {}).get(
                        k, 'a.u.') for k in opt_list]

                    dim = 1
                    zshape = len(opt_list)+1
                    rdn = redisRecord(name, dim, zshape, **rd_kw)
                    rdn.delete()

                    ParaSpace_experiment = rd.ParaSpace
                    tags = [*tags, name, 'Optimize Experiment']
                    ParaSpace = dict(
                        opt_config=opt_config,
                        opt_list=opt_list,
                        Experiment=ParaSpace_experiment,
                        tags=tags
                    )

                    rdn.updateParaSpace(**ParaSpace)
                    rdn.set_label(axis_label=axis_label, z_label=z_label)
                    rdn.set_unit(axis_unit=axis_unit, z_unit=z_unit)
                est = process_func(rd)
                rdn.collect(idx, *suggested, est)
                result = optimizer.tell(suggested, est)
                if isinstance(result, OptimizeResult):
                    result = result['x']
                if disp:
                    print(idx, '  paras:', suggested, 'opt_paras:',result,'  estimate:', est)
                bar.next()
                idx += 1
                await asyncio.sleep(wait)
        if disp:
            print('optmize result: ', result)
        return rdn
    except Exception as e:
        raise e
    finally:
        rdn.save()


async def repeat_experiment(exp_func, repeats=1e6, delta_time=240, wait=0, bar_mode='jupyter', **rd_kw):
    '''简单的重复一个测量多次
    Parameters: 
        exp_func: 包括config和setting在内的所有参数都已固定的测量函数，并且返回值是rd。例如，
            functools.partial(ADC2.Experiment,sweep_config=sweep_config0,sweep_setting=sweep_setting0,
                        config=config,setting=setting,constrains=[],temp_backend='redis',tags=None,Umanager=None,**kw)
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
                rd = await exp_func()
                if idx == 0:
                    name = 'Repeat_'+rd.name
                    rdn = redisRecord(name, rd.collector.dim+1,
                                      rd.collector.zshape, **rd_kw)
                    rdn.delete()

                    ParaSpace_experiment = rd.ParaSpace
                    tags = [name, 'Repeat Measure']
                    ParaSpace = dict(
                        repeats=repeats,
                        delta_time=delta_time,
                        Experiment=ParaSpace_experiment,
                        tags=tags
                    )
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
