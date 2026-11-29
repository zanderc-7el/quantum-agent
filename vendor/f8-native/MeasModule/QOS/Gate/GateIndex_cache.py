# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import re

from QOS.Exceptions import QOSException
from .group import U_gates, XY_gates, Clifford_gates, Exp_gates, Zpulse_gates, AllXY_gates, CZ_gates, XYpulse_gates
from .ctrlseq import CtrlSequence, concatenate_cSeqList, superposed_cSeqList
from .__CacheManager import CACHES
from .group._U_gates import U_gates11
CUSTOM_GATE = dict()
name_customgate = 'CUSTOM_GATE'
if name_customgate not in CACHES:
    cache_conf = {'name': name_customgate, 'maxsize': 2048, 'ttl': 5*3600}
    CACHES.configure(**cache_conf)
cache_customgate = CACHES[name_customgate]


#######CZ#############
from .group._CZ_gates import CZ, CS, CT,CZc
CUSTOM_GATE.update({'CZ': CZc})
CUSTOM_GATE.update({'CZ2': CZc})
# CUSTOM_GATE.update({'CZc': CZc})
CUSTOM_GATE.update({'CZ01': CZ})
CUSTOM_GATE.update({'CZ12': CZ})
CUSTOM_GATE.update({'CS01': CS})
CUSTOM_GATE.update({'CS12': CS})
CUSTOM_GATE.update({'CT': CT})
CUSTOM_GATE.update({'X_1': U_gates11})

#######X_12#############
from .group._X_12_gates import X_12
CUSTOM_GATE.update({'X_12': X_12})

def customGate(index, gatefunc):
    '''自定义Gate，添加到自定义索引字典
    Parameters:
        index: 自定义的索引
        gatefunc: 自定义的门函数，函数返回CtrlSequence的实例
    '''
    cache_customgate.clear()
    CUSTOM_GATE.update({index: gatefunc})


