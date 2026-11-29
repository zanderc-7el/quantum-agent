# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

import numpy as np
import asyncio
import functools

from QOS.Register import config_template
from QOS.Frame import setClassTemplate

# from QOS.Gate.GateEditor import editWave
from QOS.Gate.GateEditor_cache import GateEditor
from QOS.Gate.utils.Exp_cSeq import wd_prob
import QOS.Gate.wavedata as WD

from QOS.Demod.utils import u_getExp,u_getMask

from ._gateMap_set import (ADC_deps_func,set_ADC_table,
                Demod_deps_func,set_Demod_table,
                probLoCh_deps_func,set_probLoCh_table,
                probAWG_deps_func,set_probAWG_table,
                fluxCH_deps_func,set_fluxCH_table,
                mwDrivSour_deps_func,set_mwDrivSour_table,
                XYZ_deps_func,set_XYZ_table,
                IQcali_offset_deps_func,set_IQcali_offset_table)

__all__ = [
    'SEQ_gateMap_set','SEQ_normal_set'
]

class SEQ_gateMap_set(setClassTemplate):
    
    setting_template={
        'gateMap':{},
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        self.config_init=config
        self.setting_init=setting
        self.um=Umanager
        self.gateeditor=GateEditor(config)

        ##############################################################
        All_Qubits = config.get('Chip').get('All_Qubits',[])
        ##############################################################
        # 处理共用同一个XY激励线的情况，初始化时计算共有一个XY通道的比特字典
        xyGateChI_dict = {}
        for qubit in All_Qubits:
            xyGateChI = config[qubit]['inst']['xyGateChI']
            if xyGateChI in xyGateChI_dict.keys():
                xyGateChI_dict[xyGateChI].append(qubit)
            else:
                xyGateChI_dict[xyGateChI] = [qubit]
        self.xyGateChI_dict=xyGateChI_dict
        # 处理共用同一个DDS通道XY激励线的情况，初始化时计算共用一个XY通道的比特字典
        DDS_Ch_dict = {}
        for qubit in All_Qubits:
            DDS_Ch = config[qubit]['inst']['DDS_Ch']
            if DDS_Ch:
                if DDS_Ch in DDS_Ch_dict.keys():
                    DDS_Ch_dict[DDS_Ch].append(qubit)
                else:
                    DDS_Ch_dict[DDS_Ch] = [qubit]
        self.DDS_Ch_dict=DDS_Ch_dict
        ################################################################
        self.deps_keys_dict=dict(
            probAWG = probAWG_deps_func(config),
            XYZ = XYZ_deps_func(config),
        )
        self.ALL_deps_keys = functools.reduce((lambda a,b: a|b),self.deps_keys_dict.values())
    
    async def start(self,**kw):
        await self.um.SEQ.start()
        init_set_instance = SEQ_normal_set(self.config_init,self.setting_init,self.um)
        await init_set_instance._start_get(self.config_init,self.setting_init)

    async def end(self,**kw):
        await self.um.SEQ.end()

    def exp_table(self,cfg,st,key_changed=None):
        key_changed = self.ALL_deps_keys if key_changed is None else set(key_changed)
        e_t_probAWG = set_probAWG_table(cfg,st) if key_changed&self.deps_keys_dict['probAWG']  else []
        e_t_XYZ = set_XYZ_table(cfg,st,self.gateeditor,self.xyGateChI_dict,self.DDS_Ch_dict) if key_changed&self.deps_keys_dict['XYZ'] else []
        e_t = e_t_probAWG + e_t_XYZ
        return e_t

class SEQ_normal_set(setClassTemplate):
    
    setting_template={
        'gateMap':{},
    }
    config_template=config_template

    def __init__(self,config=None,setting=None,Umanager=None):
        self.config_init=config
        self.setting_init=setting
        self.um=Umanager
        self.gateeditor=GateEditor(config)
        self.SEQ_XYZ_set_instance = SEQ_gateMap_set(config,setting,Umanager)

        ##############################################################
        All_Qubits = config.get('Chip').get('All_Qubits',[])
        ##############################################################
        # 处理共用同一个XY激励线的情况，初始化时计算共有一个XY通道的比特字典
        xyGateChI_dict = {}
        for qubit in All_Qubits:
            xyGateChI = config[qubit]['inst']['xyGateChI']
            if xyGateChI:
                if xyGateChI in xyGateChI_dict.keys():
                    xyGateChI_dict[xyGateChI].append(qubit)
                else:
                    xyGateChI_dict[xyGateChI] = [qubit]
        self.xyGateChI_dict=xyGateChI_dict
        ################################################################
        self.deps_keys_dict=dict(
            ADC = ADC_deps_func(config),
            Demod = Demod_deps_func(config),
            probLoCh = probLoCh_deps_func(config),
            probAWG = probAWG_deps_func(config),
            fluxCH = fluxCH_deps_func(config),
            mwDrivSour = mwDrivSour_deps_func(config),
            IQcali_offset = IQcali_offset_deps_func(config),
            XYZ = XYZ_deps_func(config),
        )
        self.ALL_deps_keys = functools.reduce((lambda a,b: a|b),self.deps_keys_dict.values())

    def exp_table(self,cfg,st,key_changed=None):
        key_changed = self.ALL_deps_keys if key_changed is None else set(key_changed)
        e_t_ADC = set_ADC_table(cfg,st) if key_changed&self.deps_keys_dict['ADC'] else []
        e_t_Demod = set_Demod_table(cfg,st) if key_changed&self.deps_keys_dict['Demod'] else []
        e_t_probLoCh = set_probLoCh_table(cfg,st) if key_changed&self.deps_keys_dict['probLoCh'] else []
        # e_t_probAWG = set_probAWG_table(cfg,st) if key_changed&self.deps_keys_dict['probAWG']  else []
        e_t_fluxCH = set_fluxCH_table(cfg,st) if key_changed&self.deps_keys_dict['fluxCH'] else []
        e_t_mwDrivSour = set_mwDrivSour_table(cfg,st) if key_changed&self.deps_keys_dict['mwDrivSour'] else []
        e_t_IQcali_offset = set_IQcali_offset_table(cfg,st) if key_changed&self.deps_keys_dict['IQcali_offset'] else []

        e_t = e_t_ADC + e_t_Demod + e_t_probLoCh + e_t_fluxCH + e_t_mwDrivSour + e_t_IQcali_offset
        return e_t
    
    async def start(self,**kw):
        await self.set_func(self.config_init,self.setting_init)
        await self.um.SEQ.start()
        await self.SEQ_XYZ_set_instance.set_func(self.config_init,self.setting_init)
        await self.um.SEQ.end()

    async def _start_get(self,cfg=None,st=None,**kw):
        cfg=self.config_init if cfg is None else cfg
        st=self.setting_init if st is None else st
        e_t=self.exp_table(cfg,st,**kw)
        await self._set(e_t)

    async def set_func(self,cfg=None,st=None,key_changed=None):
        cfg=self.config_init if cfg is None else cfg
        st=self.setting_init if st is None else st
        e_t=self.exp_table(cfg,st,key_changed=key_changed)
        task1 = self._set(e_t)
        task2 = self.set_sequence_once(cfg,st,key_changed=key_changed)
        await asyncio.gather(task1,task2)

    async def set_sequence_once(self,cfg,st,key_changed=None):
        key_changed = self.ALL_deps_keys if key_changed is None else set(key_changed)
        if key_changed&self.deps_keys_dict['XYZ']:
            await self.um.SEQ.start()
            await self.SEQ_XYZ_set_instance.set_func(cfg,st)
            await self.um.SEQ.end()

