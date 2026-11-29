# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from cacheout import CacheManager, LFUCache

CACHES = CacheManager()

for cache_name in ['GateEditor']:
    if cache_name not in CACHES:
        cache_conf = {'name': cache_name, 'maxsize': 256,
                      'ttl': 1*3600, 'cache_class': LFUCache}
        CACHES.configure(**cache_conf)
