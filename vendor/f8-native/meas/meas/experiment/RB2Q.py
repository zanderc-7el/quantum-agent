import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default
from Meas._CZ_tools.RBseq import randomSeqAndRef
from Meas._CZ_tools.compiler import Compiler

# def add_cz_markers(lst):
#     result = []
#     cz_count = 0
    
#     for item in lst:
#         if item == 'CZ':
#             cz_count += 1
#             result.append(f':{2*cz_count-1}:')
#             result.append('CZ')
#             result.append(f':{2*cz_count}:')
#         else:
#             result.append(item)
    
#     return result

def RB2Q_SeqAndRef(N, is_ref=True, interlive='iSWAP', base='iSWAP', single=False):
    seq, ref = randomSeqAndRef(int(N),
                               single=single,
                               fill_time=0,
                               interlive=interlive,
                               init=None,
                               finalize=None,
                               withInv=True,
                               base=base
                               )

    if is_ref:
        seq = ref

    q1_gates, q2_gates = seq

    # new_q1_gates = add_cz_markers(list(q1_gates))
    # new_q2_gates = add_cz_markers(list(q2_gates))
    return list(q1_gates), list(q2_gates)


def RB2Q(measQ, Nlist, repeat, tags=None, setting=None, constrains=None):
    name = 'RB2Q'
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

        'q1': 'Q12',
        'q2': 'Q13',
        'base': 'CZ',
        'interlive': '',
        'single': False,

        'N': 0,
        'index': 0
    }

    sweep_config = {
        'name': f'RB2Q',
        'N': 'st.N',
        'index': 'st.index',
        'unit': {
            'time': 's',
        }
    }
    sweep_setting = {
        'index': range(int(repeat)),
        'N': Nlist,
    }

    def func(q1, q2, N, index, interlive='', base='CZ', single=False):
        np.random.seed(int((N+1)*1000+(index+1)))
        if interlive == '':
            is_ref = True
            interlive = 'I'
        else:
            is_ref = False
        seq = RB2Q_SeqAndRef(N, is_ref=is_ref, interlive=interlive, base=base, single=single)
        gateMap = Compiler().compile(seq, q1, q2)
        return gateMap
    cons = (
        ('st.q1', 'st.q2', 'st.N', 'st.index', 'st.interlive', 'st.base', 'st.single'),
        func,
        'st.gateMap'
    )

    constrains_default = [*constrain_meas(config, 'cfg.'), cons]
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
