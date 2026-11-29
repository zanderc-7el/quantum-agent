from QOS.Chip.utils import cfgload, cfgsave, cfgContext
from QOS.Register import ConsManager, constrain_init, constrain_meas, check_missing_keys

from .ini import ini_dict


def set_measQ(measQ, cfg_file=None):
    if cfg_file is None:
        cfg_file = ini_dict['cfg_file']
    with cfgContext(cfg_file, constrain_init) as config:
        config['Chip']['current_Qubit'] = measQ
        PROB = config[measQ]['inst']['ADC_PROB']
        config['ADC_Meas']['current_PROB'] = PROB

        if measQ not in config['Chip']['All_Qubits']:
            config['Chip']['All_Qubits'] = [measQ]

        if PROB not in config['ADC_Meas']['All_PROBs']:
            config['ADC_Meas']['All_PROBs'] = [PROB]

        if measQ not in config['ADC_Meas'][PROB]['Multi_Readout']['Qubits']:
            config['ADC_Meas'][PROB]['Multi_Readout']['Qubits'] = [measQ]

        if measQ not in config['Chip']['crossTalk_Qubits']:
            config['Chip']['crossTalk_Qubits'] = [measQ]
    return config


def add_file(key, file, filedict_file=None):
    if filedict_file is None:
        filedict_file = ini_dict['filedict_file']
    with cfgContext(filedict_file) as filedict:
        ks = key.split('.')
        assert len(ks) == 3, f'key must be 3-level'

        if ks[0] not in filedict:
            filedict[ks[0]] = {}

        if ks[1] not in filedict[ks[0]]:
            filedict[ks[0]][ks[1]] = {}

        lst = filedict[ks[0]][ks[1]].get(ks[2], [])
        lst.append(file)
        filedict[ks[0]][ks[1]][ks[2]] = lst


def update_default(defalut, params=None):
    if isinstance(defalut, dict):
        params = dict() if params is None else params
        defalut.update(**params)
    elif isinstance(defalut, list):
        params = list() if params is None else params
        defalut.extend(params)
    else:
        raise TypeError('type error!')
    return defalut
