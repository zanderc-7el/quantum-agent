# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01
# Priority algorithm support by Liupei

import numpy as np
import re
import copy

from ..GateIndex_cache import GateIndex


def IndexParser(index):
    '''CRz(Q1,Q2)_90'''
    header, *params = index.split('_')
    pat = re.compile('(.+)\((.*)\)$')
    m = pat.search(header)
    if m:
        opreater = m.group(1)
        qubit = m.group(2).split(',')
    else:
        opreater = header
        qubit = []
    return opreater, tuple(qubit), tuple(params)


def updateCoupler(gateMap_raw, couplerMap):
    '''
    预处理gateMap_raw，根据couplerMap补充相关coupler的门序列，已有比特的门序列不变，
    然后在所有比特序列最后添加一个末尾对齐标记
    注意：所有多比特门前面必须有对齐标记！！！
    '''
    gateMap_updated = {}
    for qubit, gatelist in gateMap_raw.items():
        gateMap_updated[qubit] = copy.deepcopy(gatelist)
        for i, gate in enumerate(gatelist):
            opreater, qbt, params = IndexParser(gate)
            if len(qbt) > 1:
                assert gatelist[i - 1].count(
                    ':'), f"'{qubit}' {i}-th gate '{gate}' miss alignment mark !!!"
                if qbt[0] == qubit:
                    coupler_list = couplerMap.get(tuple(qbt), [])
                    for coupler in coupler_list:
                        if coupler not in gateMap_updated:
                            gateMap_updated[coupler] = []
                        gateMap_updated[coupler].extend(
                            [gatelist[i - 1], gate])
    for qubit, gatelist in gateMap_updated.items():
        gatelist.append(':end:')
    return gateMap_updated


def transportAlias(gateMap, aliasMap, level=5):
    '''
    aliasMap: dict or callable
        dict, e.g. {'Q1':{'X':['X/2','X/2']}}
        callable, func(qubit,gate) -> list or None
    level: 迭代层级
    '''
    cnt = 0

    if aliasMap is None:
        aliasMap = {}

    if isinstance(aliasMap, dict):
        aliasMap_func = (lambda qubit, gate: aliasMap.get(
            qubit, {}).get(gate, None))
    else:
        aliasMap_func = aliasMap

    gateMap_new = {}
    for qubit, gatelist in gateMap.items():
        gateMap_new[qubit] = []
        for gate in gatelist:
            alias_gate = aliasMap_func(qubit, gate)
            if alias_gate is not None:
                cnt += 1
                gateMap_new[qubit].extend(alias_gate)
            else:
                gateMap_new[qubit].append(gate)

    if cnt > 0 and level > 0:
        gateMap_new = transportAlias(gateMap_new, aliasMap, level=level-1)
    return gateMap_new


def extract_align_info(gateMap_raw):
    '''提取对齐位置信息字典'''
    align_info = {}
    for qubit, gatelist in gateMap_raw.items():
        for i, gate in enumerate(gatelist):
            if gate.count(':'):
                if gate not in align_info:
                    align_info[gate] = {}
                align_info[gate][qubit] = i
    return align_info


def extract_gateMap_width(gateMap_raw, config=None, GI=None):
    '''提取门宽度信息字典'''
    gateMap_width = {}
    GI = GateIndex(config) if GI is None else GI
    for qubit, gatelist in gateMap_raw.items():
        for i, gate in enumerate(gatelist):
            if qubit not in gateMap_width:
                gateMap_width[qubit] = []
            gate_width = GI.gate_width(gate, qubit)
            gateMap_width[qubit].append(gate_width)
    return gateMap_width


def extract_gatewidth_align(gateMap_raw, config=None, GI=None):
    '''同时提取门宽度信息字典和对齐位置信息字典'''
    gateMap_width = {}
    align_info = {}
    GI = GateIndex(config) if GI is None else GI
    for qubit, gatelist in gateMap_raw.items():
        for i, gate in enumerate(gatelist):
            if qubit not in gateMap_width:
                gateMap_width[qubit] = []
            gate_width = GI.gate_width(gate, qubit)
            gateMap_width[qubit].append(gate_width)
            if gate.count(':'):
                if gate not in align_info:
                    align_info[gate] = {}
                align_info[gate][qubit] = i
    return gateMap_width, align_info


def extract_gateMap_priority(gateMap_raw, align_info):
    '''计算gateMap_priority'''
    gateMap_priority = {
        qubit: np.array(range(len(gatelist)))
        for qubit, gatelist in gateMap_raw.items()
    }

    for qubit in gateMap_raw.keys():
        flt = filter((lambda v, q=qubit: q in v.keys()),
                     align_info.values())
        sort = sorted(flt, key=lambda v, q=qubit: v[q])
        for align_dct in sort:
            priority_max = max(gateMap_priority[qubit][idx]
                               for qubit, idx in align_dct.items())
            for qubit, idx in align_dct.items():
                p_add = priority_max - gateMap_priority[qubit][idx]
                gateMap_priority[qubit][idx:] += p_add
    return gateMap_priority


def extract_align_priority_dict(gateMap_priority, align_info):
    '''提取对齐标记的优先度列表'''
    align_priority_dict = {}
    for align_tag, dct in align_info.items():
        align_qubits = list(dct.keys())
        qubit, gindex = list(dct.items())[0]
        align_priority = gateMap_priority[qubit][gindex]
        align_priority_dict[align_priority] = align_qubits
    return align_priority_dict


def extract_priority_info(gateMap_priority):
    '''按照优先度分类，提取排版顺序信息'''
    priority_info = {}
    for qubit, prioritylist in gateMap_priority.items():
        for i, priority in enumerate(prioritylist):
            if priority not in priority_info:
                priority_info[priority] = []
            priority_info[priority].append((qubit, i))
    return priority_info


def fill_blank(gateMap_raw,
                gateMap_width,
                priority_info,
                align_priority_dict,
                discard_align=True):
    res = {qubit: [] for qubit in gateMap_raw}
    _len_state = {qubit: 0 for qubit in gateMap_raw}
    for priority in sorted(priority_info.keys()):
        if priority in align_priority_dict.keys():
            align_qubits = align_priority_dict[priority]
            max_width = max(_len_state[q] for q in align_qubits)
            for qubit, idx in priority_info[priority]:
                if qubit in align_qubits:
                    fill_width = max_width - _len_state[qubit]
                    if fill_width > 0:
                        res[qubit].append(f'Blank_{fill_width}')
                    _len_state[qubit] = max_width
                    if not discard_align:
                        res[qubit].append(gateMap_raw[qubit][idx])
                else:
                    res[qubit].append(gateMap_raw[qubit][idx])
                    _len_state[qubit] += gateMap_width[qubit][idx]

        else:
            for qubit, idx in priority_info[priority]:
                res[qubit].append(gateMap_raw[qubit][idx])
                _len_state[qubit] += gateMap_width[qubit][idx]
    return res
