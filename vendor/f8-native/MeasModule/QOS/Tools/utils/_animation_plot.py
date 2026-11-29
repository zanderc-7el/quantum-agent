# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
from functools import reduce
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

from QOS.Collector import redisRecord, utils
import logging
log = logging.getLogger(__name__)

def _animFunc(n, rd=None, fig=None, axes=[], cb_list=[]):
    try:
        _ = utils._data_plot(rd, fig=fig, axes=axes,
                             cb_list=cb_list, remove=True)
        dim = rd['info']['dim']
        zshape = rd['info']['zshape']
        zsize = reduce(lambda a, b: a*b, zshape, 1)
        z_label = np.asarray(rd['info'].get('z_label', [])).flatten()
        if dim == 1 and zsize < 101:
            for i in range(zsize):
                title = rd['name']+f' {i}' if zsize > 1 else rd['name']
                axes[i].set_title(title)
        elif dim == 2 and zsize < 101:
            for i in range(zsize):
                try:
                    title = rd['name'] + \
                        f': {z_label[i]}' if zsize > 1 else rd['name']
                except:
                    title = rd['name']+f' {i}' if zsize > 1 else rd['name']
                axes[i].set_title(title)
        else:
            message1 = f'dim {dim} is too large (>2)! ' if dim > 2 else f'dim={dim}; '
            message2 = f'zsize {zsize} is too large (>101)!' if zsize > 101 else f'zsize={zsize}'
            log.warning('PASS: '+message1+message2)
    except:
        fig.tight_layout()


def animate(name='S21', dim=1, zshape=1, **kw):
    rd = redisRecord(name, dim, zshape)
    fig = plt.figure(name)
    fig, axes, cb_list = utils._init_fig(rd, fig=fig)

    _kw = dict(
        frames=10000,
        interval=500,
        repeat=False,
        cache_frame_data=False,
    )
    _kw.update(kw)

    fa = FuncAnimation(fig, _animFunc, fargs=[rd, fig, axes, cb_list], **_kw)
    return fa


def _animFunc_shotsdata(n, rd=None, fig=None):
    try:
        plt.cla()
        plt.axis('square')
        x,z=rd.data
        max_v = max(z.real.max(),z.imag.max())
        left, right = plt.xlim()
        lim = max(max_v*1.2,left*0.9)
        plt.xlim(-lim,lim)
        plt.ylim(-lim,lim)
        plt.grid()
        plt.plot(z[-1].real,z[-1].imag,'C0.')
        plt.xlabel('Real')
        plt.ylabel('imag')
    except:
        fig.tight_layout()


def animate_shotsdata(name='ShotsData', dim=1, zshape=1, **kw):
    rd = redisRecord(name, dim, zshape)
    fig = plt.figure(name)

    _kw = dict(
        frames=10000,
        interval=1000,
        repeat=False,
        cache_frame_data=False,
    )
    _kw.update(kw)

    fa = FuncAnimation(fig, _animFunc_shotsdata, fargs=[rd, fig], **_kw)
    return fa
