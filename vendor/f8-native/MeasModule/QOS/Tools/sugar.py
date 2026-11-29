# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import asyncio
import logging
from urllib.parse import urlparse

import redis

from QOS._config import config, config_dir
from QOS.Tools.qulab_utils import getHostIP, getHostIPv6
from qurpc import ZMQClient, ZMQServer
from qurpc import __version__ as rpc_version
from qurpc.exceptions import QuLabRPCError, QuLabRPCTimeout

log = logging.getLogger(__name__)

__redis = config['db'].get('redis', None)
if __redis is not None:
    if isinstance(__redis, str):
        __redis = redis.Redis.from_url(__redis, protocol=2)
    else:
        __redis = redis.Redis(**{**__redis, 'protocol': 2})


class RedisNotSetError(Exception):
    pass


def _setAddressOnRedis(path, addr):
    if __redis is None:
        raise RedisNotSetError('redis not in config')
    __redis.set(f'qulab_route_table_{path}', addr)


def _getAddressOnRedis(path):
    if __redis is None:
        raise RedisNotSetError('redis not in config')
    return __redis.get(f'qulab_route_table_{path}').decode()


def _delAddressOnRedis(path):
    if __redis is None:
        raise RedisNotSetError('redis not in config')
    __redis.delete(f'qulab_route_table_{path}')


def setLogLevel(level):
    logging.getLogger().setLevel(level)


async def mount(module, path, *, loop=None):
    s = ZMQServer(loop=loop)
    module.setLogLevel = setLogLevel
    s.set_module(module)
    s.start()
    await asyncio.sleep(0.1, loop=loop)
    addr = 'tcp://%s:%d' % (getHostIP(), s.port)
    _setAddressOnRedis(path, addr)
    log.info(f"mounted {module} on {path} @ {addr}")
    return s


def unmount(path):
    _delAddressOnRedis(path)
    log.info(f"unmounted {path}")


class Connection(ZMQClient):
    def __init__(self, path, *, loop, lock, timeout=10):
        self._path = path
        self._loop = loop

        addr = self.getZMQAddress()

        if rpc_version >= "1.3.7":
            super().__init__(addr, loop=self._loop, lock=lock, timeout=timeout)
        else:
            super().__init__(addr, loop=self._loop, timeout=timeout)
        if rpc_version >= "2.2.2":
            self._zmq_client.info['path'] = path

    def getZMQAddress(self):
        addr = _getAddressOnRedis(self._path)
        if addr is None:
            raise QuLabRPCError(f'Unknow RPC path {self._path}.')
        try:
            result = urlparse(addr)
        except:
            raise QuLabRPCError(
                f"Connect {self._path} error: Invalid address '{addr}'")
        if result.scheme != "tcp":
            raise QuLabRPCError(
                f"Connect {self._path} error: Unsupported scheme '{addr}'")

        if result.hostname == getHostIP():
            addr = f"tcp://127.0.0.1:{result.port}"

        return addr


__connections = {}


async def connect(path, *, timeout=10, loop=None, lock=None, check=True):
    if isinstance(path, Connection):
        path = path._path
    if path in __connections:
        if not check or await __connections[path].ping():
            return __connections[path]
    addr = _getAddressOnRedis(path)
    if addr is None:
        raise QuLabRPCError(f'Unknow RPC path {path}.')

    lock = asyncio.Lock() if lock is None else lock
    __connections[path] = Connection(path, loop=loop, lock=lock, timeout=timeout)
    return __connections[path]

async def _start(module, port, *, loop=None):
    s = ZMQServer(loop=loop, port=port)
    s.set_module(module)
    s.start()
    print(s)
    print(f'module: {module}')
    print(f'port: {port}')
    await asyncio.sleep(1)

def startServer(module, port, *, loop=None):
    from qurpc.serialize import register
    register(object)

    loop = asyncio.get_event_loop() if loop is None else loop
    asyncio.ensure_future(_start(module,port,loop=loop), loop=loop)
    try:
        loop.run_forever()
    finally:
        loop.close()


def connectServer(ip, port, *, timeout=10, loop=None, lock=None, check=True):
    from qurpc.serialize import register
    register(object)
    
    c = ZMQClient(f"tcp://{ip}:{port}", loop=loop, lock=lock, timeout=timeout)
    return c
