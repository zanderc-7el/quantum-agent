# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import pickle
import struct
from functools import reduce
from itertools import count, product, repeat
from operator import mul

import numpy as np

try:
    from qulab._config import config_dir
    base_dir = config_dir() / 'clifford'
    base_dir.mkdir(exist_ok=True)
except:
    from pathlib import Path
    base_dir = Path.home()


def cliffordOrder(n):
    """
    Order of complex Clifford group
    
    Sloane, N. J. A. (ed.). "Sequence A003956 (Order of Clifford group)".
    The On-Line Encyclopedia of Integer Sequences. OEIS Foundation.
    https://oeis.org/A003956
    """
    return reduce(mul, (((1 << (2 * j)) - 1) << 2 * j + 1
                        for j in range(1, n + 1)), 1)


__index_file = base_dir / "clifford_2qb_index.pickle"
__mul_table_file = base_dir / "clifford_2qb_mul_table_unsigned_short.dat"

__mul_table_packer = struct.Struct('<H')

__index2seq = None
__index2mat = None
__index2num = None
__seq2index = None
__num2index = None
__mulTable = None

NUMBEROFELEMENTS = 11520  # cliffordOrder(2)

# 相位规范化后，2 比特 Clifford 群元的矩阵元仅可能取以下值
elms = [
    0, 0, 0, 0, 1, 1j, -1, -1j, 1 / np.sqrt(2), 1j / np.sqrt(2),
    -1 / np.sqrt(2), -1j / np.sqrt(2), 0.5, 0.5j, -0.5, -0.5j
]

# 速查表，key 为模与相位组成的元组
# 对于模，0,1,2,3 分别对应 0, 1, 1/sqrt(2), 1/2
# 对于相位， 0,1,2,3 分别对应 0, pi/2, pi, 3pi/2
elms_map = {k: v for k, v in zip(product(range(4), repeat=2), elms)}


def normalize(mat):
    """
    将第一个非零的矩阵元相位转成 0，以保证仅相差一个全局相位的矩阵具有相同的表示。
    """
    for i, j in product(range(mat.shape[0]), range(mat.shape[1])):
        if np.abs(mat[i, j]) > 1e-3:
            mat = mat * np.abs(mat[i, j]) / mat[i, j]
            break

    return mat


def matToNum(mat, norm=True):
    """
    将一个 2 比特 Clifford 群元对应的矩阵转换为 64 位的整数
    
    由于规范化后矩阵元只有 13 种可能取值，故 4 x 4 的矩阵可以用不超过 64 位的整数表示
    """

    # 仅相隔一个全局相位的操作等价，故令第一个非零的矩阵元相位为 0，保证操作与矩阵一一对应
    if norm:
        mat = normalize(mat)

    absData, phaseData = 0, 0
    for index, (i, j) in zip(count(start=0, step=2), product(range(4),
                                                             repeat=2)):
        for k, v in elms_map.items():
            if abs(v - mat[i, j]) < 1e-3:
                a, phase = k
                break
        else:
            raise ValueError(f"Element {mat[i, j]} not allowed.")
        absData |= a << index
        phaseData |= phase << index
    return absData | (phaseData << 32)


def numToMat(num):
    """
    将 64 位整数还原成矩阵
    """
    absData, phaseData = num & 0xffffffff, num >> 32
    mat = np.zeros((4, 4), dtype=np.complex)

    for index, (i, j) in zip(count(start=0, step=2), product(range(4),
                                                             repeat=2)):
        a, phase = (absData >> index) & 0x3, (phaseData >> index) & 0x3
        mat[i, j] = elms_map[(a, phase)]
    return mat


#########################################################################
# 直接在 64 位整数表示上做各种矩阵运算
#########################################################################
def rot90(num):
    absData, phaseData = num & 0xffffffff, num >> 32
    newPhaseData = 0
    for index in range(0, 32, 2):
        newPhaseData |= (((phaseData >> index) + 1) & 0x3) << index
    return absData | (newPhaseData << 32)


def transpose(num):
    absData, phaseData = num & 0xffffffff, num >> 32
    newAbsData, newPhaseData = 0, 0

    for i, j in product(range(4), repeat=2):
        a, phase = (absData >> 2 * (4 * i + j)) & 0x3, (phaseData >> 2 *
                                                        (4 * i + j)) & 0x3
        newAbsData |= a << 2 * (4 * j + i)
        newPhaseData |= phase << 2 * (4 * j + i)
    return newAbsData | (newPhaseData << 32)


