# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import numpy as np

from QOS.Math.cliffords import (matToNum, num2index, seq2mat)
from .CliffordResolve import CliffordResolve

def invSequence(seq,N=2,base='CZ'):
    invMat = np.conj(seq2mat(seq, N=N).T)
    if N == 1:
        invMat = np.kron(np.eye(2), invMat)
    invNum = matToNum(invMat)
    invIndex = num2index(invNum)

    clifford_resolve = CliffordResolve(base=base)
    if N == 1:
        return clifford_resolve[invIndex][1]
    else:
        return clifford_resolve[invIndex]

def randomSeqAndRef(cycle,
                    interlive='CZ',
                    fill_time=0,
                    single=True,
                    withInv=True,
                    init=None,
                    finalize=None,
                    base='CZ'
                   ):
    if single:
        index = np.random.randint(0, 24 * 24, cycle)
    else:
        index = np.random.randint(0, 11520, cycle)

    seq1, seq2 = (), ()
    ref1, ref2 = (), ()

    clifford_resolve = CliffordResolve(base=base)
    for i in index:
        A, B = clifford_resolve[i]
        if isinstance(interlive, tuple):
            seq1 += A + (interlive[0], )
            seq2 += B + (interlive[1], )
        else:
            seq1 += A + (interlive, )
            seq2 += B + (interlive, )
        if fill_time > 0:
            ref1 += A + (f"Sleep_{fill_time}", )
            ref2 += B + (f"Sleep_{fill_time}", )
        else:
            ref1 += A
            ref2 += B
    seq, ref = (seq1, seq2), (ref1, ref2)

    if withInv:
        invSeq = invSequence(seq,2,base=base)
        invRef = invSequence(ref,2,base=base)
        seq = (seq[0] + invSeq[0], seq[1] + invSeq[1])
        ref = (ref[0] + invRef[0], ref[1] + invRef[1])
        
    if init:
        seq = (init[0] + seq[0], init[1] + seq[1])
        ref = (init[0] + ref[0], init[1] + ref[1])
        
    if finalize:
        seq = (seq[0] + finalize[0], seq[1] + finalize[1])
        ref = (ref[0] + finalize[0], ref[1] + finalize[1])

    return seq, ref