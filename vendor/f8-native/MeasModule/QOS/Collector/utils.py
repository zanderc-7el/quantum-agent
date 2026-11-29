# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2020/01/01

import math
import time
import re
import numpy as np
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib import cm
from functools import reduce
import logging
log = logging.getLogger(__name__)

try:
    from QOS._config import config
    __storage_cfg = config.get('storage', {})
except:
    __storage_cfg = {}


def get_filepath(name, saved_time=None):
    '''根据配置文件和一个参数name获取存储的路径和文件名'''
    base_path = Path(__storage_cfg.get('data_path', Path.cwd()))
    if saved_time is None:
        saved_time = time.time()
    saved_time = time.localtime(saved_time)
    path = base_path / \
        time.strftime('%Y', saved_time) / time.strftime('%m%d', saved_time)
    path.mkdir(parents=True, exist_ok=True)
    fname_raw = f"{name}_{time.strftime('%Y%m%d%H%M%S',saved_time)}"
    return path, fname_raw


def _init_fig(rd_rddict, fig=None, trans2D=True):
    '''非独立，初始化图片，建立坐标轴和label等'''
    rddict = rd_rddict if isinstance(
        rd_rddict, dict) else rd_rddict.plot_dict()
    dim = rddict['info']['dim']
    zshape = rddict['info']['zshape']
    zsize = reduce(lambda a, b: a*b, zshape, 1)

    axis_label = np.asarray(rddict['info'].get('axis_label', [])).flatten()
    z_label = np.asarray(rddict['info'].get('z_label', [])).flatten()
    axis_unit = np.asarray(rddict['info'].get('axis_unit', [])).flatten()
    z_unit = np.asarray(rddict['info'].get('z_unit', [])).flatten()

    fig = plt.figure() if fig is None else fig
    if zsize < 4:
        plot_shape = (1, zsize)
    else:
        n = int(np.sqrt(zsize))
        plot_shape = (math.ceil(zsize/n), n)
    if dim < 3 and zsize < 100:
        # fig.clear()
        figsize = plot_shape[1]*8, plot_shape[0]*6
        fig.set_size_inches(*figsize)
        axes = fig.subplots(*plot_shape)
        axes = np.array(axes).flatten()
    else:
        axes = []

    cb_list = []
    if dim == 1 and zsize < 101:
        for i in range(zsize):
            title = rddict['name']+f' {i}' if zsize > 1 else rddict['name']
            try:
                xlabel = axis_label[0]
                ylabel = z_label[0] if len(z_label) == 1 else z_label[i]
            except:
                xlabel, ylabel = 'X', 'Y'
            try:
                xunit = axis_unit[0]
                yunit = z_unit[0] if len(z_unit) == 1 else z_unit[i]
            except:
                xunit, yunit = 'a.u.', 'a.u.'
            axes[i].set_title(title)
            axes[i].set_xlabel(f'{xlabel} ({xunit})')
            axes[i].set_ylabel(f'{ylabel} ({yunit})')
    elif dim == 2 and zsize < 101:
        for i in range(zsize):
            smp = cm.ScalarMappable(norm=None, cmap=None)
            cb = fig.colorbar(smp, ax=axes[i])  # 默认色谱的colorbar
            cb_list.append(cb)
            try:
                title = rddict['name'] + \
                    f': {z_label[i]}' if zsize > 1 else rddict['name']
            except:
                title = rddict['name']+f' {i}' if zsize > 1 else rddict['name']
            try:
                xlabel, ylabel = axis_label[1], axis_label[0]
                if trans2D:
                    xlabel, ylabel = ylabel, xlabel
            except:
                xlabel, ylabel = 'X', 'Y'
            try:
                xunit, yunit = axis_unit[1], axis_unit[0]
                if trans2D:
                    xunit, yunit = yunit, xunit
            except:
                xunit, yunit = 'a.u.', 'a.u.'
            axes[i].set_title(title)
            axes[i].set_xlabel(f'{xlabel} ({xunit})')
            axes[i].set_ylabel(f'{ylabel} ({yunit})')
    else:
        message1 = f'dim {dim} is too large (>2)! ' if dim > 2 else f'dim={dim}; '
        message2 = f'zsize {zsize} is too large (>101)!' if zsize > 101 else f'zsize={zsize}'
        log.warning('PASS: '+message1+message2)
    #############################################################################################################
    try:
        tags = rddict['ParaSpace'].get('tags', [])
        _tags = [tg.strip(r'\*') for tg in tags if re.match(r'\*', tg)]
        tag = ','.join(_tags)
        if tag:
            axes[0].text(-0.1, 1.1, 'TAG: '+tag,
                         horizontalalignment='left', verticalalignment='bottom', transform=axes[0].transAxes)  # fig.transFigure)#
    except:
        pass
    #############################################################################################################################
    #############################################################################################################
    try:
        file = rddict['info'].get('file', None)
        if file is not None:
            axes[0].text(-0.1, 1.2, 'file: '+file, fontsize=10,
                         horizontalalignment='left', verticalalignment='bottom', transform=axes[0].transAxes)  # fig.transFigure)#
    except:
        pass
    #############################################################################################################################
    
    fig.tight_layout()
    return fig, axes, cb_list


def _data_plot(rd_rddict, fig=None, axes=[], cb_list=[], remove=True, trans2D=True):
    '''非独立，数据画图'''
    rddict = rd_rddict if isinstance(
        rd_rddict, dict) else rd_rddict.plot_dict()
    dim = rddict['info']['dim']
    zshape = rddict['info']['zshape']
    datashape = rddict['info']['datashape']
    zsize = reduce(lambda a, b: a*b, zshape, 1)
    datashape_r = (*datashape[:dim], zsize)

    if dim == 1 and zsize < 101:
        x, z = rddict['data']
        z = z.reshape(datashape_r)
        z = np.abs(z) if np.any(np.iscomplex(z)) else z.real
        for i in range(zsize):
            _ = [a.remove() for a in axes[i].get_lines()] if remove else []
            axes[i].plot(x, z[:, i], 'C0')
            axes[i].plot(x, z[:, i], 'C0.')
    elif dim == 2 and zsize < 101:
        x, y, z = rddict['data']
        x_step, y_step = x[1]-x[0], y[1]-y[0]
        if trans2D:  # 交换x,y
            x, y = y, x
            x_step, y_step = y_step, x_step
        z = z.reshape(datashape_r)
        z = np.abs(z) if np.any(np.iscomplex(z)) else z.real
        for i in range(zsize):
            _z = z[:, :, i]
            _ = [a.remove() for a in axes[i].get_images()] if remove else []
            if trans2D:  # 转置z
                _z = _z.T
            im = axes[i].imshow(_z,
                                extent=(y[0]-y_step/2, y[-1]+y_step/2,
                                        x[0]-x_step/2, x[-1]+x_step/2),
                                origin='lower',
                                aspect='auto',interpolation='nearest')
            cb_list[i].update_normal(im)  # 更新对应的colorbar
    else:
        pass
    return fig


def gen_fig(rd_rddict, fig=None, trans2D=True):
    '''画图函数，组织 _init_fig,_data_plot'''
    fig, axes, cb_list = _init_fig(rd_rddict, fig, trans2D=trans2D)
    fig = _data_plot(rd_rddict, fig, axes, cb_list, trans2D=trans2D)
    fig.tight_layout()
    return fig,axes
