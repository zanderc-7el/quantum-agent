"""Exact one/two-qubit categorical Pauli channels with a fixed baseline decoder.

Public entry point: prepare_pauli_noise(base, targets). All probabilities describe
one occurrence at the selected physical site, after any timing transformation.
The selected channel is REPLACED, not composed with the original channel.
"""
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
import json
import math
import numbers
from html import escape

import numpy as np
import pandas as pd

from .circuit_editor import prepare_experiment
from .local_noise_study import LocalNoisePlan
from .noise import add_noise


class PauliChannel:
    """Mutually exclusive Pauli outcomes; omitted identity gets the remainder.

    Keys are uppercase X/Y/Z or IX/XY/.../ZZ. Omitted nonidentity entries are zero.
    If I/II is supplied explicitly, the complete distribution must sum to one.
    The two-qubit ordering is first target, then second target (never sorted).
    """

    def __init__(self, probabilities):
        if not isinstance(probabilities, Mapping) or not probabilities:
            raise ValueError('probabilities 必须为非空 Pauli 概率字典')
        keys = list(probabilities)
        if any(not isinstance(k, str) or len(k) not in (1, 2) or
               any(c not in 'IXYZ' for c in k) for k in keys):
            raise ValueError('Pauli 键必须为大写 I/X/Y/Z 或双比特组合，例如 IX、ZZ')
        widths = {len(k) for k in keys}
        if len(widths) != 1:
            raise ValueError('同一通道不能混用单比特与双比特 Pauli 键')
        self.width = widths.pop()
        values = {}
        for k,v in probabilities.items():
            if isinstance(v, (bool, np.bool_)) or not isinstance(v, numbers.Real) or not math.isfinite(v) or not 0 <= v <= 1:
                raise ValueError(f'{k} 概率必须为 [0,1] 内的有限实数')
            values[k] = float(v)
        identity = 'I' * self.width
        total = math.fsum(v for k,v in values.items() if k != identity)
        # No rescaling: even a small genuine overflow is an invalid input.
        if total > 1:
            raise ValueError('非恒等 Pauli 概率之和不能超过 1')
        if identity in values and not math.isclose(math.fsum(values.values()), 1., rel_tol=0, abs_tol=1e-12):
            raise ValueError('显式提供 I/II 时，全部概率之和必须为 1')
        values[identity] = 1. - total
        self._probabilities = {''.join(p): values.get(''.join(p), 0.)
                               for p in product('IXYZ', repeat=self.width)}

    @property
    def probabilities(self):
        return self._probabilities.copy()

    @property
    def error_probability(self):
        return math.fsum(self.stim_arguments)

    @property
    def stim_arguments(self):
        return [v for k,v in self._probabilities.items() if k != 'I'*self.width]

    @classmethod
    def from_matrix(cls, matrix):
        """1x4 (or length 4) for one qubit; 4x4 for two; both include I/II."""
        array = np.asarray(matrix, dtype=object)
        if array.shape in ((4,), (1,4)):
            keys = list('IXYZ')
        elif array.shape == (4,4):
            keys = [''.join(p) for p in product('IXYZ', repeat=2)]
        else:
            raise ValueError('概率矩阵形状必须为 (4,)、(1,4) 或 (4,4)，包含 I/II')
        return cls(dict(zip(keys, array.flatten())))

    def matrix(self, qubits=None):
        """Return a labeled probability table (not a density/process matrix)."""
        qubits = list(range(self.width)) if qubits is None else list(qubits)
        if len(qubits) != self.width:
            raise ValueError('qubits 数量与 Pauli 通道不匹配')
        values = list(self._probabilities.values())
        if self.width == 1:
            return pd.DataFrame([values], index=[f'q{qubits[0]}'], columns=list('IXYZ'))
        return pd.DataFrame(np.array(values).reshape(4,4),
                            index=pd.Index(list('IXYZ'), name=f'q{qubits[0]} (first)'),
                            columns=pd.Index(list('IXYZ'), name=f'q{qubits[1]} (second)'))


