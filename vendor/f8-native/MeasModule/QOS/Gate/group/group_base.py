# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from ..__CacheManager import CACHES
import logging
log = logging.getLogger(__name__)


class BaseGateGroup(object):
    name = 'BaseGateGroup'
    caches = CACHES

    def __init__(self):
        cache_name = self.name
        if cache_name not in self.caches:
            cache_conf = {'name': cache_name, 'maxsize': 2048, 'ttl': 5*3600}
            self.caches.configure(**cache_conf)
        self.cache = self.caches[cache_name]

        self.para = {}


def _hash_para(para, index):
    '''para: 字典，index：字符串'''
    return hash((str(para), index))
