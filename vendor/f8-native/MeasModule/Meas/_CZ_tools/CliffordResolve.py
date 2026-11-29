# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import pickle

try:
    from QOS._config import config_dir
    base_dir = config_dir() / 'clifford'
    base_dir.mkdir(exist_ok=True)
except:
    from pathlib import Path
    base_dir = Path.home()

__clifford_resolve_CZ_file = base_dir / "clifford_2qb_cz_base_seq.pickle"
__clifford_resolve_iSWAP_file = base_dir / "clifford_2qb_iswap_base_seq.pickle"
__clifford_resolve_CR_file = base_dir / 'CRBaseCliffordSeqList.pickle'
__clifford_resolve_CNOT12_file = base_dir / 'CNOT12BaseCliffordSeqList.pickle'

clifford_resolve_CZ = None
clifford_resolve_iSWAP = None
clifford_resolve_CR = None
clifford_resolve_CNOT12 = None

def CliffordResolve(base='CZ'):
    global clifford_resolve_CZ
    global clifford_resolve_iSWAP
    global clifford_resolve_CR
    global clifford_resolve_CNOT12
    if base == 'CZ':
        if clifford_resolve_CZ is None:
            with open(__clifford_resolve_CZ_file, 'rb') as f:
                clifford_resolve_CZ = pickle.load(f)
        return clifford_resolve_CZ
    elif base == 'iSWAP':
        if clifford_resolve_iSWAP is None:
            with open(__clifford_resolve_iSWAP_file, 'rb') as f:
                clifford_resolve_iSWAP = pickle.load(f)
        return clifford_resolve_iSWAP
    elif base == 'CR':
        if clifford_resolve_CR is None:
            with open(__clifford_resolve_CR_file, 'rb') as f:
                clifford_resolve_CR = pickle.load(f)
        return clifford_resolve_CR
    elif base == 'CNOT12':
        if clifford_resolve_CNOT12 is None:
            with open(__clifford_resolve_CNOT12_file, 'rb') as f:
                clifford_resolve_CNOT12 = pickle.load(f)
        return clifford_resolve_CNOT12
    else:
        raise Exception(f'None Clifford Group based on "{base}"!')