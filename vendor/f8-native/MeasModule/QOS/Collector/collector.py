# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2020/01/01

import pickle
import time
import numpy as np
import functools

from .redisclient import redisString, redisList, redisSet, redisZSet, redisHash, redisArray
from . import save_backends as backends


class dataCollector(object):

    def __init__(self, name, dim=1, zshape=1, server=None, addr='redis://localhost:6379/0', expire_time=172800):
        '''数据收集器

        Parameter:
            name: 名字(字符串)，用来在Redis中创建一系列的键
            dim: 维度(整数)，即扫描参数的个数
            zshape: 一组参数对应的数据的形状(整数或者元素为整数的元组)
            server: 已连接的Redis对象，优先于addr使用(如果为None，则根据addr产生一个)
            addr: 一个Redis数据库的地址，在server参数为None时使用
            expire_time: 数据的过期时间，单位秒，默认两天
        '''
        self.name = name
        self.dim = dim
        self.zshape = zshape if isinstance(zshape, tuple) else (zshape,)
        self.zsize = functools.reduce(lambda a, b: a*b, self.zshape, 1)

        axis = []
        for i in range(dim):
            _name = f'{name}.ax{i}'
            axis.append(redisZSet(_name, server, addr, expire_time))
        self.axis = axis

        _name = f'{name}.z'
        # self.z = redisList(_name, server, addr, expire_time)
        self.z = redisArray(
            _name, server, addr, expire_time, dtype='complex128')

        _name = f'{name}.z_timestamp'
        # self.z_timestamp = redisList(_name, server, addr, expire_time)
        self.z_timestamp = redisArray(
            _name, server, addr, expire_time, dtype='float')

        _name = f'{name}.DataInfo'
        self.datainfo = redisHash(_name, server, addr, int(expire_time*2.5))

    def delete(self):
        for ax in self.axis:
            ax.delete()
        self.z.delete()
        self.z_timestamp.delete()
        self.datainfo.delete()

    def updateDataInfo(self, **kw):
        self.datainfo.add(**kw)

    def set_label(self, axis_label=[], z_label=[]):
        self.datainfo.add(axis_label=axis_label, z_label=z_label)

    def set_unit(self, axis_unit=[], z_unit=[]):
        self.datainfo.add(axis_unit=axis_unit, z_unit=z_unit)

    def __getattr__(self, item):
        if item in ['axis_label', 'z_label', 'axis_unit', 'z_unit']:
            return self.datainfo.get(item)
        elif item in ['DataInfo']:
            return self.datainfo.data
        elif item in ['axis_shape']:
            return tuple(zset.size for zset in self.axis)
        elif item in ['shape']:
            return (*self.axis_shape, *self.zshape)
        elif item in ['size']:
            return functools.reduce((lambda a, b: a*b), self.shape, 1)
        elif item in ['label']:
            return (self.axis_label, self.z_label)
        elif item in ['unit']:
            return (self.axis_unit, self.z_unit)
        else:
            raise AttributeError(
                f"'dataCollector' object has no attribute '{item}'!")

    def add(self, *arg):
        tick_num = 1
        for i, ax in enumerate(self.axis):
            _arg = np.asarray(arg[i]).flatten()
            ax.add(*_arg)
            tick_num *= _arg.size
        # _z = functools.reduce(np.append, [np.asarray(
        #     _a).flatten() for _a in arg[self.dim:]])
        # self.z.add(*_z) #redisList
        self.z.add(*arg[self.dim:])  # redisArray
        tick = time.time()
        # m = round(len(_z)/self.zsize)
        # ticklist = [tick]*m
        # self.z_timestamp.add(*ticklist) #redisList
        ticklist = [tick]*tick_num
        self.z_timestamp.add(ticklist)  # redisArray

    def _ztoarray(self, moveaxis=False):
        # data_raw = np.asarray(self.z.data).flatten() #redisList
        data_raw = self.z.data  # redisArray
        size_raw = data_raw.size
        if self.size > size_raw:
            # append_data = [0]*round(self.size-size_raw)
            # append_data = data_raw.reshape(-1,self.zsize).mean(axis=0).tolist() * round((self.size-size_raw)/self.zsize)
            append_data = [np.nan]*round(self.size-size_raw)
            data = np.append(data_raw, append_data)
        else:
            data = data_raw[:self.size]
        data_array = np.asarray(data).reshape(self.shape)
        if moveaxis:
            # 对 data array 进行移轴，使之更便于读取
            data_array = np.moveaxis(
                data_array, self.dim, 0) if self.zshape != (1,) else data_array
        return data_array

    def read(self):
        axis_data = (np.array(ax.data) for ax in self.axis)
        z_array = self._ztoarray(moveaxis=False)
        return (*axis_data, z_array)

    @property
    def data(self):
        return self.read()

    @property
    def info(self):
        DataInfo = self.datainfo.data
        info_dict = dict(
            dim=self.dim,
            zshape=self.zshape,
            zsize=self.zsize,
            axis_shape=self.axis_shape,
            datashape=self.shape,

            version=6,
        )
        info_dict.update(DataInfo)
        return info_dict

    @property
    def timestamp(self):
        # tlist_raw = np.array(self.z_timestamp.data) #redisList
        tlist_raw = self.z_timestamp.data  # redisArray
        size_raw = tlist_raw.size
        shape_axis = [zset.size for zset in self.axis]
        sz = functools.reduce(lambda a, b: a*b, shape_axis, 1)
        if sz > size_raw:
            apd_nan = np.zeros(sz-size_raw)*np.nan
            t_array = np.append(tlist_raw, apd_nan).reshape(shape_axis)
        else:
            t_array = tlist_raw[:sz].reshape(shape_axis)
        return t_array