def load_pauli_targets(path):
    """Read a JSON target list; selection/width validation occurs at prepare time."""
    targets = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(targets, list):
        raise ValueError('Pauli 配置文件顶层必须为 TARGETS 列表')
    return targets


def save_pauli_targets(targets, path):
    """Save notebook settings without overwriting an existing configuration."""
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(targets, f, ensure_ascii=False, indent=2, allow_nan=False)
    return Path(path)


def _site_channel(row):
    width = len(row['qubits'].split(','))
    if not row['enabled']:
        return PauliChannel({'I'*width: 1.})
    if row['channel'] in ('pauli1', 'pauli2'):
        return PauliChannel(row['pauli_probabilities'])
    if row['channel'] == 'flip' and row['axis'] in 'XYZ':
        return PauliChannel({row['axis']: row['p']})
    if row['channel'] in ('depolarize1', 'depolarize2'):
        return PauliChannel({''.join(p): row['p']/(4**width-1)
                             for p in product('IXYZ', repeat=width) if ''.join(p) != 'I'*width})
    raise ValueError('该位置不是可替换的物理 Pauli 通道')


def _compile_fixed(base, document):
    # Deliberately bypass decoder fitting to the new channel. In particular,
    # do not request approximate_disjoint_errors just to build a matching graph.
    draft = prepare_experiment(document)
    ideal = draft.ideal_circuit()
    if str(ideal) != str(prepare_experiment(base).ideal_circuit()):
        raise ValueError('自定义噪声研究不允许修改理想电路结构')
    noisy = add_noise(ideal, document['hardware'], document['rules'], edit_plan=document)
    return replace(base, ideal_circuit=ideal, noisy=noisy, score_model=None,
                   diff_status='分类梯度请使用 run_noise_diff 或 run_local_noise(run_diff=True)；不使用旧独立事件 score_model',
                   edit_plan=deepcopy(document), spec=deepcopy(base.spec))


@dataclass
class PauliNoisePlan(LocalNoisePlan):
    custom_pauli = True

    def at_fraction(self, fraction):
        """Convex interpolation of complete distributions; keep decoder fixed."""
        if isinstance(fraction, bool) or not np.isfinite(fraction) or not 0 <= fraction <= 1:
            raise ValueError('fraction 必须为 [0,1] 内的有限数')
        if fraction == 0: return self.before
        if fraction == 1: return self.after
        document = deepcopy(self.after.edit_plan)
        for row in self.changes.to_dict('records'):
            before, after = row['old_probabilities'], row['new_probabilities']
            probabilities = {k: (1-fraction)*before[k]+fraction*after[k] for k in before if set(k) != {'I'}}
            channel = PauliChannel(probabilities)
            document['noise_overrides'][row['site_id']]['pauli_probabilities'] = channel.probabilities
        return _compile_fixed(self.original, document)


