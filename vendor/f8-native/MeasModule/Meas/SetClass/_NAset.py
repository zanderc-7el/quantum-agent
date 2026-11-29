# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import asyncio

from QOS.Register import config_template
from QOS.Frame import setClassTemplate

__all__ = [
    'NAset'
]

class NAset(setClassTemplate):
    
    setting_template={
        'drivQubit':'Q1',
        'drivOutput':'OFF',
        
        'Power':-10,
        'freq_center':7.1054e9,
        'freq_span':100e6,
        'sweep_points':1001,
        'bandwith':500,
        'format':'Mlinear'
    }
    config_template=config_template

    def set_fluxCH_table(self,cfg,st):
        All_Qubits = cfg.get('Chip').get('All_Qubits',[])
        # crossTalkMatrix = cfg.get('Chip').get('crossTalkMatrix',np.eye(len(All_Qubits)))
        # crossTalkMatrix_I = np.asarray(np.asmatrix(crossTalkMatrix).I)
        # biasPeriod = np.array([cfg[qubit]['para']['biasPeriod'] for qubit in All_Qubits])
        # biasSweetPoint = np.array([cfg[qubit]['para']['biasSweetPoint'] for qubit in All_Qubits])
        # fluxValue = np.array([config[qubit]['para']['fluxValue'] for qubit in All_Qubits])
        # biasValue = crossTalkMatrix_I @ (fluxValue*biasPeriod) + biasSweetPoint

        e_t = []
        for qubit in All_Qubits:
            _e_t=[
                (cfg[qubit]['inst']['fluxCH'] + '.Offset',                 cfg[qubit]['para']['biasValue']),
            ]
            e_t.extend(_e_t)
        return e_t

    def set_NA_table(self,cfg,st):
        drivQubit=st.get('drivQubit')
        _e_t=[
            (cfg['NA_Meas']['NA'] + '.Power',                              st.get('Power')),
            # (cfg['NA_Meas']['NA'] + '.Frequency center',                   st.get('freq_center')),
            (cfg['NA_Meas']['NA'] + '.Number of points',                   st.get('sweep_points')),
            (cfg['NA_Meas']['NA'] + '.Frequency span',                     st.get('freq_span')),
            (cfg['NA_Meas']['NA'] + '.Bandwidth',                          st.get('bandwith')),
            (cfg['NA_Meas']['NA'] + '.Format',                             st.get('format')),

            (cfg['NA_Meas']['DrivMW'] + '.Frequency',                      cfg[drivQubit]['para']['drivLoFreq']),
            (cfg['NA_Meas']['DrivMW'] + '.Power',                          cfg[drivQubit]['para']['drivLoPower']),
            (cfg['NA_Meas']['DrivMW'] + '.Output',                         st.get('drivOutput')),
        ]
        if isinstance(st.get('freq_center'),float):
            _e_t.append(
                (cfg['NA_Meas']['NA'] + '.Frequency center',                   st.get('freq_center'))
            )
        return _e_t

    def exp_table(self,cfg,st,**kw):
        ''''''  
        e_t_fluxCH = self.set_fluxCH_table(cfg,st)
        e_t_NA = self.set_NA_table(cfg,st)
        e_t = e_t_fluxCH + e_t_NA
        return e_t
        