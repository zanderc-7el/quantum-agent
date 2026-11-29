# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/05/31
import itertools


def readoutM_gateMapList(qubits, gates=None):
    '''
    qubits: 读取比特列表，如 ['Q1','Q2'] 
    gates: 门列表，默认为 [['I'], ['X']]
    '''

#     qnum = len(qubits)
#     gateMapList = []
#     for i in range(2**qnum):
#         gate_str = format(i, 'b').zfill(
#             qnum).replace('0', 'I').replace('1', 'X')
#         list_gate_str = [[g] for g in gate_str]
#         gate_map = dict(zip(qubits, list_gate_str))
#         gateMapList.append(gate_map)
#     return gateMapList

    gates = [['I'], ['X']] if gates is None else gates
    gatelist = itertools.product(gates, repeat=len(qubits))
    gateMapList = [dict(zip(qubits, g)) for g in gatelist]
    return gateMapList

