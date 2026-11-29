# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from QOS.Driver.loader import loadDriver
from QOS.Tools.sugar import connect, connectServer

from .Base import UManager


def openDriver(driv, addr, **kw):
    print(f'open {driv}@{addr}')
    Driver = loadDriver(driv, **kw)
    assert Driver is not None, f'Not Find Driver: {driv}!'
    h = Driver(addr=addr)
    h.open(**kw)
    return h


async def openServer(name):
    print(f'open server@{name}')
    return await connect(name)


async def pool(addr_table):
    '''addr_table: 仪器名[ins_name] 地址(服务器名[server_name]/(驱动[driv]，地址[adrr])) 组成的字典，
                        {
                            'dc1':'DC1',
                            'dc2':('RigolAWG','TCPIP0::192.168.1.13')
                            'server1':('qurpc_server','192.168.1.100:21566')
                        }
    '''
    pool_dict = {}
    for k, v in addr_table.items():
        if isinstance(v, str):
            h = await openServer(v)
        else:
            driv, addr = v
            if driv in ['qurpc_server']:
                ip, port = addr.split(':')
                h = connectServer(ip, port)
            else:
                h = openDriver(driv, addr)
        pool_dict.update({k: h})
    return pool_dict


async def openUManager(addr_table, ch_table, root=None):
    ins_pool = await pool(addr_table)
    um = UManager(ins_pool, ch_table, root=root)
    await um.open()
    return um