class GateIndex(object):
    def __init__(self, config):
        '''config: dict字典，格式如 {
                        'Q1':{
                            'gate':{...}
                        },
                        'Q2':{
                            'gate':{...}
                        }
                    }
        '''
        self.config = {}
        self.dict = {}
        for qubit in config['Chip']['All_Qubits']:
            _dict = {
                'U_gates': U_gates(),
                'XY_gates': XY_gates(),
                'Clifford_gates': Clifford_gates(),
                'AllXY_gates': AllXY_gates(),
                'XYpulse_gates':XYpulse_gates(),
                'Zpulse_gates': Zpulse_gates(),
                'Exp_gates': Exp_gates(),
                'CZ_gates': CZ_gates(),
            }
            self.dict[qubit] = _dict
        self.renew(config)

    def renew(self, config):
        self.config = config
        for qubit in self.config['Chip']['All_Qubits']:
            gate_cfg = self.config.get(qubit).get('gate')
            xy_sRate = gate_cfg['sRate']['XY']
            z_sRate = gate_cfg['sRate']['Z']
            sRate = (xy_sRate, z_sRate)

            ug_cfg = gate_cfg.get('U_gates')
            ug_cfg['sRate'] = sRate
            self.dict[qubit]['U_gates'].renew(**ug_cfg)
            self.dict[qubit]['XYpulse_gates'].renew(**ug_cfg)

            xy_cfg = gate_cfg.get('XY_gates')
            xy_kw = dict(**ug_cfg, **xy_cfg)
            self.dict[qubit]['XY_gates'].renew(**xy_kw)

            clif_kw = dict(**ug_cfg, **xy_cfg)
            self.dict[qubit]['Clifford_gates'].renew(**clif_kw)

            AllXY_kw = dict(**ug_cfg, **xy_cfg)
            self.dict[qubit]['AllXY_gates'].renew(**AllXY_kw)

            zp_cfg = gate_cfg.get('Zpulse_gates')
            zp_cfg['sRate'] = sRate
            self.dict[qubit]['Zpulse_gates'].renew(**zp_cfg)

            exp_cfg = gate_cfg.get('Exp_gates')
            exp_kw = dict(**ug_cfg, **xy_cfg, **exp_cfg)
            self.dict[qubit]['Exp_gates'].renew(**exp_kw)

            cz_cfg = gate_cfg.get('CZ_gates')
            # cz_cfg['sRate'] = sRate
            self.dict[qubit]['CZ_gates'].renew(cz_cfg)

    def gate(self, index='X', qubit='Q1'):
        if self.dict[qubit]['U_gates'].is_contain(index=index):
            return self.dict[qubit]['U_gates'].gate(index=index)
        elif self.dict[qubit]['XY_gates'].is_contain(index=index):
            return self.dict[qubit]['XY_gates'].gate(index=index)
        elif self.dict[qubit]['Clifford_gates'].is_contain(index=index):
            return self.dict[qubit]['Clifford_gates'].gate(index=index)
        elif self.dict[qubit]['AllXY_gates'].is_contain(index=index):
            return self.dict[qubit]['AllXY_gates'].gate(index=index)
        elif self.dict[qubit]['Zpulse_gates'].is_contain(index=index):
            return self.dict[qubit]['Zpulse_gates'].gate(index=index)
        elif self.dict[qubit]['XYpulse_gates'].is_contain(index=index):
            return self.dict[qubit]['XYpulse_gates'].gate(index=index)
        elif self.dict[qubit]['Exp_gates'].is_contain(index=index):
            return self.dict[qubit]['Exp_gates'].gate(index=index)
        elif self.dict[qubit]['CZ_gates'].is_contain(index=index):
            return self.dict[qubit]['CZ_gates'].gate(index=index)
        elif re.match('cSeq_', index):
            gate_cfg = self.config.get(qubit).get('gate')
            # config中qubit的gate字典 key=index,value为gateDict格式的字典
            gateDict = gate_cfg.get(index)
            ######################################################
            # 将gateDict中全局的width，更新到X/Y/Z的字典中
            width = gateDict.get('width')
            for k, v in gateDict.items():
                if k in ['XY', 'X', 'Y', 'Z']:
                    v.update({'width': width})
            ##################################################
            # 更新采样率
            xy_sRate = gate_cfg['sRate']['XY']
            z_sRate = gate_cfg['sRate']['Z']
            for k, v in gateDict.items():
                if k in ['XY', 'X', 'Y']:
                    v['sRate'] = xy_sRate
                elif k in ['Z']:
                    v['sRate'] = z_sRate
            ##################################################
            cSeq = CtrlSequence.init(gateDict)
            return cSeq
        elif index in CUSTOM_GATE:
            gate_cfg = self.config.get(qubit).get('gate')
            # CUSTOM_GATE字典：key为index，value为产生cSeq的函数；
            # config中qubit的gate字典：key为index，value为相关参数
            # 组合这两者的函数和参数，返回cSeq
            G_cfg = gate_cfg.get(index)

            cache_key = hash((str(G_cfg), index))
            cSeq = cache_customgate.get(cache_key)
            if cSeq is None:
                G_func = CUSTOM_GATE.get(index)
                cSeq = G_func(**G_cfg)
                cache_customgate.set(cache_key, cSeq)
            return cSeq
        else:
            raise QOSException(f'{index} not in {qubit} gates')

    def gate_width(self, index='X', qubit='Q1'):
        if self.dict[qubit]['U_gates'].is_contain(index=index):
            return self.dict[qubit]['U_gates'].gate_width(index=index)
        elif self.dict[qubit]['XY_gates'].is_contain(index=index):
            return self.dict[qubit]['XY_gates'].gate_width(index=index)
        elif self.dict[qubit]['Clifford_gates'].is_contain(index=index):
            return self.dict[qubit]['Clifford_gates'].gate_width(index=index)
        elif self.dict[qubit]['AllXY_gates'].is_contain(index=index):
            return self.dict[qubit]['AllXY_gates'].gate_width(index=index)
        elif self.dict[qubit]['Zpulse_gates'].is_contain(index=index):
            return self.dict[qubit]['Zpulse_gates'].gate_width(index=index)
        elif self.dict[qubit]['XYpulse_gates'].is_contain(index=index):
            return self.dict[qubit]['XYpulse_gates'].gate_width(index=index)
        elif self.dict[qubit]['Exp_gates'].is_contain(index=index):
            return self.dict[qubit]['Exp_gates'].gate_width(index=index)
        elif self.dict[qubit]['CZ_gates'].is_contain(index=index):
            return self.dict[qubit]['CZ_gates'].gate_width(index=index)
        elif re.match('cSeq_', index):
            gate_cfg = self.config.get(qubit).get('gate')
            gateDict = gate_cfg.get(index)
            width = gateDict.get('width')
            return width
        elif index in CUSTOM_GATE:
            gate_cfg = self.config.get(qubit).get('gate')
            G_cfg = gate_cfg.get(index)
            try:
                return G_cfg['width']
            except:
                cache_key = hash((str(G_cfg), index))
                cSeq = cache_customgate.get(cache_key)
                if cSeq is None:
                    G_func = CUSTOM_GATE.get(index)
                    cSeq = G_func(**G_cfg)
                    cache_customgate.set(cache_key, cSeq)
                return cSeq.len
        else:
            raise QOSException(f'{index} not in {qubit} gates')

    def combine_gateMap(self, gateMap):
        res = {}
        for q, glist in gateMap.items():
            cSeqList = [self.gate(idx, q) for idx in glist]
            c_cSeq = concatenate_cSeqList(cSeqList)
            res.update({q: c_cSeq})
        return res

    def mix_combine_gateMap(self, gateMap):
        res = {}
        for q, idxlist in gateMap.items():
            if idxlist:
                c_cSeq = mix_combine_indexMix(idxlist, q, self)
                res.update({q: c_cSeq})
        return res


