# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from . import _compile_func
from ..GateIndex_cache import GateIndex

aliasMap_template = {
    'Q0': {
        'CZ': ['CZ', 'RZ_288'],
    },
    'Q1': {
        'CZ': ['CZ', 'Rz_200'],
    },
    'C': {
        'CZ': ['CZ'],
    }
}
couplerMap_templete = {
    ('Q1', 'Q2'): ['C12'],
    ('Q2', 'Q1'): ['C12'],
    ('Q2', 'Q3'): ['C23'],
    ('Q3', 'Q2'): ['C23'],
}


class Compiler(object):

    def __init__(self, config, couplerMap=None, aliasMap=None, gateindex=None):
        self.couplerMap = couplerMap if couplerMap is not None else {}
        self.aliasMap = aliasMap if aliasMap is not None else {}
        if gateindex is None:
            gateindex = GateIndex(config)
        else:
            gateindex.renew(config)
        self.GI = gateindex

    def renew(self, config):
        self.GI.renew(config)

    def compile(self, gateMap_raw, discard_align=True, alias_level=5):
        gateMap_raw = _compile_func.updateCoupler(
            gateMap_raw, self.couplerMap)
        gateMap_raw = _compile_func.transportAlias(
            gateMap_raw, self.aliasMap, level=alias_level)
        gateMap_width, align_info = _compile_func.extract_gatewidth_align(
            gateMap_raw, config=None, GI=self.GI)
        gateMap_priority = _compile_func.extract_gateMap_priority(
            gateMap_raw, align_info)
        align_priority_dict = _compile_func.extract_align_priority_dict(
            gateMap_priority, align_info)
        priority_info = _compile_func.extract_priority_info(gateMap_priority)
        gateMap_res = _compile_func.fill_blank(gateMap_raw,
                                               gateMap_width,
                                               priority_info,
                                               align_priority_dict,
                                               discard_align=discard_align)
        return gateMap_res
