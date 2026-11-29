import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default

def Cphase(Q1, Q2, ampList2, phiList=[0, 90], during=45e-9, measType='type1', CZ_shape='CZ', tags=None, setting=None, constrains=None):
    #默认是给第二个比特Z脉冲
    name = 'Cphase'
    if measType in ['type1','type2','type3']:
        measQ = Q2
    elif measType in ['type4','type5','type6','type7']:
        measQ = Q1
    else:
        raise ValueError("measType: ['type1','type2','type3','type4','type5','type6','type7']")

    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,
        'CZ_shape':CZ_shape,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type3','type5']:
        sweep_config = {
            'name': 'Cphase',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'Phase': phiList,
        }
    else:
        sweep_config = {
            'name': 'Cphase',
            'amp2': f'cfg.{Q2}.gate.CZ.amp',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'amp2': ampList2,
            'Phase': phiList,
        }

    def func(phi, during, amp2, measType, CZ_shape='Zpulse', width=5.2e-8):  
        if CZ_shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=CZ_shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            }, 
            'type3': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: [    ':1:',           ':2:',  cz,                      ':3:', ],
            },
            'type5': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: [    ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
            },
            'type6': {
                setting['firstQubit']:  [     ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90', 'Blank_20e-9'],
                setting['secondQubit']: ['X', ':1:',           ':2:',  cz,                ':3:', ],
            },
            'type7': {
                setting['firstQubit']:  [     ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90', 'Blank_20e-9'],
                setting['secondQubit']: ['I', ':1:',           ':2:',  cz,                ':3:', ],
            }
            }

        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (('st.phi', f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.amp', 'st.measType', 'st.CZ_shape', f'cfg.{Q2}.gate.CZ.width'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase2(Q1, Q2, ampList2, phiList=[0, 90], during=45e-9, measType='type1', CZ_shape='CZ', tags=None, setting=None, constrains=None):
    #默认是给第二个比特Z脉冲
    name = 'Cphase'
    if measType in ['type1','type2','type3']:
        measQ = Q2
    elif measType in ['type4','type5','type6','type7']:
        measQ = Q1
    else:
        raise ValueError("measType: ['type1','type2','type3','type4','type5','type6','type7']")

    config = set_measQ(measQ)
    width = during + 2e-9

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during
    config[Q2]['gate']['CZ']['width'] = width


    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,
        'CZ_shape':CZ_shape,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type3','type5']:
        sweep_config = {
            'name': 'Cphase',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'Phase': phiList,
        }
    else:
        sweep_config = {
            'name': 'Cphase',
            'amp2': f'cfg.{Q2}.gate.CZ.theta_f',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'amp2': ampList2,
            'Phase': phiList,
        }

    def func(phi, during, amp2, measType, CZ_shape='Zpulse', width=width):  
        if CZ_shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=CZ_shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', f'U_{phi}_90'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', f'U_{phi}_90'],
            }, 
            'type3': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: [    ':1:',           ':2:',  cz,                      ':3:', ],
            },
            'type5': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: [    ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
            },
            'type6': {
                setting['firstQubit']:  [     ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: ['X', ':1:',           ':2:',  cz,                ':3:', ],
            },
            'type7': {
                setting['firstQubit']:  [     ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', f'U_{phi}_90'],
                setting['secondQubit']: ['I', ':1:',           ':2:',  cz,                ':3:', ],
            }
            }

        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (('st.phi', f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.theta_f', 'st.measType', 'st.CZ_shape', f'cfg.{Q2}.gate.CZ.width'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase_leakage2(Q1, Q2, ampList2=[0,0.1576], amp = 0.1576, during=45e-9, duringList=[0,45e-9], measType='type1', CZ_shape='CZ', tags=None, setting=None, constrains=None):
    #默认是给第二个比特Z脉冲
    name = 'Cphase_leakage2'
    measQ = Q2
    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during
    config[Q2]['gate']['CZ']['theta_f'] = amp

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,
        'CZ_shape':CZ_shape,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type1','type2']:
        sweep_config = {
            'name': 'Cphase_leakage',
            'amp2': f'cfg.{Q2}.gate.CZ.theta_f',
        }
        sweep_setting = {
            'amp2': ampList2,
        }
    elif measType in ['type3','type4']:
        sweep_config = {
            'name': 'Cphase_leakage',
            'during': f'cfg.{Q2}.gate.CZ.during',
        }
        sweep_setting = {
            'during': duringList,
        }

    def func(during, amp2, measType, CZ_shape='Zpulse'):  
        if CZ_shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=CZ_shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',':2:'],
                setting['secondQubit']: ['X', ':1:',  cz, ':2:'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',':2:'],
                setting['secondQubit']: ['I', ':1:',  cz, ':2:'],
            },
            'type3': {
                setting['firstQubit']: ['X', ':1:',':2:'],
                setting['secondQubit']: ['X', ':1:',  cz, ':2:'],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:',':2:'],
                setting['secondQubit']: ['I', ':1:',  cz, ':2:'],
            },

            }
        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (( f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.theta_f', 'st.measType', 'st.CZ_shape'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def ZZCoupling(Q1, Q2, ampList1, amp2=0, phiList=[0, 90], during_time=45e-9, measType='type1', tags=None, setting=None, constrains=None):
    name = 'ZZCoupling'
    measQ = Q2

    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['amp2'] = amp2
    config[Q2]['gate']['CZ']['during'] = during_time

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'ZZCoupling',
        'amp1': f'cfg.{Q2}.gate.CZ.amp1',
        'Phase': 'st.phi',
    }

    sweep_setting = {
        'amp1': ampList1,
        'Phase': phiList,
    }

    def func(phi, during, amp1, amp2, measType):  

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',           ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp1}', 'Blank_2e-9', ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp2}', 'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',           ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp1}', 'Blank_2e-9', ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp2}', 'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            }}

        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (('st.phi', f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.amp1', f'cfg.{Q2}.gate.CZ.amp2', 'st.measType'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    
    return experiment

def ZZCross(Q1, Q2, ampList1, ampList2, during_time=100e-9, tags=None, setting=None, constrains=None):  
    name = 'ZZCross'

    measQ = Q2
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'during': during_time,
        'amp1': 0,
        'amp2': 0,
    }

    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'ZZCross',
        'amp1': 'st.amp1',
        'amp2': 'st.amp2',
    }

    sweep_setting = {
        'amp1': ampList1,
        'amp2': ampList2,
    }

    def func(amp1, amp2):
        gateMap = {
            Q1: [          ':1:', 'Blank_2e-9', f'Zpulse_{during_time}_{amp1}', 'Blank_2e-9', ':2:', ],
            Q2: ['U_0_90', ':1:', 'Blank_2e-9', f'Zpulse_{during_time}_{amp2}', 'Blank_2e-9', ':2:', f'U_0_90', 'Blank_20e-9'],
        }
        return gateMap

    cons = (('st.amp1', 'st.amp2'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase_during(Q1, Q2, amp1, amp2, phiList=[0, 90], duringList=np.linspace(30,150,121)*1e-9, measType='type1', tags=None, setting=None, constrains=None):
    name = 'Cphase_during'
    if measType in ['type1','type2','type3']:
        measQ = Q2
    elif measType in ['type4','type5']:
        measQ = Q1
    else:
        raise ValueError("measType: ['type1','type2','type3','type4','type5']")

    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['amp1'] = amp1
    config[Q2]['gate']['CZ']['amp2'] = amp2

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type3','type5']:
        sweep_config = {
            'name': 'Cphase_during',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'Phase': phiList,
        }
    else:
        sweep_config = {
            'name': 'Cphase_during',
            'During': f'cfg.{Q2}.gate.CZ.during',
            'Phase': 'st.phi',
        }

        sweep_setting = {
            'During': duringList,
            'Phase': phiList,
        }

    def func(phi, during, amp1, amp2, measType, shape='Zpulse'):  
        if shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',           ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp1}', 'Blank_2e-9', ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:', 'Blank_2e-9', cz,                'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',           ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp1}', 'Blank_2e-9', ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:', 'Blank_2e-9', cz,                'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            }, 
            'type3': {
                setting['firstQubit']: ['I', ':1:',           ':2:', 'Blank_2e-9', f'Blank_{during}', 'Blank_2e-9', ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:', 'Blank_2e-9', f'Blank_{during}', 'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:', 'Blank_2e-9', f'Zpulse_{during}_{amp1}', 'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
                setting['secondQubit']: [    ':1:',           ':2:', 'Blank_2e-9', cz,                'Blank_2e-9', ':3:', ],
            },
            'type5': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:', 'Blank_2e-9', f'Blank_{during}', 'Blank_2e-9', ':3:', f'U_{phi}_90', 'Blank_20e-9'],
                setting['secondQubit']: [    ':1:',           ':2:', 'Blank_2e-9', f'Blank_{during}', 'Blank_2e-9', ':3:', ],
            }}

        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (('st.phi', f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.amp1', f'cfg.{Q2}.gate.CZ.amp2', 'st.measType'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Flux_Control_Distortions(measQ, timeList, measType='type1', tags=None, setting=None, constrains=None):  
    name = 'Flux_Control_Distortions'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'measType': measType,
        'gateMap': {},
        'time': 0,
        
        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
        },
        'qst_index':0,
    }

    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'Flux_Control_Distortions',
        'time': 'st.time',
        'qst_index':'st.qst_index',
        'measType':'st.measType',
        'unit': {},
    }

    sweep_setting = {
        'time': timeList,
        'qst_index': [0,1,2],
    }

    def func(time,during,amp, qst_index, qst_map, measType):
        t = time
        # during = f'cfg.{measQ}.gate.CZ.during'
        # amp = f'cfg.{measQ}.gate.CZ.amp'
        cz=f'Zpulse_{during}_{amp}'
        ZpluseMaps = {
            'type1': {
                measQ: ['X/2', f'Blank_{t+during}', qst_map[qst_index]],
            },
            'type2': {
                measQ: ['X/2', f'{cz}', f'Blank_{t}', qst_map[qst_index]],
            }
        }
        gateMap = ZpluseMaps[measType]
        return gateMap
    
    

    cons = (('st.time', f'cfg.{measQ}.gate.CZ.during', f'cfg.{measQ}.gate.CZ.amp', 'st.qst_index', 'st.qst_map', 'st.measType'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase_qst(Q1, Q2, ampList2, during=45e-9, measType='type1', CZ_shape='CZ', tags=None, setting=None, constrains=None):
    #默认是给第二个比特Z脉冲
    name = 'Cphase_qst'
    if measType in ['type1','type2','type3']:
        measQ = Q2
    elif measType in ['type4','type5']:
        measQ = Q1
    else:
        raise ValueError("measType: ['type1','type2','type3','type4','type5']")

    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,
        'CZ_shape':CZ_shape,

        'qst_map': {
            0: 'I',
            1: 'X/2',
            2: 'Y/2',
        },

        'qst_index':0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type3','type5']:
        sweep_config = {
            'name': 'Cphase_qst',
            'qst_index':'st.qst_index',
        }

        sweep_setting = {
            'qst_index': [0,1,2]
        }
    else:
        sweep_config = {
            'name': 'Cphase_qst',
            'qst_index':'st.qst_index',
            'amp2': f'cfg.{Q2}.gate.CZ.amp',
        }

        sweep_setting = {
            'qst_index': [0,1,2],
            'amp2': ampList2,            
        }

    def func(qst_index, qst_map, during, amp2, measType, CZ_shape='Zpulse', width=5.2e-8):  
        if CZ_shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=CZ_shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', qst_map[qst_index]],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  cz,                      ':3:', qst_map[qst_index]],
            }, 
            'type3': {
                setting['firstQubit']: ['I', ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
                setting['secondQubit']: [    ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', qst_map[qst_index]],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', qst_map[qst_index]],
                setting['secondQubit']: [    ':1:',           ':2:',  cz,                      ':3:', ],
            },
            'type5': {
                setting['firstQubit']: ['I', ':1:', 'U_0_90', ':2:',  f'Blank_{width}',  ':3:', qst_map[qst_index]],
                setting['secondQubit']: [    ':1:',           ':2:',  f'Blank_{width}',  ':3:', ],
            }
            }

        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (('st.qst_index', 'st.qst_map', f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.amp', 'st.measType', 'st.CZ_shape', f'cfg.{Q2}.gate.CZ.width'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Flux_Control_Distortions2(measQ, timeList, fluxList, measType='type1', tags=None, setting=None, constrains=None):  
    name = 'Flux_Control_Distortions2'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'measType': measType,
        'gateMap': {},
        'time': 0,
        'flux': 0
    }

    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'Flux_Control_Distortions2',
        'Time': 'st.time',
        'Flux': 'st.flux',
        # 'unit': {},
    }

    sweep_setting = {
        'Time': timeList,
        'Flux': fluxList,
    }

    def func(t, flux, measType):
        cz=f'Zpulse_{t}_{flux}'
        ZpluseMaps = {
            'type1': {
                measQ: ['X/2', f'Blank_{t}','X/2'],
            },
            'type2': {
                measQ: ['X/2', f'{cz}', 'X/2'],
            }
        }
        gateMap = ZpluseMaps[measType]
        return gateMap

    cons = (('st.time', 'st.flux', 'st.measType'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase_leakage(Q1, Q2, ampList2=[0,0.1576], amp = 0.1576, during=45e-9, duringList=[0,45e-9], measType='type1', CZ_shape='CZ', tags=None, setting=None, constrains=None):
    #默认是给第二个比特Z脉冲
    name = 'Cphase_leakage'
    measQ = Q2
    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during
    config[Q2]['gate']['CZ']['amp'] = amp

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},

        'measType': measType,
        'CZ_shape':CZ_shape,

        'phi': 0,

        'firstQubit': Q1,
        'coupler': '',
        'secondQubit': Q2,
    }
    setting = update_default(setting_default, setting)

    if measType in ['type1','type2']:
        sweep_config = {
            'name': 'Cphase_leakage',
            'amp2': f'cfg.{Q2}.gate.CZ.amp',
        }
        sweep_setting = {
            'amp2': ampList2,
        }
    elif measType in ['type3','type4']:
        sweep_config = {
            'name': 'Cphase_leakage',
            'during': f'cfg.{Q2}.gate.CZ.during',
        }
        sweep_setting = {
            'during': duringList,
        }

    def func(during, amp2, measType, CZ_shape='Zpulse'):  
        if CZ_shape=='Zpulse':
            cz=f'Zpulse_{during}_{amp2}'
        else:
            cz=CZ_shape

        CZ_gateMaps = {
            'type1': {
                setting['firstQubit']: ['X', ':1:',':2:'],
                setting['secondQubit']: ['X', ':1:',  cz, ':2:'],
            },
            'type2': {
                setting['firstQubit']: ['I', ':1:',':2:'],
                setting['secondQubit']: ['I', ':1:',  cz, ':2:'],
            },
            'type3': {
                setting['firstQubit']: ['X', ':1:',':2:'],
                setting['secondQubit']: ['X', ':1:',  cz, ':2:'],
            },
            'type4': {
                setting['firstQubit']: ['I', ':1:',':2:'],
                setting['secondQubit']: ['I', ':1:',  cz, ':2:'],
            },

            }
        gateMap = CZ_gateMaps[measType]
        return gateMap

    cons = (( f'cfg.{Q2}.gate.CZ.during', f'cfg.{Q2}.gate.CZ.amp', 'st.measType', 'st.CZ_shape'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def Cphase_leakage_opt(Q1, Q2, during = 45e-9, amp = 0.15,maxsize=50, tags=None, setting=None, constrains=None, um = None):
    name = 'Cphase_leakage_opt'
    measQ = Q2
    config = set_measQ(measQ)
    chip_name=config['Chip']['name']
    currentProb=config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']
    config[Q2]['gate']['CZ']['during'] = during
    config[Q2]['gate']['CZ']['amp'] = amp
    
    setting_default={
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,
        'gateMap':{
            f'{Q1}': ['X', ':1:','CZ', ':2:'],
            f'{measQ}':['X', ':1:', 'CZ', ':2:'],
        },
        'opt_kw':{
            'start':[0.9874, 0.5664, 1.381],
            'senstive':[0.02,0.02,0.01],
            'dec':[5,5,5],
            'high':[1.1874, 0.6664,  1.581],
            'low':[0.7874, 0.1664, 0.781],
            'fluctuation':0.1,
        },

        # start: 起始点
        # senstive: list 敏感度
        # dec: list 小数位数
        # high: list 上限
        # low: list 下限
    }

    opt_config={
        'name':'Cphase_leakage_opt',
        'maxsize':maxsize,   # 最大迭代次数
        'opt_kw': setting['opt_kw'],
        'lambda1':f'cfg.{measQ}.gate.CZ.lambda1',
        'lambda2':f'cfg.{measQ}.gate.CZ.lambda2',
        'theta_f':f'cfg.{measQ}.gate.CZ.theta_f',
        'unit':{}
    }
    opt_list = ['lambda1','lambda2','theta_f']

    tags_default = [f'*{measQ}@{line}@{chip_name}']

    _cons = ((f'cfg.{measQ}.para.drivFreq', f'cfg.{measQ}.para.drivLoFreq'), (lambda v1, v2: v1-v2),
             f'cfg.{measQ}.para.drivCarryFreq')
    constrains_default = [*constrain_meas(config, 'cfg.'), _cons]

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)
    
    experiment = dict(opt_config=opt_config,
                      opt_list=opt_list,
                      name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      constrains=constrains,
                      Umanager=um,
                      wait=0.01)
    return experiment

def Z_Distortion(measQ, t_truncList, phiList=[0, 90], CZ_shape='Flux_truncated', tags=None, setting=None, constrains=None):
    name = 'Z_Distortion'
    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},
        'CZ_shape':CZ_shape,
        'phi': 0,
    }
    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'Z_Distortion',
        'trunc_time': f'cfg.{measQ}.gate.Flux_truncated.trunc_time',
        'Phase': 'st.phi',
    }

    sweep_setting = {
        'trunc_time': t_truncList,
        'Phase': phiList,
    }

    def func(phi, CZ_shape='Flux_truncated'):  
        cz=CZ_shape
        gateMap = {
                measQ: ['U_0_90', ':1:',  cz, ':2:', f'U_{phi}_90'],
            }
        return gateMap

    cons = (('st.phi', 'st.CZ_shape'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment


import QOS.Gate.wavedata as WD
from QOS.Gate.ctrlseq import CtrlSequence
from QOS.Gate.GateIndex_cache import customGate
try:
    from QOS.Tools.waveform import step
except:
    pass

def Flux_truncated(amp, during, trunc_time, buff=10e-9, delay=0, edge=5e-9, sRate=2e9, **kw):
    if isinstance(sRate, (int, float)):
        sRate_xy, sRate_z = sRate, sRate
    else:
        sRate_xy, sRate_z = sRate

    width = during+buff

    pulse = ((step(edge) <<
              (during / 2)) - (step(edge) >>
                               (during / 2))) >> (width / 2 + delay)
    
    # pulse = (0.5*(step(edge) << (during / 2)) + 
    #          0.5*(step(edge) << (during / 4)) - 0.25*(step(edge) >> (during / 4)) -
    #          0.75*(step(edge) >> (during / 2))) >> (width / 2 + delay)
    
    xy_wd = WD.Blank(width, sRate=sRate_xy)
    z_wd = WD.Wavedata.init(amp * pulse, domain=(0, width), sRate=sRate_z)
    z_wd = z_wd.setLen(width - trunc_time).appendLen(right=trunc_time)
    cSeq = CtrlSequence(xy_wd, z_wd)
    return cSeq


customGate('Flux_truncated', Flux_truncated)


def Z_Distortion_2(measQ, t_truncList, phiList=[0, 90], CZ_shape='Flux_truncated', tags=None, setting=None, constrains=None):
    name = 'Z_Distortion_2'
    config = set_measQ(measQ)

    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {},
        'CZ_shape':CZ_shape,
        'phi': 0,
        'trunc_time': 0,
    }
    setting = update_default(setting_default, setting)

    sweep_config = {
        'name': 'Z_Distortion_2',
        'trunc_time': 'st.trunc_time',
        'Phase': 'st.phi',
    }

    sweep_setting = {
        'trunc_time': t_truncList,
        'Phase': phiList,
    }

    def func(phi, width, CZ_shape='Flux_truncated'):  
        cz=CZ_shape
        gateMap = {
                measQ: ['U_0_90', ':1:',  cz, ':2:', f'Blank_{width}',f'U_{phi}_90'],
            }
        return gateMap

    cons = (('st.phi', 'st.trunc_time', 'st.CZ_shape'), func, 'st.gateMap')
    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment

def chevron_exp(measQ, Q2, ampList, timeList, tags=None, setting=None, constrains=None):
    name = 'chevron_exp'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    currentProb = config['ADC_Meas']['current_PROB']
    line = config[measQ]['inst']['ADC_PROB']

    setting_default = {
        'readout_mode': 'IQ',
        'preprocess_mode': 'original',
        'shots_avg': True,
        'singleShot_mode': None,
        'populationConvert_mode': None,

        'gateMap': {
            f'{measQ}': [':1:', 'X', 'Flux_truncated'],
            f'{Q2}': [':1:','X']
        },
    }

    sweep_config = {
        'name': f'chevron_exp',
        'time': f'cfg.{measQ}.gate.Flux_truncated.during',
        'amp': f'cfg.{measQ}.gate.Flux_truncated.amp',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'amp': ampList,
        'time': timeList,
    }

    constrains_default = [*constrain_meas(config, 'cfg.')]
    tags_default = [f'*{measQ}@{line}@{chip_name}']

    tags = update_default(tags_default, tags)
    setting = update_default(setting_default, setting)
    constrains = update_default(constrains_default, constrains)

    experiment = dict(name=name,
                      measQ=measQ,
                      config=config,
                      setting=setting,
                      tags=tags,
                      sweep_config=sweep_config,
                      sweep_setting=sweep_setting,
                      constrains=constrains)
    return experiment
