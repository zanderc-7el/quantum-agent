"""硬件配置：路径、JSON 文本/bytes、字典、Series；保留未使用项。"""
from collections.abc import Mapping
from dataclasses import dataclass
from copy import deepcopy
from importlib.resources import files
from pathlib import Path
import json
import numpy as np
import pandas as pd


def read_object(source):
    """读取一个 JSON 对象。允许 dict、Series、路径、JSON 文本和 UTF-8 bytes。"""
    if isinstance(source, pd.Series):
        if not source.index.is_unique:
            raise ValueError('参数名称不能重复')
        source = source.to_dict()
    if isinstance(source, Mapping):
        return deepcopy(dict(source))
    if isinstance(source, bytes):
        source = source.decode('utf-8-sig')
    if isinstance(source, Path):
        source = source.read_text(encoding='utf-8-sig')
    if isinstance(source, str):
        value = source.lstrip('\ufeff').strip()
        if not value.startswith(('{', '[')):
            value = Path(source).read_text(encoding='utf-8-sig')
        result = json.loads(value)
        if isinstance(result, dict):
            return result
    raise TypeError('需要字典、Series、JSON 对象文本/bytes，或 JSON 文件路径')


@dataclass
class Hardware:
    """values 为模拟概率；document 保留说明、来源及参考量，不直接用参考量生成噪声。"""
    values: dict
    document: dict

    def updated(self, **changes):
        """返回参数副本；不改写配置文件。只允许修改已经存在的参数。"""
        unknown = set(changes) - set(self.values)
        if unknown:
            raise ValueError(f'不存在的参数：{sorted(unknown)}')
        doc = deepcopy(self.document)
        for key, value in changes.items():
            entry = doc['parameters'][key]
            if isinstance(entry, dict):
                entry['value'] = value
            else:
                doc['parameters'][key] = value
        return load_hardware(doc)

    def table(self, used=()):
        """返回参数表；used 是实际使用的参数名序列。"""
        return pd.DataFrame([
            {'parameter': name, 'value': value,
             'usage': '已使用' if name in used else '未使用',
             'meaning': (self.document['parameters'][name].get('meaning', '')
                         if isinstance(self.document['parameters'][name], dict) else '')}
            for name, value in self.values.items()])


def load_hardware(source=None):
    """读取硬件配置。None 用随包演示配置；每项允许数字或 {'value':数字,'meaning':说明}。

    简写 {'p_1q': .001, ...} 也可。模拟概率需在 [0,1]；T1/时长等放 reference_metrics。
    多余概率项保留，是否用于当前实验由实验报告说明。旧 Bell 配置应继续使用旧接口。
    """
    if isinstance(source, Hardware):
        return Hardware(deepcopy(source.values), deepcopy(source.document))
    if source is None:
        source = files('qec_demo').joinpath('defaults/hardware.json').read_text(encoding='utf-8')
    doc = read_object(source)
    if 'parameters' not in doc:
        doc = {'name': 'inline', 'parameters': doc}
    if not isinstance(doc['parameters'], Mapping) or not doc['parameters']:
        raise ValueError('parameters 必须是非空参数字典')
    values = {}
    for name, entry in doc['parameters'].items():
        value = entry.get('value') if isinstance(entry, Mapping) else entry
        if isinstance(value, (bool, np.bool_)) or not np.isscalar(value):
            raise ValueError(f'{name} 需要数值概率')
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{name} 需要数值概率') from exc
        if not np.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f'{name} 必须在 [0,1] 内')
        values[str(name)] = value
    return Hardware(values, doc)
