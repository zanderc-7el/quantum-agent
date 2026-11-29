# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.Frame import asyncMeasurement,MeasClassGenerator,ExperimentGenerator
from Meas.SetClass import IQcali_set,gateMap_set
from Meas.GetClass import SAget



__all__=[
    'IQcali_Meas','Experiment',
    'IQcali_Meas_gateMap','Experiment_gateMap'
]

IQcali_Meas = MeasClassGenerator(IQcali_set,SAget,parent=asyncMeasurement)
Experiment = ExperimentGenerator(IQcali_Meas)

IQcali_Meas_gateMap = MeasClassGenerator(gateMap_set,SAget,parent=asyncMeasurement)
Experiment_gateMap = ExperimentGenerator(IQcali_Meas_gateMap)