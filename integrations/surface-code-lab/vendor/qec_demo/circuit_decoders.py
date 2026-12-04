"""电路解码适配器；配置显式选择，统一返回逻辑读出预测。"""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from . import models
from .decoders import LookupDecoder


def fault_model_from_dem(dem):
    rows, d, o, probabilities = [], [], [], []
    for instruction in dem.flattened():
        if instruction.type != 'error':
            continue
        dd = np.zeros(dem.num_detectors, dtype=np.uint8)
        oo = np.zeros(dem.num_observables, dtype=np.uint8)
        for target in instruction.targets_copy():
            if target.is_relative_detector_id(): dd[target.val] ^= 1
            elif target.is_logical_observable_id(): oo[target.val] ^= 1
            else: raise ValueError('精确 MAP 需要未图分解的独立事件 DEM')
        rows.append({'event': f'e{len(rows)}'})
        d.append(dd); o.append(oo); probabilities.append(instruction.args_copy()[0])
    w = np.array(probabilities)
    return models.FaultModel('circuit output distribution', ('scale',), pd.DataFrame(rows, columns=['event']),
        np.asarray(d,dtype=np.uint8).reshape(len(rows),dem.num_detectors),
        np.asarray(o,dtype=np.uint8).reshape(len(rows),dem.num_observables),
        lambda p: (w*p[0], w[:,None]), tuple(range(dem.num_detectors)), tuple(range(dem.num_observables)))


@dataclass
class CircuitDecoder:
    kind: str
    implementation: object
    num_detectors: int
    num_observables: int

    def decode_batch(self, syndrome):
        if np.shape(syndrome)[1] != self.num_detectors:
            raise ValueError('检查结果列数与解码器不符')
        if self.kind == 'exact_map':
            prediction = self.implementation(syndrome)
        elif self.implementation.num_detectors == 0:
            if np.any(syndrome): raise ValueError('空解码图不能解释非零检查结果')
            prediction = np.zeros((len(syndrome),self.num_observables), dtype=np.uint8)
        else:
            prediction = self.implementation.decode_batch(syndrome, enable_correlations=self.kind == 'pymatching_correlated')
        prediction = np.asarray(prediction, dtype=np.uint8).reshape(len(syndrome), -1)
        if prediction.shape[1] < self.num_observables:
            prediction = np.pad(prediction, ((0,0),(0,self.num_observables-prediction.shape[1])))
        if prediction.shape != (len(syndrome), self.num_observables):
            raise ValueError('逻辑预测维度与电路不符')
        return prediction


def build_decoder(noisy, score_model, kind='pymatching'):
    if kind in ('pymatching','pymatching_correlated'):
        import pymatching
        dem = noisy.circuit.detector_error_model(decompose_errors=True, approximate_disjoint_errors=False)
        impl = pymatching.Matching.from_detector_error_model(dem, enable_correlations=kind == 'pymatching_correlated')
    elif kind == 'exact_map':
        if score_model is None:
            raise ValueError('精确 MAP 需要可用的独立事件模型')
        dem = score_model.dem
        model = fault_model_from_dem(dem)
        # 概率为零的事件删除，不影响精确输出分布；边界 1 不作为 score 参数处理。
        w,_ = model.probability_law([1.])
        if np.any(w >= 1): raise ValueError('精确 MAP 暂不接受概率为 1 的事件')
        keep = w > 0
        model.events = model.events.loc[keep].reset_index(drop=True)
        model.syndrome_response = model.syndrome_response[keep]
        model.target_response = model.target_response[keep]
        w = w[keep]
        model.probability_law = lambda p: (w*p[0], w[:,None])
        joint,_ = models.joint_distribution(model, [1.], derivatives=False)
        impl = LookupDecoder('MAP fixed at baseline', models.int_to_bits(joint.argmax(axis=1), dem.num_observables))
    else:
        raise ValueError('decoder 只支持 pymatching、pymatching_correlated 或 exact_map')
    return CircuitDecoder(kind,impl,noisy.circuit.num_detectors,noisy.circuit.num_observables),dem