def conjugate(num):
    absData, phaseData = num & 0xffffffff, num >> 32
    newPhaseData = 0
    for index in range(0, 32, 2):
        phase = (phaseData >> index) & 0x3
        phase += phase << 1
        newPhaseData |= (phase & 0x3) << index
    return absData | (newPhaseData << 32)


def conjugateTranspose(num):
    absData, phaseData = num & 0xffffffff, num >> 32
    newAbsData, newPhaseData = 0, 0

    for i, j in product(range(4), repeat=2):
        a, phase = (absData >> 2 * (4 * i + j)) & 0x3, (phaseData >> 2 *
                                                        (4 * i + j)) & 0x3
        newAbsData |= a << 2 * (4 * j + i)
        phase += phase << 1
        newPhaseData |= (phase & 0x3) << 2 * (4 * j + i)
    return newAbsData | (newPhaseData << 32)


def mulNum(n1, n2):
    if __mulTable is None:
        return matToNum(numToMat(n1) @ numToMat(n2))
    else:
        index = __mul_table_packer.unpack_from(
            __mulTable,
            2 * (NUMBEROFELEMENTS * __num2index[n1] + __num2index[n2]))[0]
        return __index2num[index]


def mul(i1, i2):
    if __mulTable is None:
        return __num2index[matToNum(
            numToMat(__index2num[i1]) @ numToMat(__index2num[i2]))]
    else:
        return __mul_table_packer.unpack_from(__mulTable, 2 *
                                              (NUMBEROFELEMENTS * i1 + i2))[0]


#########################################################################
# 各种特殊门对应的矩阵
#########################################################################

one_qubit_mat = {
    'I': np.array([[1, 0], [0, 1]]),
    'X': np.array([[0, -1j], [-1j, 0]]),
    'Y': np.array([[0, -1], [1, 0]]),
    'X/2': np.array([[1, -1j], [-1j, 1]]) / np.sqrt(2),
    'Y/2': np.array([[1, -1], [1, 1]]) / np.sqrt(2),
    '-X/2': np.array([[1, 1j], [1j, 1]]) / np.sqrt(2),
    '-Y/2': np.array([[1, 1], [-1, 1]]) / np.sqrt(2),
    'Z': np.array([[1, 0], [0, -1]]),
    'S': np.array([[1, 0], [0, 1j]]),
    '-S': np.array([[1, 0], [0, -1j]]),
    'H': np.array([[1, 1], [1, -1]]) / np.sqrt(2),

    # non-clifford
    'T': np.array([[1, 0], [0, 1 / np.sqrt(2) + 1j / np.sqrt(2)]]),
    '-T': np.array([[1, 0], [0, 1 / np.sqrt(2) - 1j / np.sqrt(2)]]),
}

two_qubit_mat = {
    'CZ':
    np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, -1]]),
    'CNOT12':
    np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]]),
    'CNOT21':
    np.array([[1, 0, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0], [0, 1, 0, 0]]),
    'iSWAP':
    np.array([[1, 0, 0, 0], [0, 0, 1j, 0], [0, 1j, 0, 0], [0, 0, 0, 1]]),
    'SWAP':
    np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]),
    'CR':
    np.array([[np.cos(-np.pi/4), -1j*np.sin(-np.pi/4), 0, 0],
                  [-1j*np.sin(-np.pi/4), np.cos(-np.pi/4), 0, 0], 
                  [0, 0, np.cos(-np.pi/4), 1j*np.sin(-np.pi/4)], 
                  [0, 0, 1j*np.sin(-np.pi/4), np.cos(-np.pi/4)]]),

    # non-clifford
    'SQiSWAP':
    np.array([[1, 0, 0, 0], [0, 1 / np.sqrt(2), 1j / np.sqrt(2), 0],
              [0, 1j / np.sqrt(2), 1 / np.sqrt(2), 0], [0, 0, 0, 1]])
}


