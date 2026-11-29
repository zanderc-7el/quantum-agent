# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

__all__ = [
    'set_once', 'get_once'
]


async def set_once(set_class, config, setting, um):
    set_ins = set_class(config, setting, um)
    await set_ins.set_func(config, setting)


async def get_once(get_class, config, setting, um):
    get_ins = get_class(config, setting, um)
    res = await get_ins.get_func(config, setting)
    return res
