# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/29

import numpy as np
from .fitclass import FitClass
from . import function, plotscript

__all__ = [
    'T1', 'T1ef', 'Rabi', 'Rabief', 'Ramsey', 'Ramseyef','Ramsey1', 'Ramsey_withBeat', 'SpinEcho', 'RB','lorentz','lorentzComplex'
]

def lorentz(data, fixed=None, p0=None):
    fit = FitClass(data, function.lorentz, fixed=fixed, p0=p0)
    fit._plotscript = plotscript.lorentz
    return fit

def lorentzComplex(data, fixed=None, p0=None):
    fit = FitClass(data, function.lorentzComplex, fixed=fixed, p0=p0)
    fit._plotscript = plotscript.lorentzComplex
    return fit

def T1(data, fixed=None, p0=None):
    fit = FitClass(data, function._T1, fixed=fixed, p0=p0)
    fit._plotscript = plotscript.T1
    return fit

def T1ef(data, fixed=None, p0=None):
    fit = FitClass(data, function._T1ef, fixed=fixed, p0=p0)
    fit._plotscript = plotscript.T1ef
    return fit

def Rabi(data, fixed=None, p0=None):
    fit = FitClass(data, function._Rabi, fixed=fixed, p0=p0)
    fit.params['pplen'] = np.abs(0.5/fit.params['Omega'])
    fit.error['pplen'] = None
    fit._plotscript = plotscript.Rabi
    return fit

def Rabief(data, fixed=None, p0=None):
    fit = FitClass(data, function._Rabief, fixed=fixed, p0=p0)
    fit.params['pplen'] = np.abs(0.5/fit.params['Omega'])
    fit.error['pplen'] = None
    fit._plotscript = plotscript.Rabi
    return fit

def Ramsey(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramsey, fixed=fixed, p0=p0)
    fit.params['Tphi'] = abs(fit.params['Tphi'])
    fit.params['T2star'] = 1/(0.5/fit.params['T1'] + 1/fit.params['Tphi'])
    fit.error['T2star'] = None
    fit._plotscript = plotscript.Ramsey
    return fit

def Ramseyef(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramseyef, fixed=fixed, p0=p0)
    fit.params['Tphif'] = abs(fit.params['Tphif'])
    fit.params['T2starf'] = 1/(0.5/fit.params['T1f'] + 1/fit.params['Tphif'])
    fit.error['T2starf'] = None
    fit._plotscript = plotscript.Ramseyef
    return fit

def Ramsey1(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramsey1, fixed=fixed, p0=p0)
    fit.params['Tphi1'] = abs(fit.params['Tphi1'])
    fit.params['Tphi2'] = abs(fit.params['Tphi2'])
    fit.params['T2star'] = 1/(0.5/fit.params['T1'] + 1/fit.params['Tphi1'])
    fit.error['T2star'] = None
    fit._plotscript = plotscript.Ramsey1
    return fit


def ExpRamsey(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramsey, fixed=fixed, p0=p0)
    fit.params['T2'] = abs(fit.params['T2'])
    fit._plotscript = plotscript.ExpRamsey
    return fit


def Ramsey_withBeat(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramsey_withBeat, fixed=fixed, p0=p0)
    fit.params['Tphi'] = abs(fit.params['Tphi'])
    fit.params['T2star'] = 1/(0.5/fit.params['T1'] + 1/fit.params['Tphi'])
    fit.error['T2star'] = None
    fit._plotscript = plotscript.Ramsey_withBeat
    return fit


def SpinEcho(data, fixed=None, p0=None):
    fit = FitClass(data, function._Ramsey, fixed=fixed, p0=p0)
    fit.params['Tphi'] = abs(fit.params['Tphi'])
    fit.params['T2E'] = 1/(0.5/fit.params['T1'] + 1/fit.params['Tphi'])
    fit.error['T2E'] = None
    fit._plotscript = plotscript.SpinEcho
    return fit


def RB(data, fixed=None, p0=None, d=2):
    '''d: d-dimensional system, for the Clifford group, d=2'''
    fit = FitClass(data, function._RB, fixed=fixed, p0=p0)
    p, p_e = fit.params['p'], fit.error['p']
    fit.params['Fidelity'] = 1-(1-p)*(d-1)/d
    fit.error['Fidelity'] = p_e*(1-d)/d
    fit._plotscript = plotscript.RB
    return fit


def rbleakage(data, fixed=None, p0=None):
    fit = FitClass(data, function._rbleakage, fixed=fixed, p0=p0)
    fit._plotscript = plotscript.rbleakage
    return fit
