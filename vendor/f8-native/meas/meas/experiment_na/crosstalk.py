import numpy as np
from QOS.Register import constrain_init, constrain_meas

from ..utils import set_measQ, update_default
import Meas.CrossTalk_tools as ctt


def CrossTalk(measQ, ct_qubits, linear_area_dict, amp = 0.5, ampindex0=0.05, sr_multiple=2.5, width = 2, protocol = 'prime', tags=None, setting=None, constrains=None):
    """
    # ct_qubits=["Q(1,5)","Q(2,5)","Q(3,5)","Q(4,5)","Q(5,5)","Q(1,6)","Q(2,6)","Q(3,6)","Q(4,6)"]
    ct_qubits = [
        'Q(2,4)', 'Q(3,4)', 'Q(4,4)', 'Q(5,4)',
        'Q(2,5)', 'Q(3,5)', 'Q(4,5)', 'Q(5,5)',
        'Q(2,6)', 'Q(3,6)', 'Q(4,6)',
        'Q(2,7)',         'Q(4,7)',
    ]

    linear_area_dict = {
        'Q(5,5)': {
            'index': 7,
            'offset': 0.6,
            'freq_center': 6.69075e9
        },
        'Q(4,5)': {
            'index': 6,
            'offset': 0.6,
            'freq_center': 6.7136e9
        },
        'Q(3,5)': {
            'index': 5,
            'offset': 0.6,
            'freq_center': 6.738e9
        },
        'Q(2,5)': {
            'index': 4,
            'offset': 0.6,
            'freq_center': 6.763e9
        },
        # 'Q(1,5)': {
        #     'index': 0,
        #     'offset': 0.1,
        #     'freq_center': 6.7883e9
        # },
    }
    """
    name = 'CrossTalk'
    config = set_measQ(measQ)
    chip_name = config['Chip']['name']
    line = config[measQ]['inst']['ADC_PROB']

    qnum = len(ct_qubits)
    amplist = np.ones(qnum) * amp
    offsetlist = np.zeros(qnum)

    qindex = np.where(np.array(ct_qubits) == measQ)[0][0]
    # qindex = linear_area_dict[measQ]['index']
    offset = linear_area_dict[measQ]['offset']
    freq_center = linear_area_dict[measQ]['freq_center']
    amplist[qindex] = ampindex0
    offsetlist[qindex] = offset
    setting_default = {
        'drivQubit': measQ,
        'drivOutput': 'OFF',
        'Power': -30,
        'freq_center': freq_center,
        'freq_span': 5e6,
        'sweep_points': 2501,
        'bandwith': 1000,
        'format': 'Mlog',
        'formated': True,
        'single_point_get': False,
        'single_point_background': 0,

        'CrossTalkSetting': {
            'qnum': qnum,
            'qindex': qindex,
            'sr_multiple': sr_multiple,
            'width': width,
            'protocol': protocol,
            'amplist': amplist,
            'offsetlist': offsetlist,
        },
        'fluxindex': 0,
    }

    fluxdata = ctt.get_fluxdata(**setting_default['CrossTalkSetting'])
    # fluxdata[:,qindex]=fluxdata[:,qindex]*0+offset  # 验证
    fluxindex = range(len(fluxdata))
    sweep_config = {
        'name': f'CrossTalk',
        'FluxIndex': f'st.fluxindex',
    }
    sweep_setting = {
        'FluxIndex': fluxindex,
    }

    cons = (('st.fluxindex', ), (lambda idx: fluxdata[idx]),
            tuple(f'cfg.{q}.para.fluxValue' for q in ct_qubits))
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
