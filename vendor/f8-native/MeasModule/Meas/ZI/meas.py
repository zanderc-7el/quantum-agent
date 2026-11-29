# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2023/05/22

from QOS.Frame import asyncMeasurement,MeasClassGenerator,ExperimentGenerator

from Meas.SetClass import gateMap_set_ZI
from Meas.GetClass import IQ_get

__all__=[
    'gateMap_Meas','Experiment'
]


gateMap_Meas = MeasClassGenerator(gateMap_set_ZI,IQ_get,parent=asyncMeasurement)
Experiment = ExperimentGenerator(gateMap_Meas)
