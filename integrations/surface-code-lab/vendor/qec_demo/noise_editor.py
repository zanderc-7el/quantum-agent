"""Position identities and noise edit resolution, shared by native and score circuits."""
from copy import deepcopy
import hashlib
import math
import pandas as pd


def site_id(anchor, slot, qubits):
    key = f'{anchor}|{slot}|{tuple(qubits)}'
    return 'ns_' + hashlib.sha256(key.encode()).hexdigest()[:12]


class NoiseContext:
    def __init__(self, document):
        self.document = deepcopy(document)
        self.operations = {r['operation_id']: r for r in document['operations']}
        self.overrides = document.get('noise_overrides', {})
        self.additions = document.get('noise_additions', [])
        self.rows = []
        self.seen = set()
        self.anchor = 'start'
        self.tick = 0
        self.op_id = None
        self.instruction = 0
        self.round = 0

    def enter(self, instruction, index):
        from .noise import operation_identity
        self.instruction = index
        self.op_id = operation_identity(instruction) if instruction.tag.startswith('editor:') else None
        if self.op_id:
            self.round = self.operations[self.op_id]['round']
        if instruction.name == 'TICK':
            self.anchor = self.op_id or f'tick_{index}'
            self.tick += 1

    def resolve(self, parameter, channel, qubits, axis, duration, role, placement, *, added=None):
        anchor = self.op_id or self.anchor
        slot = f'{role}:{placement}'
        identity = added['site_id'] if added else site_id(anchor, slot, qubits)
        row = dict(site_id=identity, operation_id=anchor, round=self.round, tick=self.tick,
                   instruction=self.instruction, qubits=','.join(map(str, qubits)),
                   channel=channel, axis=axis, role=role, category=role if role != 'gate' else
                   ('one_qubit' if channel == 'depolarize1' else 'two_qubit'),
                   placement=placement, parameter=parameter, duration=duration,
                   enabled=True, constant=None, source='default')
        if added:
            row.update({k: v for k,v in added.items() if k not in ('qubits', 'operation_id')})
            row['qubits'] = ','.join(map(str, added['qubits']))
            row['source'] = 'added'
        patch = self.overrides.get(identity, {})
        row.update(deepcopy(patch))
        row['modified'] = bool(patch) or added is not None
        if row['placement'] == 'record' and (row['channel'] != 'flip' or row['axis'] != 'record_flip'):
            raise ValueError('读出错误只能使用 record_flip；物理 Pauli 错误请另外插入')
        self.seen.add(identity)
        self.rows.append(row)
        return row

    def extras(self, placement):
        return [r for r in self.additions if 'after_site_id' not in r
                and r['operation_id'] == self.op_id and r['placement'] == placement]

    def after_site(self, identity):
        return [r for r in self.additions if r.get('after_site_id') == identity]

    def finish(self):
        missing = (set(self.overrides) | {r['site_id'] for r in self.additions}) - self.seen
        if missing:
            raise ValueError(f'编辑目标已失效，请重新选择或撤销：{sorted(missing)}')
        columns=['site_id','operation_id','round','tick','instruction','qubits','channel','axis','role','category',
                 'placement','parameter','duration','enabled','constant','source','modified','reference_p','p']
        if any('pauli_probabilities' in row for row in self.rows):
            columns.append('pauli_probabilities')
        return pd.DataFrame(self.rows,columns=columns)