def combine_gateMap(gateMap, config, gateindex=None):
    '''按照门图组合cSeq
    Parameters:
        gateMap: 字典，格式如下：
            {
                'Q1':['X','Y/2','U_0_90','clif_20'],
                'Q2':['Y','-X/2','U_90_90','clif_20'],
            }
        config: 参考config_template
    Return:
        {'Q1':cSeq1,'Q2':cSeq2}
    '''
    if gateindex is None:
        gateindex = GateIndex(config)
    else:
        gateindex.renew(config)
    res = {}
    for q, glist in gateMap.items():
        cSeqList = [gateindex.gate(idx, q) for idx in glist]
        c_cSeq = concatenate_cSeqList(cSeqList)
        res.update({q: c_cSeq})
    return res


######################################################################################
# 混合合并，列表元素串联，元组元素叠加

def mix_combine_indexList(idxList, qubit, gidx):
    cSeqList = []
    for item in idxList:
        if isinstance(item, str):
            cSeq = gidx.gate(index=item, qubit=qubit)
        elif isinstance(item, list):
            cSeq = mix_combine_indexList(item, qubit, gidx)
        elif isinstance(item, tuple):
            cSeq = mix_combine_indexTuple(item, qubit, gidx)
        cSeqList.append(cSeq)
    c_cSeq = concatenate_cSeqList(cSeqList)
    return c_cSeq


def mix_combine_indexTuple(idxTuple, qubit, gidx):
    cSeqList = []
    for item in idxTuple:
        if isinstance(item, str):
            cSeq = gidx.gate(index=item, qubit=qubit)
        elif isinstance(item, list):
            cSeq = mix_combine_indexList(item, qubit, gidx)
        elif isinstance(item, tuple):
            cSeq = mix_combine_indexTuple(item, qubit, gidx)
        cSeqList.append(cSeq)
    c_cSeq = superposed_cSeqList(cSeqList)
    return c_cSeq


def mix_combine_indexMix(idxMix, qubit, gidx):
    if isinstance(idxMix, list):
        return mix_combine_indexList(idxMix, qubit, gidx)
    elif isinstance(idxMix, tuple):
        return mix_combine_indexTuple(idxMix, qubit, gidx)


def mix_combine_gateMap(gateMap, config, gateindex=None):
    '''按照门图组合cSeq，支持列表和元组多层混合编写
    Parameters:
        gateMap: 字典，格式如下：
            {
                'Q1':[('X','Zpulse_50e-9_0.4'),'Y'],
                'Q2':[(['X','Y'],'Zpulse_50e-9_0.4'),'Y'],
            }
        config: 参考config_template
    Return:
        {'Q1':cSeq1,'Q2':cSeq2}
    '''
    if gateindex is None:
        gateindex = GateIndex(config)
    else:
        gateindex.renew(config)
    res = {}
    for q, idxlist in gateMap.items():
        if idxlist:
            c_cSeq = mix_combine_indexMix(idxlist, q, gateindex)
            res.update({q: c_cSeq})
    return res
