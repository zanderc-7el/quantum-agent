"""解码接口：输入可见 syndrome，输出恢复预测；不读取故障真值。"""
from dataclasses import dataclass
import numpy as np
from .models import as_binary, bits_to_int, int_to_bits, enumerate_model, configuration_probabilities, joint_distribution


@dataclass
class LookupDecoder:
    name: str
    table: np.ndarray
    def __call__(self, syndrome):
        return self.table[bits_to_int(syndrome)]


def fit_exact_map(model, p, configurations=None):
    '按 p 训练固定 MAP 解码器；大模型精确累积输出分布，不枚举故障组合。'
    if configurations is None and len(model.events) > 20:
        joint, _ = joint_distribution(model, p, derivatives=False)
        return LookupDecoder('MAP fixed at baseline', int_to_bits(joint.argmax(axis=1), len(model.target_names)))
    faults, syndrome, truth = enumerate_model(model) if configurations is None else configurations
    w, _ = model.probabilities(p)
    weights = configuration_probabilities(faults, w)
    ns, nt = 1 << syndrome.shape[1], 1 << truth.shape[1]
    joint = np.bincount(bits_to_int(syndrome)*nt + bits_to_int(truth),
                        weights=weights, minlength=ns*nt).reshape(ns, nt)
    table = int_to_bits(joint.argmax(axis=1), truth.shape[1])
    # 概率完全相等时选编号较小的类；基准点训练后不再变动。
    return LookupDecoder('MAP fixed at baseline', table)


def last_round_decoder(syndrome):
    'Bell 简单恢复规则；syndrome 接受二维列表或数组，使用最后两列检查读数。'
    return as_binary(syndrome, 'syndrome')[:, -2:].copy()