class redisRecord(object):

    def __init__(self, name, dim=1, zshape=1, server=None,
                 addr='redis://localhost:6379/0', save_backend='dat@qdat.fig@jpg',
                 autosave=True, expire_time=172800):
        self.name = name
        self.collector = dataCollector(
            name, dim, zshape, server, addr, expire_time)

        _name = f'{name}.ParaSpace'
        self.paraspace = redisHash(_name, server, addr, int(expire_time*2.5))

        _name = f'{name}.isactive'
        self.isactive = redisString(_name, server, addr, expire_time)

        _name = f'{name}.created_time'
        self.created_time = redisString(_name, server, addr, int(expire_time*2.5))
        _name = f'{name}.saved_time'
        self.saved_time = redisString(_name, server, addr, expire_time)

        self.save_backend = save_backend
        self.autosave = autosave

    def delete(self):
        '''清空数据,即初始化'''
        self.collector.delete()
        self.paraspace.delete()
        self.isactive.delete()
        tick = time.time()  # 初始化时间戳
        self.created_time.set(tick)  # 设置创造时间
        self.saved_time.set(0.0)  # 初始化保存时间

    def updateParaSpace(self, **kw):
        self.paraspace.add(**kw)

    def set_config(self, config={}, setting={}, tags=[]):
        self.paraspace.add(config=config, setting=setting, tags=tags)

    def set_um(self, um_config={}, um_ch_table={}, um_ins_info={},):
        self.paraspace.add(um_config=um_config,
                           um_ins_info=um_ins_info, um_ch_table=um_ch_table)

    def set_sweep(self, sweep_config={}, sweep_setting={}):
        self.paraspace.add(sweep_config=sweep_config,
                           sweep_setting=sweep_setting)

    def set_label(self, axis_label=[], z_label=[]):
        self.collector.set_label(axis_label, z_label)

    def set_unit(self, axis_unit=[], z_unit=[]):
        self.collector.set_unit(axis_unit, z_unit)

    def collect(self, *arg):
        self.collector.add(*arg)

    @property
    def data(self):
        return self.collector.data

    def __getattr__(self, item):
        if item in ['config', 'setting', 'tags',
                    'um_config', 'um_ins_info', 'um_ch_table',
                    'sweep_config', 'sweep_setting']:
            return self.paraspace.get(item)
        elif item in ['ParaSpace']:
            return self.paraspace.data
        elif item in ['axis_label', 'z_label', 'axis_unit', 'z_unit',
                      'DataInfo', 'axis_shape', 'shape', 'size', 'label', 'unit', ]:
            return getattr(self.collector, item)
        else:
            raise AttributeError(
                f"'redisRecord' object has no attribute '{item}'!")

    def plot_dict(self):
        plot_dict = dict(
            name=self.name,
            data=self.data,
            info=self.collector.info,
            ParaSpace={'tags': self.tags},
        )
        return plot_dict

    def dict(self):
        timestamp = self.collector.timestamp
        record_dict = dict(
            name=self.name,
            ParaSpace=self.ParaSpace,
            data=self.data,
            timestamp=timestamp,
            info=self.collector.info,
            created_time=self.created_time.get(),
            finished_time=timestamp.flat[-1],  # 记录的最后一个时间
            saved_time=self.saved_time.get(),
        )
        return record_dict

    def save(self, backend=None):
        '''将记录保存

        Parameter:
            backend: 由事先定义的后端名字与模式组成的字符串，
                使用用.连接多个bk，如果有mode参数则使用@分割，比如 'dat.fig@pdf'
        Return:
            ID列表
        '''
        tick = time.time()  # 保存时间戳
        self.saved_time.set(tick)  # 设置存时间
        if backend is None:
            backend = self.save_backend
        bk_list = backend.split('.')
        id_list = []
        kw = {'saved_time': tick}
        for bkm in bk_list:
            if bkm.count('@'):
                bk, mode = bkm.split('@')
                kw.update(mode=mode)
            else:
                bk = bkm
            save_func = getattr(backends, bk)
            _id = save_func(self, **kw)
            id_list.append(_id)
        self.id_list = id_list
        return id_list

    def __enter__(self):
        self.delete()
        self.isactive.set(True)

    def __exit__(self, t, val, tb):
        self.isactive.set(False)
        if self.autosave and self.collector.z.size > 0:
            self.save()
