# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .. import ADC2Func_Generator


__all__ = [
    'S21','S21_Flux','S21_probCarryScale','S21_drivFreq','S21_Power',
    'Spectrum','Spectrum2D','Spectrum2D_Z',
    'PowerRabi','Rabi','T1',
    'Ramsey','Echo',
    'DRAG_1','DRAG_2',
]+[
    f'CPMG_{i}' for i in [1,2,3,4,5,6,7,8,9,10,20,30,40,50]
]+[
    f'CP_{i}' for i in [1,2,3,4,5,6,7,8,9,10,20,30,40,50]
]+[
    f'UDD_{i}' for i in [1,2,3,4,5,6,7,8,9,10,20,30,40,50]
]

S21 = ADC2Func_Generator('probLoFreq',name='S21',description='')
S21_Flux = ADC2Func_Generator('Flux','probLoFreq',name='S21_Flux',description='')
S21_probCarryScale = ADC2Func_Generator('probCarryScale','probLoFreq',name='S21_probCarryScale',description='')
S21_drivFreq = ADC2Func_Generator('drivFreq','probLoFreq',name='S21_drivFreq',description='')
S21_Power = ADC2Func_Generator('probLoPower','probLoFreq',name='S21_Power',description='')

Spectrum = ADC2Func_Generator('drivFreq',name='Spectrum',description='')
Spectrum2D = ADC2Func_Generator('Flux','drivFreq',name='Spectrum2D',description='')
Spectrum2D_Z=ADC2Func_Generator('Z_Flux','drivFreq',name='Spectrum2D',description='')
PowerRabi = ADC2Func_Generator('piAmp',name='PowerRabi',description='')
Rabi = ADC2Func_Generator('piLen',name='Rabi',description='')
T1 = ADC2Func_Generator('Time',name='T1',description='')

Ramsey = ADC2Func_Generator('Time',name='Ramsey',description='')
Echo = ADC2Func_Generator('Time',name='Echo',description='')

DRAG_1 = ADC2Func_Generator('Lambda1',name='DRAG_1',description='')
DRAG_2 = ADC2Func_Generator('Lambda1',name='DRAG_2',description='')

CPMG_1 = ADC2Func_Generator('Time',name='CPMG_1',description='')
CPMG_2 = ADC2Func_Generator('Time',name='CPMG_2',description='')
CPMG_3 = ADC2Func_Generator('Time',name='CPMG_3',description='')
CPMG_4 = ADC2Func_Generator('Time',name='CPMG_4',description='')
CPMG_5 = ADC2Func_Generator('Time',name='CPMG_5',description='')
CPMG_6 = ADC2Func_Generator('Time',name='CPMG_6',description='')
CPMG_7 = ADC2Func_Generator('Time',name='CPMG_7',description='')
CPMG_8 = ADC2Func_Generator('Time',name='CPMG_8',description='')
CPMG_9 = ADC2Func_Generator('Time',name='CPMG_9',description='')
CPMG_10 = ADC2Func_Generator('Time',name='CPMG_10',description='')
CPMG_20 = ADC2Func_Generator('Time',name='CPMG_20',description='')
CPMG_30 = ADC2Func_Generator('Time',name='CPMG_30',description='')
CPMG_40 = ADC2Func_Generator('Time',name='CPMG_40',description='')
CPMG_50 = ADC2Func_Generator('Time',name='CPMG_50',description='')

CP_1 = ADC2Func_Generator('Time',name='CP_1',description='')
CP_2 = ADC2Func_Generator('Time',name='CP_2',description='')
CP_3 = ADC2Func_Generator('Time',name='CP_3',description='')
CP_4 = ADC2Func_Generator('Time',name='CP_4',description='')
CP_5 = ADC2Func_Generator('Time',name='CP_5',description='')
CP_6 = ADC2Func_Generator('Time',name='CP_6',description='')
CP_7 = ADC2Func_Generator('Time',name='CP_7',description='')
CP_8 = ADC2Func_Generator('Time',name='CP_8',description='')
CP_9 = ADC2Func_Generator('Time',name='CP_9',description='')
CP_10 = ADC2Func_Generator('Time',name='CP_10',description='')
CP_20 = ADC2Func_Generator('Time',name='CP_20',description='')
CP_30 = ADC2Func_Generator('Time',name='CP_30',description='')
CP_40 = ADC2Func_Generator('Time',name='CP_40',description='')
CP_50 = ADC2Func_Generator('Time',name='CP_50',description='')

UDD_1 = ADC2Func_Generator('Time',name='UDD_1',description='')
UDD_2 = ADC2Func_Generator('Time',name='UDD_2',description='')
UDD_3 = ADC2Func_Generator('Time',name='UDD_3',description='')
UDD_4 = ADC2Func_Generator('Time',name='UDD_4',description='')
UDD_5 = ADC2Func_Generator('Time',name='UDD_5',description='')
UDD_6 = ADC2Func_Generator('Time',name='UDD_6',description='')
UDD_7 = ADC2Func_Generator('Time',name='UDD_7',description='')
UDD_8 = ADC2Func_Generator('Time',name='UDD_8',description='')
UDD_9 = ADC2Func_Generator('Time',name='UDD_9',description='')
UDD_10 = ADC2Func_Generator('Time',name='UDD_10',description='')
UDD_20 = ADC2Func_Generator('Time',name='UDD_20',description='')
UDD_30 = ADC2Func_Generator('Time',name='UDD_30',description='')
UDD_40 = ADC2Func_Generator('Time',name='UDD_40',description='')
UDD_50 = ADC2Func_Generator('Time',name='UDD_50',description='')
