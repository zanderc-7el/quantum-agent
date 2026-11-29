# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/05/01

import matplotlib.pyplot as plt
import numpy as np
from sklearn import svm
from datetime import datetime

def cdf(t, data):
    data.sort()
    x = data
    y = np.linspace(0, 1, len(data))
    return np.interp(t, x, y, left=0, right=1)


def plotLine(c0, c1, ax):
    t = np.linspace(0, 1, 2)
    c = (c1 - c0) * t + c0
    ax.plot(c.real, c.imag)


def plotCircle(c0, r, ax):
    t = np.linspace(0, 1, 101) * 2 * np.pi
    s = c0 + r * np.exp(1j * t)
    ax.plot(s.real, s.imag)


def plotEllipse(c0, a, b, phi, ax):
    t = np.linspace(0, 1, 101) * 2 * np.pi
    c = np.exp(1j * t)
    s = c0 + (c.real * a + 1j * c.imag * b) * np.exp(1j * phi)
    ax.plot(s.real, s.imag)


def getThresholdInfo(s0, s1):
    data = np.hstack([s0, s1])
    scale = 0.2 * np.abs(data).max()
    data /= scale
    target = np.hstack([np.zeros_like(s0,dtype=int), np.ones_like(s1,dtype=int)])
    X = np.c_[np.real(data), np.imag(data)]
    clf = svm.LinearSVC()
    clf.fit(X, target)
    A, B, C = clf.coef_[0, 0], clf.coef_[0, 1], clf.intercept_[0]
    phi = np.arctan2(B, A)
    #thr = -scale * C / np.sqrt(A**2 + B**2)

    re0 = (s0 * np.exp(-1j * phi)).real
    re1 = (s1 * np.exp(-1j * phi)).real
    im0 = (s0 * np.exp(-1j * phi)).imag
    im1 = (s1 * np.exp(-1j * phi)).imag

    x = np.unique(np.hstack([re0, re1]))
    x.sort()
    a = cdf(x, re0)
    b = cdf(x, re1)
    c = a - b

    visibility = c.max()
    thr = x[c == visibility].mean()

    c0, a0, b0 = np.mean(s0), np.std(re0), np.std(im0)
    c1, a1, b1 = np.mean(s1), np.std(re1), np.std(im1)

    return {
        'threshold': thr,
        'phi': phi,
        'visibility': (visibility, cdf(thr, re0), cdf(thr, re1)),
        'signal': (re0, re1),
        'idle': (im0, im1),
        'center': (c0, c1),
        'std': (a0, b0, a1, b1),
        'cdf': (x, a, b, c)
    }


def plotDistribution(measQ, probScale, probFreq, s0, s1, fig=None, info=None):
    if info is None:
        info = getThresholdInfo(s0, s1)
    thr, phi = info['threshold'], info['phi']
    visibility, p0, p1 = info['visibility']
    print(
        f"thr={thr:.6f}, phi={phi:.6f}, visibility={visibility:.3f}, {p0}, {1-p1}"
    )

    if fig is None:
        fig = plt.figure()
    ax1 = fig.add_subplot(121)
    if (len(s0) + len(s1)) < 5000:
        ax1.plot(np.real(s0), np.imag(s0), '.', alpha=0.2)
        ax1.plot(np.real(s1), np.imag(s1), '.', alpha=0.2)
    else:
        _, *bins = np.histogram2d(np.real(np.hstack([s0, s1])),
                                  np.imag(np.hstack([s0, s1])),
                                  bins=50)

        H0, *_ = np.histogram2d(np.real(s0),
                                np.imag(s0),
                                bins=bins,
                                density=True)
        H1, *_ = np.histogram2d(np.real(s1),
                                np.imag(s1),
                                bins=bins,
                                density=True)
        vlim = max(np.max(np.abs(H0)), np.max(np.abs(H1)))

        ax1.imshow(H1.T - H0.T,
                   alpha=(np.fmax(H0.T, H1.T) / vlim).clip(0, 1),
                   interpolation='nearest',
                   origin='lower',
                   cmap='coolwarm',
                   vmin=-vlim,
                   vmax=vlim,
                   extent=(bins[0][0], bins[0][-1], bins[1][0], bins[1][-1]))

    ax1.axis('equal')
    ax1.set_xticks([])
    ax1.set_yticks([])
    for s in ax1.spines.values():
        s.set_visible(False)

    c0, c1 = info['center']
    a0, b0, a1, b1 = info['std']
    plotEllipse(c0, 2 * a0, 2 * b0, phi, ax1)
    plotEllipse(c1, 2 * a1, 2 * b1, phi, ax1)

    im0, im1 = info['idle']
    lim = min(im0.min(), im1.min()), max(im0.max(), im1.max())
    t = (np.linspace(lim[0], lim[1], 2) + 1j * thr) * np.exp(-1j * phi)
    ax1.plot(t.imag, t.real, 'k--')

    ax1.plot(np.real(c0), np.imag(c0), 'o', color='C3')
    ax1.plot(np.real(c1), np.imag(c1), 'o', color='C4')

    text_content = r'''$Fid\_\left|0\right\rangle\ =\ %.4f$
                     $Fid\_\left|1\right\rangle\ =\ %.4f$''' % (p0, 1-p1)
    ax1.text(0.4, 0.9, text_content, transform=ax1.transAxes, fontsize=12, horizontalalignment='right', verticalalignment='top')

    ax2 = fig.add_subplot(122)
    re0, re1 = info['signal']
    ax2.hist(re0, bins=50, alpha=0.5)
    ax2.hist(re1, bins=50, alpha=0.5)
    ax2.set_ylabel('Count')
    ax2.set_xlabel('Projection Axes')

    x, a, b, c = info['cdf']
    ax3 = ax2.twinx()
    ax3.plot(x, a)
    ax3.plot(x, b)
    ax3.plot(x, c)
    ax3.set_ylim(0, 1.1)
    ax3.vlines(thr, 0, 1.1, 'k')
    ax3.set_ylabel('Probility')
    ax3.text(-0.1, 1.05, '%s ProbScale=%.3f ProbFreq=%.3f MHz' % (measQ,probScale,probFreq/1e6), transform=ax3.transAxes,
         horizontalalignment='center', verticalalignment='bottom')
              
    current_datetime = datetime.now()  
    year_str = current_datetime.strftime('%Y')
    date_str = current_datetime.strftime('%m%d') 
    time_str = current_datetime.strftime('%H%M%S')
    plt.savefig(r'D:\Data\QuLabData_F2\%s\%s\ReadoutM_%s_%s.jpg'%(year_str,date_str,measQ,time_str))

    return info

def classify(data, thr, phi):
    ret = (data * np.exp(-1j * phi)).real > thr
    ret.dtype = np.int8
    return ret
