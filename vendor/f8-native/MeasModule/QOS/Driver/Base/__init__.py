from .BaseDriver import BaseDriver, visaDriver
from .quant import (Variable, Quantity, QReal, QInteger, QBool,
                QString, QOption, QVector, QList)

from .wxDriver import wxDriver
from .SerialDriver import SerialDriver

def __getattr__(name):
    # The fixed Ceyear station does not use Keysight's separate native SDK.
    if name == 'Keysight_PXI_Driver':
        from .Keysight_PXI_Driver import Keysight_PXI_Driver
        globals()[name] = Keysight_PXI_Driver
        return Keysight_PXI_Driver
    raise AttributeError(name)
