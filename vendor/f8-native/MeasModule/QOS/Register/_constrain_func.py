# Author: lizhiyuan  <lizhiyuan@baqis.ac.cn>  2021/01/01

from ._constrain_utils import Equal_to_each_other
import numpy as np
import logging
log = logging.getLogger(__name__)


__all__ = [
    'constrain_init_funclist', 'constrain_init',
    'constrain_meas_funclist', 'constrain_meas',
    'init_probCarryList', 'init_demodList', 'init_probLo',
    'init_mwDrivSour', 'init_crossTalk',
    'constrain_qubitProbCarry', 'constrain_qubitDrivCarry',
    'constrain_qubitProbFreq', 'constrain_qubitDrivFreq',
    'cons_probIQcali_leakage', 'cons_probIQcali_mirror',
    'cons_drivIQcali_leakage', 'cons_drivIQcali_mirror',
]


def init_probCarryList(config, prefix=''):
    '''config初始化约束：probCarry相关的约束，计算PROB的 carryPhaseList/carryScaleList/carryFreqList'''
    constrains = []
    All_PROBs = config.get('ADC_Meas').get('All_PROBs')
    func = lambda *arg: list(arg)
    for PROB_name in All_PROBs:
        for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits']:
            assert config[q]['inst']['ADC_PROB'] == PROB_name, f'{q}.inst.ADC_PROB Error !'
        # 约束：carryPhaseList 依赖于 每个读取qubit的 probCarryPhase
        deps = tuple(
            f'{prefix}{q}.para.probCarryPhase' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.carryPhaseList'
        cons = (deps, func, target)
        constrains.append(cons)
        # 约束：carryScaleList 依赖于 每个读取qubit的 probCarryScale
        deps = tuple(
            f'{prefix}{q}.para.probCarryScale' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.carryScaleList'
        cons = (deps, func, target)
        constrains.append(cons)
        # 约束：carryFreqList 依赖于 每个读取qubit的 probCarryFreq
        deps = tuple(
            f'{prefix}{q}.para.probCarryFreq' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.carryFreqList'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


def init_demodList(config, prefix=''):
    '''config初始化约束：demod相关的约束，
    计算PROB的 demodPhaseList/demodPointStartList/demodPointLenList'''
    constrains = []
    All_PROBs = config.get('ADC_Meas').get('All_PROBs')
    func = lambda *arg: list(arg)
    for PROB_name in All_PROBs:
        for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits']:
            assert config[q]['inst']['ADC_PROB'] == PROB_name, f'{q}.inst.ADC_PROB Error !'
        # 约束：demodPhaseList 依赖于 每个读取qubit的 demodPhase
        deps = tuple(
            f'{prefix}{q}.para.demodPhase' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.demodPhaseList'
        cons = (deps, func, target)
        constrains.append(cons)
        # 约束：demodPointStartList 依赖于 每个读取qubit的 demodPointStart
        deps = tuple(
            f'{prefix}{q}.para.demodPointStart' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.demodPointStartList'
        cons = (deps, func, target)
        constrains.append(cons)
        # 约束：demodPointLenList 依赖于 每个读取qubit的 demodPointLen
        deps = tuple(
            f'{prefix}{q}.para.demodPointLen' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.demodPointLenList'
        cons = (deps, func, target)
        constrains.append(cons)
        # 约束：demodWeightList 依赖于 每个读取qubit的 demodWeight
        deps = tuple(
            f'{prefix}{q}.para.demodWeight' for q in config['ADC_Meas'][PROB_name]['Multi_Readout']['Qubits'])
        target = f'{prefix}ADC_Meas.{PROB_name}.Multi_Readout.demodWeightList'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


def init_probLo(config, prefix=''):
    '''config初始化约束：PROB相关的约束，计算比特的 probLoFreq/probLoPower/probAtt'''
    constrains = []
    All_Qubits = config.get('Chip').get('All_Qubits')
    def func(v): return v
    for q_name in All_Qubits:
        PROB = config.get(q_name).get('inst').get('ADC_PROB')
        if PROB:
            # 约束：qubit 的 probLoFreq 依赖于 PROB 的 probLoFreq
            deps = (f'{prefix}ADC_Meas.{PROB}.para.probLoFreq',)
            target = f'{prefix}{q_name}.para.probLoFreq'
            cons = (deps, func, target)
            constrains.append(cons)
            # 约束：qubit 的 probLoPower 依赖于 PROB 的 probLoPower
            deps = (f'{prefix}ADC_Meas.{PROB}.para.probLoPower',)
            target = f'{prefix}{q_name}.para.probLoPower'
            cons = (deps, func, target)
            constrains.append(cons)
            # 约束：qubit 的 probAtt 依赖于 PROB 的 probAtt
            deps = (f'{prefix}ADC_Meas.{PROB}.para.probAtt',)
            target = f'{prefix}{q_name}.para.probAtt'
            cons = (deps, func, target)
            constrains.append(cons)
        else:
            pass
    return constrains


def init_mwDrivSour(config, prefix=''):
    '''config初始化约束：约束相同的激励微波源，对具有相同mwDrivSour的qubit执行约束，使drivLoFreq/drivLoPower参数保持相同'''
    All_Qubits = config.get('Chip').get('All_Qubits')
    mwDrivSour_dict = {}
    for qubit in All_Qubits:
        mwDrivSour = config[qubit]['inst']['mwDrivSour']
        if mwDrivSour:
            if mwDrivSour in mwDrivSour_dict.keys():
                mwDrivSour_dict[mwDrivSour].append(qubit)
            else:
                mwDrivSour_dict[mwDrivSour] = [qubit]

    constrains = []
    for qlist in mwDrivSour_dict.values():
        keys_drivLoFreq = [f'{prefix}{q}.para.drivLoFreq' for q in qlist]
        keys_drivLoPower = [f'{prefix}{q}.para.drivLoPower' for q in qlist]
        constrains.extend(Equal_to_each_other(keys_drivLoFreq))
        constrains.extend(Equal_to_each_other(keys_drivLoPower))
    return constrains


def init_crossTalk(config, prefix=''):
    '''对相关比特，根据fluxValue，按照串扰矩阵计算biasValue'''
    All_Qubits = config.get('Chip').get('All_Qubits')
    crossTalk_Qubits = config.get('Chip').get('crossTalk_Qubits')
    non_crossTalk_Qubits = list(set(All_Qubits)-set(crossTalk_Qubits))
    q_num = len(crossTalk_Qubits)

    cons_list = []
    if q_num > 0:
        crossTalkMatrix = config.get('Chip').get('crossTalkMatrix_bias')
        m_rank = len(crossTalkMatrix)
        assert m_rank == q_num, f'crossTalkMatrix rank {m_rank} not equal crossTalk qubit number {q_num} !'
        crossTalkMatrix_I = np.asarray(np.asmatrix(crossTalkMatrix).I)
        biasPeriod = np.array([config[qubit]['para']['biasPeriod']
                               for qubit in crossTalk_Qubits])
        biasSweetPoint = np.array(
            [config[qubit]['para']['biasSweetPoint'] for qubit in crossTalk_Qubits])
        # fluxValue = np.array([config[qubit]['para']['fluxValue'] for qubit in All_Qubits])
        # biasValue = crossTalkMatrix_I @ (fluxValue*biasPeriod) + biasSweetPoint

        def cons_ct_func(*args):
            fluxValue = np.asarray(args)
            biasValue = (crossTalkMatrix_I @ fluxValue) * \
                biasPeriod + biasSweetPoint
            return biasValue

        deps = [f'{prefix}{qubit}.para.fluxValue' for qubit in crossTalk_Qubits]
        target = [
            f'{prefix}{qubit}.para.biasValue' for qubit in crossTalk_Qubits]

        cons = (deps, cons_ct_func, target)
        cons_list.append(cons)

    # All_Qubits中非串扰比特: fluxValue -> biasValue
    deps_1 = [
        f'{prefix}{qubit}.para.fluxValue' for qubit in non_crossTalk_Qubits]
    target_1 = [
        f'{prefix}{qubit}.para.biasValue' for qubit in non_crossTalk_Qubits]
    cons_1 = (deps_1, (lambda *arg: arg), target_1)
    cons_list.append(cons_1)
    return cons_list


def constrain_qubitProbCarry(config, prefix=''):
    '''约束：qubit 的 probCarryFreq 依赖于 qubit 的 probFreq 和 qubit 的 probLoFreq'''
    constrains = []
    All_Qubits = config.get('Chip').get('All_Qubits')
    def func(v1, v2): return v1-v2
    for q_name in All_Qubits:
        deps = (f'{prefix}{q_name}.para.probFreq',
                f'{prefix}{q_name}.para.probLoFreq')
        target = f'{prefix}{q_name}.para.probCarryFreq'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


def constrain_qubitProbFreq(config, prefix=''):
    '''约束：qubit 的 probFreq 依赖于 qubit 的 probCarryFreq 和 probLoFreq'''
    constrains = []
    All_Qubits = config.get('Chip').get('All_Qubits')
    def func(v1, v2): return v1+v2
    for q_name in All_Qubits:
        deps = (f'{prefix}{q_name}.para.probCarryFreq',
                f'{prefix}{q_name}.para.probLoFreq')
        target = f'{prefix}{q_name}.para.probFreq'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


def constrain_qubitDrivCarry(config, prefix=''):
    '''约束：qubit 的 drivCarryFreq 依赖于 qubit 的 drivFreq 和 qubit 的 drivLoFreq'''
    constrains = []
    All_Qubits = config.get('Chip').get('All_Qubits')
    def func(v1, v2): return v1-v2
    for q_name in All_Qubits:
        deps = (f'{prefix}{q_name}.para.drivFreq',
                f'{prefix}{q_name}.para.drivLoFreq')
        target = f'{prefix}{q_name}.para.drivCarryFreq'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


def constrain_qubitDrivFreq(config, prefix=''):
    '''约束：qubit 的 drivFreq 依赖于 qubit 的 drivCarryFreq 和 drivLoFreq'''
    constrains = []
    All_Qubits = config.get('Chip').get('All_Qubits')
    def func(v1, v2): return v1+v2
    for q_name in All_Qubits:
        deps = (f'{prefix}{q_name}.para.drivCarryFreq',
                f'{prefix}{q_name}.para.drivLoFreq')
        target = f'{prefix}{q_name}.para.drivFreq'
        cons = (deps, func, target)
        constrains.append(cons)
    return constrains


constrain_init_funclist = [init_probCarryList, init_demodList, init_probLo,
                           init_mwDrivSour, init_crossTalk, constrain_qubitProbCarry, constrain_qubitDrivCarry]


def constrain_init(config, prefix=''):
    '''初始化约束的汇总'''
    constrains = []
    for constrain_init_func in constrain_init_funclist:
        constrains.extend(constrain_init_func(config, prefix))
    return constrains


constrain_meas_funclist = [
    init_probCarryList, init_demodList, init_probLo, init_mwDrivSour, init_crossTalk]


def constrain_meas(config, prefix=''):
    '''测量约束的汇总'''
    constrains = []
    for constrain_meas_func in constrain_meas_funclist:
        constrains.extend(constrain_meas_func(config, prefix))
    return constrains


def cons_probIQcali_leakage(PROB='PROB1'):
    cons1 = ((f'cfg.ADC_Meas.{PROB}.para.probLoFreq',),
             (lambda v: (v, v)),
             ('st.Frequency center', 'st.signalfreq'))
    return cons1


def cons_probIQcali_mirror(qubit='Q1'):
    cons1 = ((f'cfg.{qubit}.para.probLoFreq', f'cfg.{qubit}.para.probCarryFreq'),
             (lambda v1, v2: (v1-v2, v1-v2)),
             ('st.Frequency center', 'st.signalfreq'))
    return cons1


def cons_drivIQcali_leakage(qubit='Q1'):
    cons1 = ((f'cfg.{qubit}.para.drivLoFreq',),
             (lambda v: (v, v)),
             ('st.Frequency center', 'st.signalfreq'))
    return cons1


def cons_drivIQcali_mirror(qubit='Q1'):
    cons1 = ((f'cfg.{qubit}.para.drivLoFreq', f'cfg.{qubit}.para.drivCarryFreq'),
             (lambda v1, v2: (v1-v2, v1-v2)),
             ('st.Frequency center', 'st.signalfreq'))
    return cons1
