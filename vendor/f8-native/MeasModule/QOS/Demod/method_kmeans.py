# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/05/31

import numpy as np
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans

from .method_original import _count_Data


def getCount_nearest(S, centers):
    '''支持多比特多能级singleshot计数
    Parameters:
        S: shape应为(:,shots,qubitnum)
        centers: 不同能级的中心，二维复数，（level_n,qubitnum)
    '''
    level_n, qubit_n = centers.shape
    assert S.shape[-1] == qubit_n, f'data S ({S.shape}), centers {centers.shape}, qubitnum not equal!'
    _S = np.argmin(np.abs([S-cent for cent in centers]),
                   axis=0) @ (level_n**np.arange(qubit_n-1, -1, -1))
    return _count_Data(_S, N=qubit_n, level_n=level_n)


def getParameters_kmeans_multiq(SS):
    '''
    Parameters:
        SS: 二维复数序列，(state_n,shots,qubit_n)
    Return: 
        centers: (state_n,qubit_n), 
        readout_cnt: (state_n,state_n)
    '''
    SS = np.asarray(SS)
    state_n, shots, qubit_n = SS.shape
    n_clusters = state_n

    y = SS.reshape((-1, qubit_n))
    Y = np.append(y.real, y.imag, axis=-1)

    km = KMeans(n_clusters=n_clusters, random_state=0).fit(Y)
    cluster_centers = km.cluster_centers_
    labels_1d = km.labels_
    labels = labels_1d.reshape((state_n, shots))
    # state_index = np.around(labels.mean(axis=1)).astype(int)
    state_index = [np.argmax(np.bincount(
        labels[i], minlength=n_clusters)) for i in range(state_n)]

    readout_cnt = []
    for i in range(n_clusters):
        _cnt = np.bincount(labels[i], minlength=n_clusters)
        cnt = _cnt[state_index]
        readout_cnt.append(cnt)
    readout_cnt = np.asarray(readout_cnt)

    _cluster_centers = cluster_centers.reshape((n_clusters, 2, qubit_n))
    _centers = _cluster_centers[:, 0, :]+1j*_cluster_centers[:, 1, :]
    centers = _centers[state_index]
    return centers, readout_cnt


def getParameters_kmeans_1q(SS):
    '''
    Parameters:
        SS: 二维复数序列，(state_n,shots)
            state_n = level_n**qnum
    Return: 
        centers: (state_n),
        readout_cnt: ()
    '''
    n_clusters, labels, state_index, centers = kmeans_method(SS)

    readout_cnt = []
    for i in range(n_clusters):
        _cnt = np.bincount(labels[i], minlength=n_clusters)
        cnt = _cnt[state_index]
        readout_cnt.append(cnt)
    readout_cnt = np.asarray(readout_cnt)
    return centers, readout_cnt


def kmeans_method(SS):
    SS = np.asarray(SS)
    state_n, shots = SS.shape
    n_clusters = state_n

    y = SS.flatten()
    Y = np.array([y.real, y.imag]).T
    km = KMeans(n_clusters=n_clusters, random_state=0).fit(Y)
    cluster_centers = km.cluster_centers_
    labels_1d = km.labels_
    labels = labels_1d.reshape((state_n, shots))
    # state_index = np.around(labels.mean(axis=1)).astype(int)
    state_index = [np.argmax(np.bincount(
        labels[i], minlength=n_clusters)) for i in range(state_n)]
    _centers = cluster_centers[:, 0]+1j*cluster_centers[:, 1]
    centers = _centers[state_index]
    return n_clusters, labels, state_index, centers


def plot_kmeans_1q(SS, mode=0):
    '''
    SS: 二维复数序列，(state_n,shots)
    '''
    n_clusters, labels, state_index, centers = kmeans_method(SS)

    fig = plt.figure()
    plt.clf()
    plt.axis('equal')

    colors = 'bgrcmykbgrcmykbgrcmykbgrcmyk'
    if mode == 0:
        y = np.asarray(SS).flatten()

        for k, col in zip(range(n_clusters), colors):
            my_members = (labels.flatten() == state_index[k])
            plt.plot(y.real[my_members], y.imag[my_members],
                     col + '.', markersize=1,)
            plt.plot(centers[k].real, centers[k].imag, 'o', markerfacecolor=col,
                     markeredgecolor='k', markersize=10, label=f'{k}')
    elif mode == 1:
        for k, col in zip(range(n_clusters), colors):
            plt.plot(SS[k].real, SS[k].imag, col + '.', markersize=1,)
        for k, col in zip(range(n_clusters), colors):
            plt.plot(centers[k].real, centers[k].imag, 'o', markerfacecolor=col,
                     markeredgecolor='k', markersize=10, label=f'{k}')
        plt.legend(loc='best')
    plt.title('Estimated number of clusters: %d' % n_clusters)
    plt.show()
    return fig
