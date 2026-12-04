"""从带唯一标签的电路自动获得错误响应；不手写每个电路的响应矩阵。"""
from dataclasses import dataclass
import numpy as np
import stim


@dataclass
class CircuitScoreModel:
    dem: object
    events: object

    def score_groups(self, parameters):
        result = []
        for j,parameter in enumerate(parameters):
            for (_,w,derivative),frame in self.events[self.events.parameter == parameter].groupby(
                    ['channel','probability','derivative'],sort=False):
                if not 0 < w < 1:
                    raise ValueError(f'{parameter} 在概率边界，当前 Diff 不使用边界极限')
                result.append((j,w,derivative,frame.index.to_numpy()))
        return result

    def scores(self, faults, parameters, *, groups=None):
        """按通道/参数汇总 score，避免分配 shots×events 的浮点大矩阵。"""
        result = np.zeros((len(faults), len(parameters)), dtype=float)
        for j,w,derivative,indices in (self.score_groups(parameters) if groups is None else groups):
            counts = faults[:,indices].sum(axis=1,dtype=np.int64)
            result[:,j] += (counts-len(indices)*w)*derivative/(w*(1-w))
        return result


def compile_score_model(noisy):
    """从唯一标签 E 指令导出响应；保留无可见响应事件和原有参数编号。

    用正概率探针提取结构，允许实际非求导参数为 0；不是通过数值差分推测 Jacobian。
    Stim 不做 graphlike 分解，也不开 approximate_disjoint_errors。
    """
    if noisy.diff_unavailable:
        raise ValueError(noisy.diff_unavailable)
    probe = stim.Circuit()
    known = set(noisy.events.event)
    for instruction in noisy.event_circuit:
        if instruction.tag in known:
            probe.append(instruction.name, instruction.targets_copy(), 0.01, tag=instruction.tag)
        else:
            probe.append(instruction)
    extracted = probe.detector_error_model(decompose_errors=False, approximate_disjoint_errors=False)
    responses = {}
    for instruction in extracted.flattened():
        if instruction.type == 'error':
            if instruction.tag not in known or instruction.tag in responses:
                raise ValueError('Stim 事件标签未能一一对应；不能安全计算 Diff')
            responses[instruction.tag] = instruction.targets_copy()
    dem = stim.DetectorErrorModel()
    for event in noisy.events.itertuples():
        dem.append(stim.DemInstruction('error', [event.probability], responses.get(event.event, []), tag=event.event))
    for d in range(noisy.circuit.num_detectors):
        dem.append('detector', [], [stim.target_relative_detector_id(d)])
    for o in range(noisy.circuit.num_observables):
        dem.append('logical_observable', [], [stim.target_logical_observable_id(o)])
    if dem.num_errors != len(noisy.events):
        raise ValueError('DEM 列数与事件记录不一致')
    return CircuitScoreModel(dem, noisy.events.copy())
