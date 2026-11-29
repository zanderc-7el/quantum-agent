# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from progressbar import ProgressBar as cmdProgressBar

from QOS.Exceptions import QOSException
from QOS.Tools.ui.progressbar import ProgressBar as jupyterProgressBar


class NoneBar(object):

    def next(self):
        pass

    def __enter__(self, *arg):
        return self

    def __exit__(self, *arg):
        pass


def MeasProgressBar(max_value=100, description='name', hiden=False, mode='default'):
    max_value = int(max_value)
    if mode in ['jupyter', 'default']:
        bar = jupyterProgressBar(
            max=max_value, description=description, hiden=hiden)
    elif mode in ['cmd']:
        bar = cmdProgressBar(max_value=max_value)(range(max_value))
    elif mode in ['NoneBar']:
        bar = NoneBar()
    else:
        raise QOSException(f"ProgressBar not support '{mode}' mode")
    return bar