def validate_probability(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('概率必须是 [0,1] 内的有限数')
    return float(value)


class NoiseEditor:
    def __init__(self, draft):
        self.draft = draft

    def set(self, *, site_ids, parameter=None, value=None, constant=None, channel=None):
        """Rebind selected physical sites. Constants are sampled but not differentiated."""
        ids = [site_ids] if isinstance(site_ids, str) else list(site_ids)
        sites = self.draft.noise_sites().set_index('site_id')
        if not ids or set(ids)-set(sites.index):
            raise ValueError('请选择非空且有效的 site_id')
        if constant is not None and (parameter is not None or value is not None):
            raise ValueError('常量与可调参数不能同时指定')
        if value is not None and parameter is None:
            raise ValueError('修改数值时请显式指定参数名，避免无意修改共享参数')
        patch = {}
        if parameter is not None:
            if not isinstance(parameter, str) or not parameter.strip():
                raise ValueError('参数名不能为空')
            existing = self.draft.document['hardware']['parameters'].get(parameter)
            old = existing.get('value') if isinstance(existing, dict) else existing
            if old is not None and value is not None and old != value:
                raise ValueError('参数已存在且数值不同；修改共享参数请用 draft.set_parameters')
            if value is None and old is None:
                raise ValueError('新参数需要 value')
            value = validate_probability(old if value is None else value)
            patch.update(parameter=parameter, constant=None)
        if constant is not None:
            patch.update(parameter=None, constant=validate_probability(constant))
        if channel:
            ch, axis, width = channel_spec(channel)
            for identity in ids:
                row = sites.loc[identity]
                if row.placement == 'record' or len(row.qubits.split(',')) != width:
                    raise ValueError('通道宽度或测量记录位置不匹配')
            patch.update(channel=ch, axis=axis)
        self.draft._checkpoint()
        if parameter is not None:
            self.draft.document['hardware']['parameters'][parameter] = value
        for identity in ids:
            self.draft.document['noise_overrides'].setdefault(identity, {}).update(patch)
        return ids

    def disable(self, *, site_ids):
        return self._enable(site_ids, False)

    def enable(self, *, site_ids):
        return self._enable(site_ids, True)

    def _enable(self, ids, enabled):
        ids = [ids] if isinstance(ids, str) else list(ids)
        known = set(self.draft.noise_sites().site_id)
        if not ids or set(ids)-known:
            raise ValueError('请选择有效的 site_id')
        self.draft._checkpoint()
        for identity in ids:
            self.draft.document['noise_overrides'].setdefault(identity, {})['enabled'] = enabled

    def remove(self, *, site_ids):
        """删除默认通道采用禁用；新增通道也保留记录以便恢复。"""
        return self.disable(site_ids=site_ids)

    def clear_edit(self, *, site_ids):
        ids = [site_ids] if isinstance(site_ids, str) else list(site_ids)
        self.draft._checkpoint()
        for identity in ids:
            self.draft.document['noise_overrides'].pop(identity, None)
            self.draft.document['noise_additions'] = [r for r in self.draft.document['noise_additions'] if r['site_id'] != identity]

    def add(self, *, qubits, channel, parameter=None, value=None, constant=None, after=None, before=None, category='extra'):
        if (after is None) == (before is None):
            raise ValueError('恰好指定 before 或 after 一个操作 ID')
        anchor = after if after is not None else before
        ops = self.draft.operations().set_index('operation_id')
        if anchor not in ops.index or ops.loc[anchor, 'name'] in self.draft.ANNOTATIONS:
            raise ValueError('新增噪声必须锚定实际物理操作')
        ch, axis, width = channel_spec(channel)
        qubits = list(qubits)
        known = set(q for r in self.draft.document['operations'] for q in r['qubits'])
        if len(qubits) != width or len(set(qubits)) != width or any(q not in known for q in qubits):
            raise ValueError('作用比特必须存在且符合通道宽度')
        if (parameter is None) == (constant is None):
            raise ValueError('指定可调 parameter 或 constant，二选一')
        if parameter is not None:
            if not isinstance(parameter, str) or not parameter.strip():
                raise ValueError('参数名不能为空')
            if value is None: raise ValueError('新通道需要 value')
            value = validate_probability(value)
            existing = self.draft.document['hardware']['parameters'].get(parameter)
            old = existing.get('value') if isinstance(existing, dict) else existing
            if old is not None and old != value:
                raise ValueError('已有参数数值不同，请更换参数名或显式修改共享参数')
        if constant is not None: constant = validate_probability(constant)
        self.draft._checkpoint()
        identity = self.draft._new_id('ns')
        if parameter is not None: self.draft.document['hardware']['parameters'][parameter] = value
        self.draft.document['noise_additions'].append(dict(site_id=identity, operation_id=anchor,
            qubits=qubits, channel=ch, axis=axis, role='extra', category=category,
            parameter=parameter, constant=constant, placement='after' if after is not None else 'before', duration=1.))
        return identity


def channel_spec(name):
    table = {'DEPOLARIZE1': ('depolarize1','X',1), 'DEPOLARIZE2': ('depolarize2','X',2),
             'X_ERROR': ('flip','X',1), 'Y_ERROR': ('flip','Y',1), 'Z_ERROR': ('flip','Z',1)}
    if name not in table: raise ValueError(f'目前支持 {list(table)}')
    return table[name]