def seq2mat(seq, N=2):
    """
    计算给定序列对应的矩阵
    """
    if N == 1:
        ret = np.eye(2)
        for a in seq:
            if a in one_qubit_mat:
                ret = one_qubit_mat[a] @ ret
            else:
                raise ValueError(f'Unexcept gate {a}')
    elif N == 2:
        ret = np.eye(4)
        for a, b in zip(*seq):
            if a.startswith('Sleep'):
                a = 'I'
            if b.startswith('Sleep'):
                b = 'I'
            if a == b and a in {'CZ', 'iSWAP', 'SWAP', 'SQiSWAP', 'CR', 'CNOT12'}:
                ret = two_qubit_mat[a] @ ret
            elif a == 'Control' and b == 'Target':
                ret = two_qubit_mat['CNOT12'] @ ret
            elif b == 'Control' and a == 'Target':
                ret = two_qubit_mat['CNOT21'] @ ret
            elif a in one_qubit_mat and b in one_qubit_mat:
                ret = np.kron(one_qubit_mat[a], one_qubit_mat[b]) @ ret
            else:
                raise ValueError(f'Unexcept gate {a} {b}')
    else:
        raise ValueError('Only support 1 or 2 bits.')

    return normalize(ret)


def seq2index(seq, N=2):
    if N == 1:
        seq = (tuple(['I'] * len(seq)), seq)
    return __num2index[matToNum(seq2mat(seq, 2))]


def num2index(n):
    return __num2index[n]


def index2num(i):
    return __index2num[i]


def index2mat(i):
    return __index2mat[i]


# One qubit Clifford group
C1 = {
    # Paulis
    0: ('I', ),
    1: ('X', ),
    2: ('Y', ),
    3: ('Y', 'X'),

    # 2 pi / 3 rotations
    4: ('X/2', 'Y/2'),
    5: ('X/2', '-Y/2'),
    6: ('-X/2', 'Y/2'),
    7: ('-X/2', '-Y/2'),
    8: ('Y/2', 'X/2'),
    9: ('Y/2', '-X/2'),
    10: ('-Y/2', 'X/2'),
    11: ('-Y/2', '-X/2'),

    # pi / 2 rotations
    12: ('X/2', ),
    13: ('-X/2', ),
    14: ('Y/2', ),
    15: ('-Y/2', ),
    16: ('-X/2', 'Y/2', 'X/2'),
    17: ('-X/2', '-Y/2', 'X/2'),

    # Hadamard-like
    18: ('X', 'Y/2'),
    19: ('X', '-Y/2'),
    20: ('Y', 'X/2'),
    21: ('Y', '-X/2'),
    22: ('X/2', 'Y/2', 'X/2'),
    23: ('-X/2', 'Y/2', '-X/2')
}

S1 = {0: ('I', ), 1: ('Y/2', 'X/2'), 2: ('-X/2', '-Y/2')}

S1hx = {0: ('X/2', ), 1: ('X/2', 'Y/2', 'X/2'), 2: ('-Y/2', )}

S1hy = {0: ('Y/2', ), 1: ('Y', 'X/2'), 2: ('-X/2', '-Y/2', 'X/2')}

short_names = {
    0: 'I',
    1: 'X',
    2: 'Y',
    3: 'Z',
    12: 'X/2',
    13: '-X/2',
    14: 'Y/2',
    15: '-Y/2',
    16: 'S',
    17: '-S',
    19: 'H',
    711: 'CNOT',
    722: 'CZ',
    2237: 'CNOT21',
    8973: '-iSWAP',
    9972: 'iSWAP',
    10959: 'SWAP',
}

short_names.update({v: k for k, v in short_names.items()})


def fill_seq_pair(A, B):
    """
    填充必要的 I 作为占位符
    """
    if len(A) > len(B):
        B = ('I', ) * (len(A) - len(B)) + B
    elif len(B) > len(A):
        A = ('I', ) * (len(B) - len(A)) + A
    return A, B


def short_seq_pair(A, B):
    """
    去掉多余的 I
    """
    C, D = [], []
    for x, y in zip(A, B):
        if x == 'I' and y == 'I':
            continue
        else:
            C.append(x)
            D.append(y)
    if len(C) == 0:
        return ('I', ), ('I', )
    else:
        return tuple(C), tuple(D)


