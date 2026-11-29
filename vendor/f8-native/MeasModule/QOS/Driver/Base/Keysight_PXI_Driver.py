# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from .KeysightSD1_API import keysightSD1

import re
import logging
log = logging.getLogger(__name__)
# log.addHandler(logging.NullHandler())

from .BaseDriver import BaseDriver
from .quant import QReal, QInteger, QString, QOption, QBool, QVector, QList, newcfg

class Keysight_PXI_Driver(BaseDriver):

    __log__=log
    
    support_models = []

    CHs=[1,2,3,4]

    quants = []

    def __repr__(self):
        return 'Keysight_PXI_Driver(addr=%s,model=%s)' % (self.addr,self.model)

    def performOpen(self):
        #SD_AIN/SD_AOU module
        dict_parse=self._parse_addr(self.addr)
        CHASSIS=dict_parse.get('CHASSIS') #default 1
        SLOT=dict_parse.get('SLOT')

        self.CHASSIS = CHASSIS
        self.SLOT = SLOT
        # from logging import FileHandler
        # from pathlib import Path

        # self.__log__ = logging.getLogger(f"C{CHASSIS}S{SLOT}")
        # fh = FileHandler(Path.home() / f"C{CHASSIS}S{SLOT}.log")
        # self.__log__.addHandler(fh)
        # fh.setLevel(logging.DEBUG)
        # self.__log__.setLevel(logging.DEBUG)
        # logging.Formatter()

        SD_M = keysightSD1.SD_Module()
        self.log.debug('SD_M = keysightSD1.SD_Module()')
        self.model = SD_M.getProductNameBySlot(CHASSIS,SLOT)
        self.log.debug(f'model = SD_M.getProductNameBySlot({CHASSIS},{SLOT})')
        if self.model in ['M3102A']:
            self.handle = keysightSD1.SD_AIN()
            self.log.debug(f'handle_C{self.CHASSIS}S{self.SLOT} = keysightSD1.SD_AIN()')
        elif self.model in ['M3202A']:
            self.handle = keysightSD1.SD_AOU()
            self.log.debug(f'handle_C{self.CHASSIS}S{self.SLOT} = keysightSD1.SD_AOU()')
        else:
            raise Exception(f"Model '{self.model}' not support by this Driver!")
        moduleID = self.handle.openWithSlot(self.model, CHASSIS, SLOT)
        self.log.debug(f'moduleID = handle_C{self.CHASSIS}S{self.SLOT}.openWithSlot("{self.model}", {CHASSIS}, {SLOT})')
        if moduleID < 0:
        	print("Module open error:", moduleID)

    def _parse_addr(self,addr):
        re_addr = re.compile(
            r'^(PXI)[0-9]?::CHASSIS([0-9]*)::SLOT([0-9]*)::INDEX([0-9]*)::INSTR$')
        m = re_addr.search(addr)
        if m is None:
            raise Exception('Address error!')
        CHASSIS = int(m.group(2))
        SLOT = int(m.group(3))
        return dict(CHASSIS=CHASSIS,SLOT=SLOT)

    def performClose(self):
        """Perform the close instrument connection operation"""
        # refer labber driver keysight_pxi_awg.py
        # do not check for error if close was called with an error
        try:
            self.handle.close()
            self.log.debug(f'handle_C{self.CHASSIS}S{self.SLOT}.close()')
        except Exception:
            # never return error here
            pass