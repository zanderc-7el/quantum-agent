# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import importlib
import logging
from pathlib import Path

from QOS._config import config

log = logging.getLogger(__name__)


def find_location(name):
    for path in config.get('drivers', []):
        p = Path(path) / (name + '.py')
        if p.exists() and p.is_file():
            return p
        p = Path(path) / name
        if p.exists() and p.is_dir():
            return p
    return None


def loadDriver(name, *arg, **kw):
    mod_name = f'QOS.Driver.drivers.{name}'

    try:
        location = find_location(name)
        if location is None:
            mod = importlib.import_module(mod_name)
        else:
            spec = importlib.util.spec_from_file_location(mod_name, location)
            mod = importlib.util.module_from_spec(spec)
        return getattr(mod, 'Driver')
    except Exception as e:
        print(e)
        return None