def simplfy_seq(seq, N=1):
    seq1, seq2 = [], []
    if N == 1:
        step_iter = zip(repeat('I'), seq)
    else:
        step_iter = zip(*seq)

    current = 0
    for A, B in step_iter:
        if A in short_names and B in short_names:
            if A == 'CZ':
                current = mul(short_names['CZ'], current)
            else:
                current = mul(__seq2index[((A, ), (B, ))], current)
            continue
        elif A not in short_names and B in short_names:
            current = mul(__seq2index[(('I', ), (B, ))], current)
            A, B = A, 'I'
        elif B not in short_names and A in short_names:
            current = mul(__seq2index[((A, ), ('I', ))], current)
            A, B = 'I', B
        else:
            current = mul(__seq2index[(('I', ), (B, ))], current)
        q1, q2 = __index2seq[current]
        seq1.extend(list(q1))
        seq2.extend(list(q2))
        seq1.append(A)
        seq2.append(B)
        current = 0
    if current != 0:
        q1, q2 = __index2seq[current]
        seq1.extend(list(q1))
        seq2.extend(list(q2))
    if len(seq1) == 0:
        seq1, seq2 = ('I', ), ('I', )

    if N == 1:
        return seq2
    else:
        return (seq1, seq2)


def TwoQubitCliffordElementSequenceGenerater():
    """
    生成全部 11520 个群元对应的操作序列
    """

    # single qubit class 0 ~ 576
    for i, j in product(range(24), repeat=2):
        A, B = fill_seq_pair(C1[i], C1[j])
        yield short_seq_pair(A, B)

    # CNOT-like class 576 ~ 5760
    for i, j in product(range(24), repeat=2):
        for k, l in product(range(3), repeat=2):
            A, B = fill_seq_pair(C1[i], C1[j])
            C, D = fill_seq_pair(S1[k], S1hy[l])
            yield short_seq_pair(
                A + ('CZ', ) + C,
                B + ('CZ', ) + D,
            )

    # iSWAP-like class 5760 ~ 10944
    for i, j in product(range(24), repeat=2):
        for k, l in product(range(3), repeat=2):
            A, B = fill_seq_pair(C1[i], C1[j])
            C, D = fill_seq_pair(S1hy[k], S1hx[l])
            yield short_seq_pair(A + ('CZ', 'Y/2', 'CZ') + C,
                                 B + ('CZ', 'X/2', 'CZ') + D)

    # SWAP-like class 10944 ~ 11520
    for i, j in product(range(24), repeat=2):
        A, B = fill_seq_pair(C1[i], C1[j])
        yield short_seq_pair(A + ('CZ', '-Y/2', 'CZ', 'Y/2', 'CZ', 'I'),
                             B + ('CZ', 'Y/2', 'CZ', '-Y/2', 'CZ', 'Y/2'))


def TwoQubitCliffordElementMatrixGenerater():
    for seq in TwoQubitCliffordElementSequenceGenerater():
        yield seq2mat(seq)


def TwoQubitCliffordMulTableGenerater(start=0):
    index2mat = [mat for mat in TwoQubitCliffordElementMatrixGenerater()]

    # already normalized in seq2mat
    num2index = {
        matToNum(mat, norm=False): i
        for i, mat in enumerate(index2mat)
    }

    for index in range(start, NUMBEROFELEMENTS * NUMBEROFELEMENTS):
        i, j = index // NUMBEROFELEMENTS, index % NUMBEROFELEMENTS
        yield i, j, num2index[matToNum(index2mat[i] @ index2mat[j])]

    # for count, (i, j) in enumerate(product(range(NUMBEROFELEMENTS), repeat=2)):
    #     if count < start:
    #         continue
    #     yield i, j, num2index[matToNum(index2mat[i] @ index2mat[j])]


