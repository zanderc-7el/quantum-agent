# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01


alias_template = {
    'Q0': {
        'CZ': ['CZ', 'Z_288'],
    },
    'Q1': {
        'CZ': ['CZ', 'Z_200'],
    },
    'C': {
        'CZ'
    }
}

coupler_map = {
    ('Q1', 'Q2'): ['C'],
    ('Q2', 'Q1'): ['C'],
}


class Compiler(object):

    def __init__(self, alias=None, coupler_map=None):
        self._alias = alias if alias is not None else {}
        self._coupler_map = coupler_map if coupler_map is not None else {}

    def _transportAlias(self, gateMap):
        keys_new = []
        keys_new.extend(gateMap.keys())
        for _coupler_list in self._coupler_map.values():
            keys_new.extend(_coupler_list)
        gateMap_new = {qubit: [] for qubit in set(keys_new)}

        for qubit, gatelist in gateMap.items():
            for i, gate in enumerate(gatelist):
                # iSWAP专用
                if gate in ['iSWAP','CZ']:
                    gateMap_new[qubit].append(f':{i}:')
                ##############
                if qubit in self._alias and gate in self._alias[qubit]:
                    gateMap_new[qubit].extend(self._alias[qubit][gate])
                else:
                    gateMap_new[qubit].append(gate)
        return gateMap_new

    def compile(self, seq, q1='Q1', q2='Q2'):
        gateMap = {
            q1: list(seq[0]),
            q2: list(seq[1]),
        }
        gateMap = self._transportAlias(gateMap)
        return gateMap

    def compile_qc(self, seq, q1='Q1', q2='Q2', qc = 'QC'):
        gateMap = {
            q1: list(seq[0]),
            qc: list(seq[2]),
            q2: list(seq[1]),
        }
        return gateMap
