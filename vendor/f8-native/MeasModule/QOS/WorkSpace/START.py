# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import redis

from QOS.core.namespace import Namespace
from QOS.Tools.sugar import connect, connectServer
from QOS.Manager.utils import openUManager

QOS_WORKSPACE = {
    'root': None,
    'um': None,
}

r = redis.Redis(protocol=2)


def get_root(name):
    root = Namespace('', redis=r, delimiter=".", prefix=name)
    return root


async def start(workspace):
    root = get_root(workspace['Name'])
    QOS_WORKSPACE.update(root=root)
    if workspace['UManager']['is_server']:
        # um = await connect(workspace['UManager']['server_name'])
        ip, port = workspace['UManager']['server_addr']
        um = connectServer(ip, port)
    elif workspace['UManager']['use_redis_backend']:
        um = await openUManager(root=root, **workspace['UManager']['um_table'])
    else:
        um = await openUManager(root=None, **workspace['UManager']['um_table'])
    QOS_WORKSPACE.update(um=um)


def getPara(config=None, setting=None, tags=None, Umanager=None):
    Umanager = QOS_WORKSPACE['um'] if Umanager is None else Umanager

    root = QOS_WORKSPACE['root']
    config = root.get('config') if config is None else config
    config = config if isinstance(config, dict) else config.snapshot()
    setting = root.get('setting') if setting is None else setting
    setting = setting if isinstance(setting, dict) else setting.snapshot()
    tags = root.get('tags') if tags is None else tags
    return config, setting, tags, Umanager
