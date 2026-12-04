"""Explicit extension boundaries. Reserved providers never return proxy results."""
from dataclasses import asdict, dataclass
from typing import Protocol
import pandas as pd


@dataclass(frozen=True)
class Capabilities:
    name: str
    available: bool
    rate: bool
    fd: bool
    diff: bool
    description: str


PROVIDERS = {
    'independent_pauli': Capabilities('independent_pauli', True, True, True, True,
        '独立 Pauli 表示，含 T1/T2 等效等待翻转；固定解码器；导数针对概率参数，时长固定'),
    'correlated_pauli': Capabilities('correlated_pauli', False, False, False, False,
        '预留：相关轨迹采样及联合概率 score，尚未实现'),
    'local_dynamics': Capabilities('local_dynamics', False, False, False, False,
        '预留：局部动力学到噪声通道的转换及近似误差验证'),
    'readout_traces': Capabilities('readout_traces', False, False, False, False,
        '预留：I/Q 读出标定；初始态判别与末态判别需区分'),
}


def capability_table():
    return pd.DataFrame([asdict(value) for value in PROVIDERS.values()])


def require_provider(name, methods):
    if name not in PROVIDERS:
        raise ValueError(f'未知扩展 {name}；可选 {list(PROVIDERS)}')
    capability = PROVIDERS[name]
    if not capability.available:
        raise NotImplementedError(capability.description)
    for method in ([methods] if isinstance(methods, str) else methods):
        if method not in ('rate', 'fd', 'diff') or not getattr(capability, method, False):
            raise ValueError(f'{name} 不支持分析 {method}')
    return capability


class CalibrationAdapter(Protocol):
    """Return binding rows in the documented calibration table schema.

    Physical-data conversion must declare units, source and approximation.
    Returning rows does not imply the raw physical parameters support Diff.
    """
    def records(self) -> list[dict]: ...


class NoiseProvider(Protocol):
    """Future provider contract, not a working correlated/dynamics engine.

    build must return an Experiment compatible with the selected capabilities.
    A correlated score provider needs a joint-path score; marginal probabilities
    alone cannot certify compatibility with the independent-event estimator.
    """
    capabilities: Capabilities

    def build(self, draft, *, device, calibration): ...
