import numpy as np
import re

indexlist_clifford_singlequbit = [
    ['I'],
    ['X'],
    ['Y'],
    ['Y', 'X'],

    ['X/2'],
    ['-X/2'],
    ['Y/2'],
    ['-Y/2'],
    ['-X/2', 'Y/2', 'X/2'],
    ['-X/2', '-Y/2', 'X/2'],

    ['X', '-Y/2'],
    ['X', 'Y/2'],
    ['Y', 'X/2'],
    ['Y', '-X/2'],
    ['X/2', 'Y/2', 'X/2'],
    ['-X/2', 'Y/2', '-X/2'],

    ['Y/2', 'X/2'],
    ['Y/2', '-X/2'],
    ['-Y/2', 'X/2'],
    ['-Y/2', '-X/2'],
    ['X/2', '-Y/2'],
    ['-X/2', '-Y/2'],
    ['X/2', 'Y/2'],
    ['-X/2', 'Y/2'],
]

indexlist_AllXY_singlequbit = [
    ['I', 'I'],
    ['X', 'X'],
    ['Y', 'Y'],
    ['X', 'Y'],
    ['Y', 'X'],

    ['X/2', 'I'],
    ['Y/2', 'I'],
    ['X/2', 'Y/2'],
    ['Y/2', 'X/2'],
    ['X/2', 'Y'],
    ['Y/2', 'X'],
    ['X', 'Y/2'],
    ['Y', 'X/2'],
    ['X/2', 'X'],
    ['X', 'X/2'],
    ['Y/2', 'Y'],
    ['Y', 'Y/2'],

    ['X', 'I'],
    ['Y', 'I'],
    ['X/2', 'X/2'],
    ['Y/2', 'Y/2'],
]


def aliasMap_decompos(qubit, index):
    theta_err = 1e-4
    d1 = {
        'I': ['U_0_0'],
        'X': ['U_0_90', 'U_0_90'],
        'Y': ['U_90_90', 'U_90_90'],
        '-X': ['U_0_-90', 'U_0_-90'],
        '-Y': ['U_90_-90', 'U_90_-90'],
        # 'X': ['U_0_180'],
        # 'Y': ['U_90_180'],
        'X/2':  ['U_0_90'],
        '-X/2': ['U_0_-90'],
        'Y/2':  ['U_90_90'],
        '-Y/2': ['U_90_-90'],
        'DRAG_2': ['AllXY_12'],
        'DRAG_1': ['AllXY_11'],
    }

    if bool(re.match('clif_', index)):
        clif_n = int(index.split('_')[1])
        return indexlist_clifford_singlequbit[clif_n]
    elif bool(re.match('AllXY_', index)):
        AllXY_n = int(index.split('_')[1])
        return indexlist_AllXY_singlequbit[AllXY_n]
    elif index in d1.keys():
        return d1.get(index)
    elif bool(re.match('U_', index)):
        _, _phi, _theta = index.split('_')
        phi, theta = float(_phi), float(_theta)
        if np.abs(np.abs(theta)-90) < theta_err or np.abs(theta) < theta_err:
            ## 0/90 不分解
            return None
        else:
            # U(theta,phi) 可分解为:
            # [(弧度制)
            #     U(pi/2, phi-pi/2),
            #     U(pi/2, phi-theta-pi*3/2),
            #     Rz(theta)
            # ]
            theta_arc = theta/180*np.pi
            return [f'U_{phi-90}_90', f'U_{phi-theta-270}_90', f'Rz_{theta_arc}']
    else:
        return None