def _TwoQubitCliffordElementCZBaseSequenceGenerater():
    # single qubit class 0 ~ 576
    for i, j in product(range(24), repeat=2):
        A, B = fill_seq_pair(C1[i], C1[j])
        yield short_seq_pair(A, B)

    A = ['I', 'X/2', '-X/2', 'X', 'Y/2', '-Y/2', 'Y']
    B = ['I', 'Z', 'S', '-S']

    # CNOT-like class 576 ~ 5760
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            yield short_seq_pair(
                (pulses[0], 'CZ', pulses[2], rz[0]),
                (pulses[1], 'CZ', pulses[3], rz[1]),
            )

    # iSWAP-like class 5760 ~ 10944
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            for c in product(['Y/2', 'X/2'], repeat=2):
                yield short_seq_pair(
                    (pulses[0], 'CZ', c[0], 'CZ', pulses[2], rz[0]),
                    (pulses[1], 'CZ', c[1], 'CZ', pulses[3], rz[1]),
                )

    # SWAP-like class 10944 ~ 11520
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            yield short_seq_pair(
                (pulses[0], 'CZ', '-Y/2', 'CZ', 'Y/2', 'CZ', pulses[2], rz[0]),
                (pulses[1], 'CZ', 'Y/2', 'CZ', '-Y/2', 'CZ', pulses[3], rz[1]),
            )


def _TwoQubitCliffordElementiSWAPBaseSequenceGenerater():
    # single qubit class 0 ~ 576
    for i, j in product(range(24), repeat=2):
        A, B = fill_seq_pair(C1[i], C1[j])
        yield short_seq_pair(A, B)

    A = ['I', 'X/2', '-X/2', 'X', 'Y/2', '-Y/2', 'Y']
    B = ['I', 'Z', 'S', '-S']

    # CNOT-like class 576 ~ 5760
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            for c in ['X/2', 'Y/2']:
                yield short_seq_pair(
                    (pulses[0], 'iSWAP', c, 'iSWAP', pulses[2], rz[0]),
                    (pulses[1], 'iSWAP', 'I', 'iSWAP', pulses[3], rz[1]),
                )

    # iSWAP-like class 5760 ~ 10944
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            yield short_seq_pair(
                (pulses[0], 'iSWAP', pulses[2], rz[0]),
                (pulses[1], 'iSWAP', pulses[3], rz[1]),
            )

    # SWAP-like class 10944 ~ 11520
    for pulses in product(A, repeat=4):
        for rz in product(B, repeat=2):
            yield short_seq_pair(
                (pulses[0], 'iSWAP', 'I', 'iSWAP', 'X/2', 'iSWAP', pulses[2],
                 rz[0]),
                (pulses[1], 'iSWAP', 'X/2', 'iSWAP', 'I', 'iSWAP', pulses[3],
                 rz[1]),
            )


def TwoQubitCliffordElementFilter(iterable):
    group = set()
    for seq in iterable:
        index = seq2index(seq)
        if index not in group:
            group.add(index)
            yield index, seq


def buildMulTable():
    state_file = base_dir / 'start.pic'

    if not __mul_table_file.exists():
        buf = bytearray(NUMBEROFELEMENTS * NUMBEROFELEMENTS * 2)
        for offset in range(0, len(buf), 2):
            __mul_table_packer.pack_into(buf, offset, 0x8000)
        start = 0
    elif not state_file.exists():
        buf = __mul_table_file.read_bytes()
        for offset in range(0, len(buf), 2):
            if __mul_table_packer.unpack_from(buf, offset)[0] & 0x8000 != 0:
                break
        else:
            return
        start = offset // 2
    else:
        with open(state_file, 'rb') as f:
            start = pickle.load(f)
        buf = __mul_table_file.read_bytes()

    try:
        print(
            f'start from {start//NUMBEROFELEMENTS}, {start%NUMBEROFELEMENTS}')
        offset = 2 * start
        for i, j, v in TwoQubitCliffordMulTableGenerater(start):
            __mul_table_packer.pack_into(buf, offset, v)
            offset += 2
            start += 1
        state_file.unlink(missing_ok=True)
        print('Multiplication Table build done!')
    finally:
        __mul_table_file.write_bytes(buf)
        if start < NUMBEROFELEMENTS * NUMBEROFELEMENTS:
            with open(state_file, 'wb') as f:
                pickle.dump(start, f)