def prepare_pauli_noise(base, targets):
    """Replace selected physical channels, returning a run_local_noise plan.

    Each target has selector, probabilities, and (for two qubits) qubit_order.
    qubit_order must equal the actual ordered site targets; selectors themselves
    use unordered exact qubit matching. Record-flip measurements are excluded.
    All probabilities are actual per-occurrence probabilities, also for idle;
    no reference-duration scaling is applied to these custom tables.
    """
    if not isinstance(targets, (list, tuple)) or not targets:
        raise ValueError('至少指定一个 Pauli 目标')
    draft = prepare_experiment(base)
    sites = draft.noise_sites().set_index('site_id')
    seen, records = set(), []
    for target in targets:
        if not isinstance(target, dict) or set(target)-{'selector','probabilities','qubit_order'} or not {'selector','probabilities'} <= set(target):
            raise ValueError('Pauli 目标需要 selector、probabilities，可选 qubit_order')
        channel = PauliChannel(target['probabilities'])
        for identity in draft.select_noise(**target['selector']):
            if identity in seen:
                raise ValueError('目标位置重复：'+identity)
            seen.add(identity)
            row = sites.loc[identity]
            qubits = list(map(int, row.qubits.split(',')))
            if row.placement == 'record':
                raise ValueError('读出记录翻转不是物理 Pauli 通道，请选择 gate/reset/idle 等位置')
            if not row.enabled:
                raise ValueError('请选择已启用的位置；第一版仅替换现有通道')
            if channel.width != len(qubits):
                raise ValueError('Pauli 概率表与目标位置比特数不匹配')
            order = target.get('qubit_order')
            if (len(qubits) == 2 and order is None) or (order is not None and list(order) != qubits):
                raise ValueError(f'{identity} 的实际顺序为 {qubits}；请显式设置 qubit_order={qubits}')
            old = _site_channel(row)
            patch = draft.document['noise_overrides'].setdefault(identity, {})
            patch.update(channel=f'pauli{channel.width}', axis='', parameter=None,
                         constant=None, pauli_probabilities=channel.probabilities)
            records.append(dict(site_id=identity, round=int(row['round']), tick=int(row.tick),
                                qubits=row.qubits, role=row.role, old_channel=row.channel,
                                new_channel=f'pauli{channel.width}', old_p=old.error_probability,
                                new_p=channel.error_probability, old_probabilities=old.probabilities,
                                new_probabilities=channel.probabilities))
    after = _compile_fixed(base, draft.document)
    return PauliNoisePlan(base, base, after, pd.DataFrame(records))


def pauli_noise_tables(plan):
    """Machine-readable before/after/delta matrices for every selected site."""
    result = {}
    for row in plan.changes.to_dict('records'):
        qubits = list(map(int, row['qubits'].split(',')))
        before = PauliChannel(row['old_probabilities']).matrix(qubits)
        after = PauliChannel(row['new_probabilities']).matrix(qubits)
        result[row['site_id']] = dict(before=before, after=after, delta=after-before)
    return result


def pauli_noise_html(plan):
    """Standalone notebook HTML; no optional pandas Styler/Jinja dependency."""
    matrices = pauli_noise_tables(plan)
    out = ['<div style="font-family: sans-serif; overflow-x: auto;">']
    for row in plan.changes.to_dict('records'):
        tables = matrices[row['site_id']]
        title = (f"{row['site_id']} | round={row['round']}, tick={row['tick']}, "
                 f"qubits=[{row['qubits']}] | 总错误概率: {row['old_p']:.6g} → {row['new_p']:.6g}")
        out += [f'<p><b>{escape(title)}</b></p>', '<div style="display:flex; flex-wrap:wrap; gap:18px;">']
        for stage, frame in tables.items():
            label = {'before':'修改前 before', 'after':'修改后 after', 'delta':'差值 delta = after − before'}[stage]
            out.append('<div><b>'+label+'</b>')
            if frame.index.name:
                out.append('<p style="margin:4px 0;">行：'+escape(frame.index.name)+'；列：'+escape(frame.columns.name)+'</p>')
            out.append('<table style="border-collapse:collapse; margin:6px 0 14px;"><thead><tr><th></th>')
            out.extend(f'<th style="padding:5px 9px;">{escape(str(k))}</th>' for k in frame.columns)
            out.append('</tr></thead><tbody>')
            for index in frame.index:
                out.append(f'<tr><th style="padding:5px 9px;">{escape(str(index))}</th>')
                for col in frame.columns:
                    changed = abs(tables['delta'].loc[index,col]) > 1e-14
                    border = '2px solid #c62828' if changed else '1px solid #bbb'
                    value = frame.loc[index,col]
                    number = f'{value:+.6g}' if stage == 'delta' else f'{value:.6g}'
                    out.append(f'<td style="border: {border}; padding:5px 9px; text-align:right; font-variant-numeric:tabular-nums;">{number}</td>')
                out.append('</tr>')
            out.append('</tbody></table></div>')
        out.append('</div>')
    out.append('</div>')
    return ''.join(out)


def show_pauli_noise(plan):
    """Notebook preview: labeled probability matrices, red changed entries."""
    from IPython.display import HTML, display
    display(HTML(pauli_noise_html(plan)))
    return pauli_noise_tables(plan)
