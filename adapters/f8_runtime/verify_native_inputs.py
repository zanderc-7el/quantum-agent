"""Offline smoke test; run this file with the intended 3.12 F8 interpreter."""
from pathlib import Path
import shutil
import sys
import tempfile


def main():
    root = Path(__file__).resolve().parents[2]
    base = root / 'vendor/f8-native'

    def offline_audit(event, args):
        # asyncio on Windows creates a loopback socketpair; no hardware or
        # persistent service connection is needed to construct these scans.
        if event in ('socket.connect', 'socket.bind'):
            host, port = args[1][:2]
            if host not in ('127.0.0.1', '::1') or port not in (0,) and port < 49152:
                raise RuntimeError('Offline probe blocked ' + event)
        if event in ('socket.getaddrinfo', 'subprocess.Popen'):
            raise RuntimeError('Offline probe blocked ' + event)

    sys.addaudithook(offline_audit)
    sys.path[:0] = [str(base / 'MeasModule'), str(base / 'meas')]
    import numpy as np
    from QOS._config import config
    config['drivers'] = []
    from QOS.WorkSpace import start
    from QOS.Chip.utils import cfgContext
    from QOS.Gate.GateEditor_cache import GateEditor
    from QOS.Gate.utils.compiler_utils import aliasMap_decompos
    from QOS.Driver.drivers import CeyearStation008
    from meas.executor.cy import ADC_Executor, Repeat_Executor
    import AWG1652AM, Ceyear_AWG5000, Ceyear_OSC
    import meas.experiment as experiment
    from meas.ini import set_ini
    for name in ('QOS', 'Meas', 'meas', 'QOS.Driver.drivers.CeyearStation008',
                 'AWG1652AM', 'Ceyear_AWG5000', 'Ceyear_OSC'):
        if not Path(sys.modules[name].__file__).resolve().is_relative_to(base):
            raise ValueError('Native module loaded outside the platform: ' + name)
    with tempfile.TemporaryDirectory(prefix='qcal-f8-scans-') as tmp:
        fixture = Path(tmp) / 'F8_copy'
        shutil.copytree(root / 'adapters/f8_runtime/F8_copy', fixture)
        set_ini(cfg_file=str(fixture / 'config_TGQ-TEST-F8'),
                filedict_file=str(fixture / 'filedict_TGQ-TEST-F8_Agent'))
        for qubit in ('Q11', 'Q18'):
            scans = [experiment.S21.S21_dds(qubit, 4e6, 81),
                     experiment.S21.S21_dds_Power(qubit, 4e6, 81, np.array([.1, .3, .5])),
                     experiment.Rabi.PowerRabi(qubit, np.linspace(0, .5, 16))]
            expected = [{'probFreq': 81}, {'Power': 3, 'probFreq': 81}, {'Scale': 16}]
            for scan, axes in zip(scans, expected):
                actual = {key: len(values) for key, values in scan['sweep_setting'].items()}
                if actual != axes:
                    raise ValueError('Unexpected native scan axes: ' + repr(actual))
                print(qubit, scan['sweep_config']['name'], actual)


if __name__ == '__main__':
    main()