def __init():
    global __index2seq, __index2mat, __index2num, __seq2index, __num2index, __mulTable
    if __index2seq is None:
        if __index_file.exists():
            with open(__index_file, 'rb') as f:
                info = pickle.load(f)
                __index2seq = info['index2seq']
                __index2mat = info['index2mat']
                __index2num = info['index2num']
                __seq2index = info['seq2index']
                __num2index = info['num2index']
                __index2seq[722] = (('CZ', ), ('CZ', ))
                __seq2index[(('CZ', ), ('CZ', ))] = 722

            state_file = base_dir / 'start.pic'

            if __mul_table_file.exists() and not state_file.exists():
                __mulTable = __mul_table_file.read_bytes()
        else:
            __index2seq = [
                seq for seq in TwoQubitCliffordElementSequenceGenerater()
            ]
            __index2mat = [seq2mat(seq) for seq in __index2seq]
            __index2num = [matToNum(mat) for mat in __index2mat]
            __seq2index = {v: i for i, v in enumerate(__index2seq)}
            __num2index = {v: i for i, v in enumerate(__index2num)}

            info = {
                'index2seq': __index2seq,
                'index2mat': __index2mat,
                'index2num': __index2num,
                'seq2index': __seq2index,
                'num2index': __num2index
            }
            with open(__index_file, 'wb') as f:
                pickle.dump(info, f)


def invSequence(seq, N=2):
    invMat = np.conj(seq2mat(seq, N=N).T)
    if N == 1:
        invMat = np.kron(np.eye(2), invMat)
    invNum = matToNum(invMat)
    invIndex = __num2index[invNum]

    if N == 1:
        return __index2seq[invIndex][1]
    else:
        return __index2seq[invIndex]


def randomOneQubitSequence(cycle):
    index = np.random.randint(0, 24, cycle)
    seq = ()
    for i in index:
        seq += __index2seq[i][1]
    return seq


def randomOneQubitSequenceAndRef(cycle, gateIndexOrName):
    gateIndex = gateIndexOrName if isinstance(
        gateIndexOrName, int) else short_names[gateIndexOrName]
    index = np.random.randint(0, 23, cycle)
    seq = ()
    ref = ()
    for i in index:
        if i == gateIndex:
            i = 23
        seq += __index2seq[i][1]
        seq += __index2seq[gateIndex][1]
        ref += __index2seq[i][1]
        ref += ('I', )
    return seq, ref


def randomTwoQubitSequenceAndRef(cycle):
    seq_A, seq_B = (), ()
    ref_A, ref_B = (), ()

    index = np.random.randint(0, 24 * 24, cycle)

    for i in index:
        A, B = fill_seq_pair(__index2seq[i][0], __index2seq[i][1])
        seq_A += A
        seq_B += B
        seq_A += ('CZ', )
        seq_B += ('CZ', )
        ref_A += A
        ref_B += B
        ref_A += ('I', )
        ref_B += ('I', )

    return (seq_A, seq_B), (ref_A, ref_B)


def applySeq(seq, circuit):
    """apply sequence to qiskit.QuantumCircuit

    Args:
        seq: gates sequence
        circuit: qiskit.QuantumCircuit(2,2)
    """
    for gates in zip(*seq):
        for i, gate in enumerate(gates):
            if gate == 'I':
                circuit.iden(i)
            elif gate == 'X':
                circuit.rx(np.pi, i)
            elif gate == 'X/2':
                circuit.rx(np.pi / 2, i)
            elif gate == '-X/2':
                circuit.rx(-np.pi / 2, i)
            elif gate == 'Y':
                circuit.ry(np.pi, i)
            elif gate == 'Y/2':
                circuit.ry(np.pi / 2, i)
            elif gate == '-Y/2':
                circuit.ry(-np.pi / 2, i)
        if gates[0] == gates[1] and gates[0] == 'CZ':
            circuit.cz(0, 1)


def drawSeq(seq, add_inv=False, add_measure=False):
    """draw sequence
    """
    from qiskit import QuantumCircuit

    circuit = QuantumCircuit(2, 2)
    applySeq(seq, circuit)
    if add_inv:
        applySeq(invSequence(seq), circuit)
    if add_measure:
        circuit.measure([0, 1], [0, 1])
    circuit.draw(output='mpl')


__init()

if __name__ == "__main__":
    # 循环次数
    cycle = 500

    # 生成 X gate 对应的 RB 序列及参考序列
    seq, ref = randomOneQubitSequenceAndRef(cycle, 'X')
    # 计算对应 seq 的逆序列
    invSeq = invSequence(seq, N=1)

    # 生成 CZ 门的 RB 序列及对应的参考序列
    seq, ref = randomTwoQubitSequenceAndRef(cycle)
    # 计算对应 seq 的逆序列
    invSeq = invSequence(seq, N=2)
