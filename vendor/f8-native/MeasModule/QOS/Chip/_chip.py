# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import functools

from QOS.WorkSpace import QOS_WORKSPACE


class Qubit(object):

    def __init__(self, name, chip=None):
        self.name = name
        self.chip = chip

    def __getattr__(self, attr):
        from Meas import ADC2
        if attr in ['config']:
            return self.chip.config[self.name]
        elif hasattr(ADC2.func, attr):
            return functools.partial(getattr(ADC2.func, attr),
                                     qubit=self.name, config=self.chip.config, UManager=self.chip.um)
        else:
            raise Exception()


class Chip(object):

    def __init__(self, config=None, UManager=None):
        self.config = config if config is not None else QOS_WORKSPACE['root']['config']
        self.um = UManager if UManager is not None else QOS_WORKSPACE['um']

    def __getattr__(self, attr):
        if attr in self.config['Chip']['All_Qubits']:
            return Qubit(attr, self)
        elif attr in self.config.keys():
            return self.config[attr]
        else:
            raise Exception()
