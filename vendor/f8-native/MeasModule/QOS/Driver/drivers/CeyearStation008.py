from .CeyearStationBase import Driver as StationBase
import itertools
import logging
log = logging.getLogger(__name__)


class Driver(StationBase):

    __log__ = log
    support_models = []

    # (board,chann) 板卡编号和通道编号组成的元组
    LF_boards = [3, 5, 7, 8, 10, 12]
    RF_boards = [0, 1, 2, 4, 6, 9, 11, 13, 15]
    LO_boards = []
    OSC_boards = [14]
    CHs = list(itertools.product(LF_boards, (0, 1, 2, 3))) \
        + list(itertools.product(RF_boards, (0, 1))) \
        + list(itertools.product(OSC_boards, (0, 1)))
