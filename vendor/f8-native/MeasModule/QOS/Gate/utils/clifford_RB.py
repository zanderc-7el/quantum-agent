# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

"""docstring for clifford_RB."""
import numpy as np
from functools import reduce


# clifford门的矩阵表示
matrixlist_clifford_singlequbit = np.array([
    [[1,  0], [0, 1]],
    [[0, -1j], [-1j, 0]],
    [[0, -1], [1, 0]],
    [[-1j,  0], [0, 1j]],

    [[1/np.sqrt(2), -1j/np.sqrt(2)], [-1j/np.sqrt(2), 1/np.sqrt(2)]],
    [[1/np.sqrt(2),  1j/np.sqrt(2)], [1j/np.sqrt(2), 1/np.sqrt(2)]],
    [[1/np.sqrt(2),  -1/np.sqrt(2)], [1/np.sqrt(2), 1/np.sqrt(2)]],
    [[1/np.sqrt(2),   1/np.sqrt(2)], [-1/np.sqrt(2), 1/np.sqrt(2)]],
    [[1/np.sqrt(2)-1j/np.sqrt(2), 0], [0, 1/np.sqrt(2)+1j/np.sqrt(2)]],
    [[1/np.sqrt(2)+1j/np.sqrt(2), 0], [0, 1/np.sqrt(2)-1j/np.sqrt(2)]],

    [[-1j/np.sqrt(2), -1j/np.sqrt(2)], [-1j/np.sqrt(2), 1j/np.sqrt(2)]],
    [[1j/np.sqrt(2), -1j/np.sqrt(2)], [-1j/np.sqrt(2), -1j/np.sqrt(2)]],
    [[-1j/np.sqrt(2), -1/np.sqrt(2)], [1/np.sqrt(2), 1j/np.sqrt(2)]],
    [[1j/np.sqrt(2), -1/np.sqrt(2)], [1/np.sqrt(2), -1j/np.sqrt(2)]],
    [[0, -1/np.sqrt(2)-1j/np.sqrt(2)], [1/np.sqrt(2)-1j/np.sqrt(2), 0]],
    [[0, -1/np.sqrt(2)+1j/np.sqrt(2)], [1/np.sqrt(2)+1j/np.sqrt(2), 0]],

    [[0.5-0.5j, -0.5-0.5j],  [0.5-0.5j,  0.5+0.5j]],
    [[0.5+0.5j, -0.5+0.5j],  [0.5+0.5j,  0.5-0.5j]],
    [[0.5+0.5j,  0.5-0.5j],  [-0.5-0.5j,  0.5-0.5j]],
    [[0.5-0.5j,  0.5+0.5j],  [-0.5+0.5j,  0.5+0.5j]],
    [[0.5-0.5j,  0.5-0.5j],  [-0.5-0.5j,  0.5+0.5j]],
    [[0.5+0.5j,  0.5+0.5j],  [-0.5+0.5j,  0.5-0.5j]],
    [[0.5+0.5j, -0.5-0.5j],  [0.5-0.5j,  0.5-0.5j]],
    [[0.5-0.5j, -0.5+0.5j],  [0.5+0.5j,  0.5+0.5j]],
])
# 分解的门的索引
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
# name为序号
namelist_clifford_singlequbit = [0, 1, 2, 3, 4, 5, 6, 7, 8,
                                 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23]

namelist = namelist_clifford_singlequbit
indexlist = indexlist_clifford_singlequbit
matrixlist = list(matrixlist_clifford_singlequbit)  # 需要转化为列表格式


def matrix_compare(a, b, phase=True):
    '''比较a,b两个矩阵是否相等'''
    if phase:  # 考虑不同相位
        result = any([np.where(abs(f*a-b) < 1e-5, True, False).all()
                      for f in [1, -1, 1j, -1j]])
    else:
        result = np.where(abs(a-b) < 1e-5, True, False).all()
    return result


def find_number(a):
    '''查找a矩阵在matrixlist中的序号'''
    for i, v in enumerate(matrixlist):
        if matrix_compare(a, v, phase=True):
            return i


def inverse_number(nlist):
    '''根据序号列表找出反转的矩阵序号'''
    nl = list(nlist)
    mat = reduce(np.dot, [matrixlist[i] for i in reversed(nl)])
    mat_inv = np.array(np.matrix(mat).H)
    inv_n = find_number(mat_inv)
    return inv_n


def random(size, interleaved=[], group=None):
    '''随机不包含反转门的序号列表
    group: 是要随机Clifford门的序号列表
    interleaved: 间插的参考门，clif-interleaved-clif-interleaved...
    '''
    if group is None:
        group = namelist
    # i_r=list(np.random.choice(group,size=int(size)))
    res = np.array([])
    for _ in range(int(size)):
        _r = np.append(np.random.choice(group, 1), interleaved)
        res = np.append(res, _r).astype(np.int32)
    return list(res)


def rb_numlist(size, interleaved=[], group=None):
    lst = random(size, interleaved, group)
    inv_n = inverse_number(lst)
    lst.append(inv_n)
    return lst


def gen_gateidx(nlist):
    '''根据序号列表生成索引序列'''
    index_seq = [f'clif_{i}' for i in nlist]
    return index_seq


def rb_gateidx(size, interleaved=[], group=None):
    '''产生RB索引序列'''
    lst = rb_numlist(size, interleaved, group)
    seq = gen_gateidx(lst)
    return seq

# def gen_XYseq(nlist):
#     '''根据序号列表生成索引序列'''
#     nl=list(nlist)
#     index_seq=reduce(np.append,[indexlist[i] for i in nl])
#     return index_seq

# def rbm_seq(size,group=None,interleaved=[]):
#     '''产生RBM索引序列'''
#     l1=random(size,group,interleaved)
#     l2=inverse_number(l1)
#     l1.append(l2)
#     seq=gen_XYseq(l1)
#     return seq

# def check_XYseq(seq):
#     '''检查索引序列的矩阵乘积是否归一化'''
#     kw={'I':0, 'X':1, 'Y':2, 'X/2':4, '-X/2':5, 'Y/2':6, '-Y/2':7}
#     idxs=[kw[i] for i in seq]
#     check_mat=reduce(np.dot,[matrixlist[i] for i in reversed(idxs)])
#     res = matrix_compare(check_mat,matrixlist[0],phase=True)
#     return res
