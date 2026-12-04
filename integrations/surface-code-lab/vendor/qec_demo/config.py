"""配置入口：字典、Series、JSON 文本/字节、str/Path 文件路径；不执行模拟。"""
from collections.abc import Mapping
from copy import deepcopy
from os import PathLike
from pathlib import Path
import json
import numpy as np
import pandas as pd

BELL_PARAMETER_NAMES = ('p_X', 'p_Z', 'p_mZZ', 'p_mXX')

ERROR_PARAMETER_NOTES = {
    'p_X': '每轮、每个数据比特的独立 X 错误',
    'p_Z': '每轮、每个数据比特的独立 Z 错误',
    'p_mZZ': '每轮 ZZ 检查读数翻转',
    'p_mXX': '每轮 XX 检查读数翻转',
    'p_1q': '单比特门错误指标；实验参考',
    'p_cz': 'CZ 错误指标，不含串扰与泄漏；实验参考',
    'p_cz_crosstalk': '并行 CZ 串扰；实验参考',
    'p_cz_leakage': 'CZ 泄漏；实验参考',
    'p_idle': '测量/重置窗口内的数据比特空闲错误；实验参考',
    'p_readout': '读出错误；实验参考',
    'p_reset': '重置错误；实验参考',
    'p_leakage_heating': '热激发泄漏预算参数，非每门概率；实验参考',
}


def read_error_config(source):
    """读配置并返回独立副本，不修改输入。

    允许完整字典 {'schema': ..., 'parameters': {...}}；简写 {参数名: 概率}；
    以参数名为索引的 pandas.Series；上述字典的 JSON 文本/UTF-8 字节；str/Path 文件路径。
    schema 省略时采用 independent_pauli_v1。额外顶层说明字段和概率项会保留。
    示例：read_error_config({'p_X': .02, 'p_Z': .015, 'p_mZZ': .06, 'p_mXX': .05})。
    """
    if isinstance(source, pd.Series):
        if not source.index.is_unique:
            raise ValueError('Series 的参数名不能重复')
        source = source.to_dict()
    if isinstance(source, Mapping):
        cfg = deepcopy(dict(source))
    elif isinstance(source, bytes):
        cfg = json.loads(source.decode('utf-8-sig'))
    elif isinstance(source, PathLike):
        cfg = json.loads(Path(source).read_text(encoding='utf-8-sig'))
    elif isinstance(source, str):
        text = source.lstrip('﻿').strip()
        cfg = json.loads(text) if text.startswith(('{', '[')) else json.loads(
            Path(source).read_text(encoding='utf-8-sig'))
    else:
        raise TypeError('配置需要字典、Series、JSON 文本/字节或文件路径')
    if not isinstance(cfg, dict):
        raise ValueError('JSON 配置必须是对象，不能是数组或单个数值')
    if 'parameters' not in cfg and 'schema' not in cfg:
        cfg = {'parameters': cfg}
    cfg.setdefault('schema', 'independent_pauli_v1')
    return cfg


def load_error_config(source, parameter_names=BELL_PARAMETER_NAMES):
    """返回 (名称元组, 一维 float 概率数组)。source 支持 read_error_config 的全部格式。

    parameter_names 可为 list/tuple/一维数组，决定输出顺序；额外概率项不会进入向量。
    所有概率须在 [0,1]；用于 score 的必要项须在 (0,1)。缺少必要项仍会报错。
    仅此函数读取参数不会新增物理错误；用 error_parameter_table 查看未使用项。
    """
    cfg = read_error_config(source)
    if cfg['schema'] != 'independent_pauli_v1':
        raise ValueError('当前模型只支持 independent_pauli_v1；新模型需配套概率函数和响应矩阵')
    parameters = cfg.get('parameters')
    if not isinstance(parameters, Mapping):
        raise ValueError('parameters 必须是“参数名: 概率”的字典')
    names = tuple(parameter_names)
    if not names or len(set(names)) != len(names):
        raise ValueError('parameter_names 必须非空且无重复')
    missing = [name for name in names if name not in parameters]
    if missing:
        raise ValueError(f'缺少当前模型必需的参数：{missing}')
    values = np.asarray(list(parameters.values()), dtype=float)
    if values.ndim != 1 or not np.isfinite(values).all() or np.any((values < 0) | (values > 1)):
        raise ValueError('所有概率/错误率都必须为 [0,1] 内的有限标量')
    p = np.array([parameters[name] for name in names], dtype=float)
    if np.any((p <= 0) | (p >= 1)):
        raise ValueError('当前使用的参数必须严格在 (0,1)，以计算 score')
    return names, p


def error_parameter_table(source, used_names=BELL_PARAMETER_NAMES):
    """接收相同配置格式，返回包含已使用/未使用状态的 DataFrame；不显示、不绘图。"""
    cfg = read_error_config(source)
    return pd.DataFrame([
        {'parameter': name, 'value': value,
         'usage': '已使用' if name in used_names else '未使用',
         'meaning': ERROR_PARAMETER_NOTES.get(name, '自定义项，尚无模型映射')}
        for name, value in cfg['parameters'].items()
    ])
