# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import functools
from multiprocessing.dummy import Pipe, Process
#from threading import Thread

import numpy as np
from scipy.optimize import minimize
from scipy.optimize.optimize import OptimizeResult

from collections import deque


def get_initial_simplex(start, senstive=None):
    if senstive is None:
        senstive = np.ones(len(start))

    initial_simplex = deque(maxlen=len(start) + 1)
    initial_simplex.append(list(start))
    for i, v in enumerate(senstive):
        row = list(start)
        row[i] += v
        initial_simplex.append(row)
    return initial_simplex


def parameter_filter(x, dec=None, high=None, low=None):
    if dec is not None:
        x = [
            np.round(a, decimals=d) if d is not None else a
            for a, d in zip(x, dec)
        ]
    if high is not None:
        x = [min(a, h) if h is not None else a for a, h in zip(x, high)]
    if low is not None:
        x = [max(a, l) if l is not None else a for a, l in zip(x, low)]
    return np.asarray(x)


class Optimizer():
    """测量参数优化器
    
    start: list
        初始点
    senstive: list
        敏感度，即一开始向旁边试探的步长，该列表与 start 等长
    dec: list
        小数位数，即决定最小步长，该列表与 start 等长
    high: list
        上限，该列表与 start 等长
    low: list
        下限，该列表与 start 等长
    fluctuation: float
        目标函数的随机抖动
    method: str
        优化算法，当前固定为 Nelder-Mead 算法
            
        原则上可以选择任何 scipy.optimize.minimize 支持的算法
        但现阶段不打算做过多扩展。
            
    使用示例：

    定义待优化的函数
    >>> f = lambda x, y, z : (x - 1)**2 + (y + np.e)**2 + (z - np.pi)**2

    创建优化器
    >>> opt = Optimizer(start=[0, 0, 0], senstive=[0.1, 0.1, 0.1], dec=[2, 5, 7])

    迭代特定的次数
    >>> for i in range(100):
    ...     suggested = opt.ask()
    ...     y = f(*suggested)
    ...     print(f'iteration {i}: f{suggested} = {y}')
    ...     opt.tell(suggested, y)

    输出结果
    >>> print(opt.result)
    [ 1.        -2.71716    3.1419623]


    也可以人为设计迭代终止条件，例如优化器开始给出重复建议时终止迭代

    >>> from itertools import count
    >>> opt = Optimizer(start=[0, 0, 0], senstive=[0.1, 0.1, 0.1], dec=[2, 5, 7])
    >>> last_suggested = None
    
    >>> for i in count():
    ...     suggested = opt.ask()
    ...     if last_suggested is not None and suggested == last_suggested:
    ...         break
    ...     else:
    ...         last_suggested = suggested
    ...     y = f(*suggested)
    ...     print(f'iteration {i}: f{suggested} = {y}')
    ...     opt.tell(suggested, y)
    
    >>> print(opt.result)
    [ 1.        -2.71828    3.1415927]
    """

    def __init__(self,
                 start,
                 senstive=None,
                 dec=None,
                 high=None,
                 low=None,
                 fluctuation=0.0001,
                 method='Nelder-Mead'):
        self.start = start
        self.senstive = senstive
        self.dec = dec
        self.high = high
        self.low = low
        self.fluctuation = fluctuation
        self.initial_simplex = get_initial_simplex(self.start, self.senstive)
        self.method = 'Nelder-Mead'
        self.result = None
        self.fun = None
        self.pipes = None
        self.process = None

        self._last_fun = None
        self._last_args = None

    def reset(self):
        self.initial_simplex = get_initial_simplex(self.start, self.senstive)
        self.result = None
        self.fun = None
        self.cached_proxy.cache_clear()
        try:
            self.process.terminate()
        except:
            pass

    def __del__(self):
        try:
            self.process.terminate()
        except:
            pass

    def _run(self):
        ret = minimize(self.proxy,
                       self.start,
                       method=self.method,
                       callback=self._callback,
                       options={
                           'initial_simplex':
                           np.asanyarray(self.initial_simplex),
                           'xatol': 10**(-max(self.dec)),
                           'fatol': self.fluctuation,
                           'maxiter': 0xffffffff,
                           'maxfev': 0xffffffff,
                       })
        ret['x'] = parameter_filter(ret['x'], self.dec, self.high, self.low)
        self._send(ret)

    def _callback(self, x):
        pass

    def proxy(self, args):
        args = parameter_filter(args, self.dec, self.high, self.low)
        return self.cached_proxy(*args)

    @functools.lru_cache(maxsize=None)
    def cached_proxy(self, *args):
        self._send(args)
        self._last_args = args
        self._last_fun = self._recv()
        if self.fun is None:
            self.result = self._last_args
            self.fun = self._last_fun
        elif self._last_fun <= self.fun:
            self.result = self._last_args
            self.fun = self._last_fun
            self.initial_simplex.append(list(self._last_args))
        return self._last_fun

    # in children
    def _send(self, args):
        self.pipes[1].send(args)

    def _recv(self):
        return self.pipes[1].recv()

    # in main thread
    def send(self, result):
        self.pipes[0].send(result)

    def recv(self):
        return self.pipes[0].recv()

    def tell(self, args, result):
        self.send(result)
        return self.result

    def _start(self):
        if self.process is None or not self.process.is_alive():
            self.pipes = Pipe()
            self.process = Process(target=self._run)
            self.process.start()

    def ask(self):
        self._start()
        ret = self.recv()
        if isinstance(ret, OptimizeResult):
            ret = ret['x']
        return tuple(ret)

