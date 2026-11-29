# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2023/05/22

from QOS.Frame import asyncMeasurement,MeasClassGenerator,ExperimentGenerator

from Meas.SetClass import gateMap_set_NS,gateMap_set_NSsys
from Meas.GetClass import IQ_get

__all__=[
    'gateMap_Meas','Experiment','gateMap_Meas2','Experiment2'
]


gateMap_Meas = MeasClassGenerator(gateMap_set_NS,IQ_get,parent=asyncMeasurement)
Experiment = ExperimentGenerator(gateMap_Meas)

gateMap_Meas2 = MeasClassGenerator(gateMap_set_NSsys,IQ_get,parent=asyncMeasurement)
Experiment2 = ExperimentGenerator(gateMap_Meas2)
