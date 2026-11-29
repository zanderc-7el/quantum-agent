# Author: feihoo87  <xuhk@baqis.ac.cn>  2021/01/01

import os
import platform
from pathlib import Path

import yaml

CONFIG_DIRNAME = 'QuLab'
CONFIG_FILENAME = 'config.yml'
CONFIG_DRIVERDIRNAME = 'drivers'


def load_config(path):
    return yaml.load(path.read_text(), Loader=yaml.FullLoader)


def config_dir():
    if platform.system() in ['Darwin', 'Linux']:
        home = os.getenv('HOME')
    elif platform.system() == 'Windows':
        home = os.getenv('ProgramData')
    else:
        home = Path.home()
    return Path(home) / CONFIG_DIRNAME


def config_file():
    return config_dir() / CONFIG_FILENAME


def default_config():
    return {
        'ip': '127.0.0.1',
        'ipv6': '::1',
        'db': {
            'mongodb': {
                'host' : 'localhost',
                'port' : 27017,
                'db' : 'lab',
            },
            'redis': {
                'host' : 'localhost',
            },
        },
        'log': {
            'level': 'info',
            'server': 'tcp://127.0.0.1:16872',
            'channel': 'qulab:log'
        },
        'drivers': [str(config_dir() / CONFIG_DRIVERDIRNAME)],
        'storage': {
            'backend': 'file',
            'data_path': str(Path.home() / 'QuLabData'),
        }
    }  # yapf : disable


def create_config_file(config=None):
    if config is None:
        config = default_config()
    config_dir().mkdir(parents=True, exist_ok=True)
    config_file().write_text(yaml.dump(config))


# Platform workers explicitly provide storage and instrument routing.
config = default_config()
