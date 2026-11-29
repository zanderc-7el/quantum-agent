# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/29


import numpy as np
import matplotlib.pyplot as plt

def lorentz(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel('frequency (Ghz)')
    ax.set_ylabel('Ampitude')
    ax.set_title('spectrum')
    plt.text(0.95, 0.95, '$gamma\ =\ %.1f(%.2f)\ \mu$s' % (fit.params['gamma'], fit.error['gamma']),
             horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def lorentzComplex(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel('frequency (Ghz)')
    ax.set_ylabel('Ampitude')
    ax.set_title('spectrum')
    plt.text(0.95, 0.95, '$gamma\ =\ %.1f(%.2f)\ \mu$s' % (fit.params['gamma'], fit.error['gamma']),
             horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def T1(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Energy Relaxation')
    plt.text(0.95, 0.95, '$T_1\ =\ %.1f(%.2f)\ \mu$s' % (fit.params['T1'], fit.error['T1']),
             horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def T1ef(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Energy Relaxation')
    plt.text(0.95, 0.95, '$T_1f/e\ =\ %.1f(%.2f)\ \mu$s' % (fit.params['T1f'], fit.params['T1e']),
             horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def Rabi(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Rabi')
    plt.text(0.95, 0.95, '''$T_r\ =\ %.1f\ \mu$s
                            $\Omega\ =\ %.3f$ MHz
                            $pplen\ =\ %.4f a.u.$''' % (
        fit.params['Tr'], fit.params['Omega'], fit.params['pplen']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def Rabief(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Rabief')
    plt.text(0.95, 0.95, '''$T_r\ =\ %.1f\ \mu$s
                            $\Omega\ =\ %.3f$ MHz
                            $pplen\ =\ %.4f a.u.$''' % (
        fit.params['Tr'], fit.params['Omega'], fit.params['pplen']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def Ramsey(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Ramsey')
    plt.text(0.95, 0.95, '''$T_{1}\ =\ %.1f\ \mu$s
                            $T_{2}^{\star}\ =\ %.1f\ \mu$s
                            $T_{\phi}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz''' % (
        fit.params['T1'], fit.params['T2star'], fit.params['Tphi'], fit.error['Tphi'], fit.params['Delta']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def Ramseyef(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Ramsey')
    plt.text(0.95, 0.95, '''$T_{1}\ =\ %.1f\ \mu$s
                            $T_{2}^{\star}\ =\ %.1f\ \mu$s
                            $T_{\phi}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz''' % (
        fit.params['T1f'], fit.params['T2starf'], fit.params['Tphif'], fit.error['Tphif'], fit.params['Delta']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def Ramsey1(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Ramsey')
    plt.text(0.95, 0.95, '''$T_{1}\ =\ %.1f\ \mu$s
                            $T_{2}^{\star}\ =\ %.1f\ \mu$s
                            $T_{\phi1}\ =\ %.1f(%.2f)\ \mu$s
                            $T_{\phi2}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz''' % (
        fit.params['T1'], fit.params['T2star'], fit.params['Tphi1'], fit.error['Tphi1'],fit.params['Tphi2'], fit.error['Tphi2'], fit.params['Delta']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)

def ExpRamsey(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('ExpRamsey')
    plt.text(0.95, 0.95, '''$T_{2}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz''' % (
        fit.params['T2'], fit.error['T2'], fit.params['Delta']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def Ramsey_withBeat(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('Ramsey_withBeat')
    plt.text(0.95, 0.95, '''$T_{1}\ =\ %.1f\ \mu$s
                            $T_{2}^{\star}\ =\ %.1f\ \mu$s
                            $T_{\phi}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz
                            $\Delta_2\ =\ %.4f$ MHz''' % (
        fit.params['T1'], fit.params['T2star'], fit.params['Tphi'], fit.error['Tphi'], fit.params['Delta'], fit.params['Delta2']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def SpinEcho(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Time ($\mu$s)')
    ax.set_ylabel('Ampitude')
    ax.set_title('SpinEcho')
    plt.text(0.95, 0.95, '''$T_{1}\ =\ %.1f\ \mu$s
                            $T_{2E}\ =\ %.1f\ \mu$s
                            $T_{\phi}\ =\ %.1f(%.2f)\ \mu$s
                            $\Delta\ =\ %.4f$ MHz''' % (
        fit.params['T1'], fit.params['T2E'], fit.params['Tphi'], fit.error['Tphi'], fit.params['Delta']),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def RB(fit, ax=None):
    ax = plt.gca() if ax is None else ax
    ax.set_xlabel(r'Gate Number')
    ax.set_ylabel('Ampitude')
    ax.set_title('Randomized Benchmarking')
    plt.text(0.95, 0.95, '''$p\ =\ %.6f(%.7f)$
                            $F_{clif}\ =\ %.6f$
                            $F_{lq}\ =\ %.6f$''' % (
        fit.params['p'], fit.error['p'], fit.params['Fidelity'], (1-(1-fit.params['Fidelity'])/2.2083)),
        horizontalalignment='right', verticalalignment='top', transform=ax.transAxes)


def rbleakage(fit, ax=None):
    ax = plt.gca() if ax is None else ax

    plt.title('Leakage Benchmarking')
    plt.xlabel('Num of Cliffords')
    plt.ylabel(r'Population of $\|2\rangle$')
    plt.text(0.95, 0.05, r'''$\gamma_{\uparrow}$ = %.2e
                             $\gamma_{\downarrow}$ = %.2e
                             $p_{0}$ = %.2e''' % (
        fit.params['gamma_up'], fit.params['gamma_down'], fit.params['p0']),
        horizontalalignment='right', verticalalignment='bottom', transform=ax.transAxes)
