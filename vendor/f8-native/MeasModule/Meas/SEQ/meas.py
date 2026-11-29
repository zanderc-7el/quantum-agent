# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.Frame import asyncMeasurement,seqMeasurement,MeasClassGenerator,ExperimentGenerator
from Meas.SetClass import SEQ_normal_set,SEQ_gateMap_set
from Meas.GetClass import SEQ_IQ_get,ADC2get

__all__=[
    'SEQ_normal_Meas','SEQ_gateMap_Meas2',
    'Experiment','Experiment2',
    'ExperimentRef'
]


SEQ_normal_Meas = MeasClassGenerator(SEQ_normal_set,SEQ_IQ_get,parent=asyncMeasurement)
Experiment = ExperimentGenerator(SEQ_normal_Meas)

SEQ_gateMap_Meas2 = MeasClassGenerator(SEQ_gateMap_set,SEQ_IQ_get,parent=seqMeasurement)
Experiment2 = ExperimentGenerator(SEQ_gateMap_Meas2)

SEQ_normalRef_Meas = MeasClassGenerator(SEQ_normal_set,ADC2get,parent=asyncMeasurement)
ExperimentRef = ExperimentGenerator(SEQ_normalRef_Meas)
