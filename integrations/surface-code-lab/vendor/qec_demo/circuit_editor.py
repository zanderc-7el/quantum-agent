"""Editable, serializable circuit snapshots with explicit physical noise sites.

Edits affect drafts only. compile() returns a detached Experiment snapshot.
"""
from copy import deepcopy
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import uuid
import pandas as pd
import stim
from .noise_editor import NoiseEditor, validate_probability
from .circuit_layers import LayerEditing

ANNOTATIONS = {'TICK','QUBIT_COORDS','SHIFT_COORDS','DETECTOR','OBSERVABLE_INCLUDE'}
MEASUREMENTS = {'M','MX','MY','MR','MRX','MRY'}


def one_instruction(text):
    circuit = stim.Circuit(text)
    if len(circuit) != 1 or isinstance(circuit[0], stim.CircuitRepeatBlock):
        raise ValueError('每次编辑请提供一个明确的操作，不接受重复块')
    return circuit[0]


def atomic_instructions(circuit):
    for op in circuit.flattened():
        if op.name in ANNOTATIONS:
            yield op
            continue
        data = stim.gate_data(op.name)
        if op.name not in MEASUREMENTS | {'R','RX','RY'} and not data.is_unitary:
            raise ValueError('草稿输入必须是无噪声 Clifford 电路')
        if any(not t.is_qubit_target for t in op.targets_copy()):
            raise ValueError('暂不支持经典反馈或组合 Pauli 目标')
        width = 2 if data.is_two_qubit_gate else 1
        if not (data.is_single_qubit_gate or data.is_two_qubit_gate):
            raise ValueError(f'编辑器暂不支持 {op.name}')
        targets = op.targets_copy()
        for i in range(0, len(targets), width):
            yield stim.CircuitInstruction(op.name, targets[i:i+width], op.gate_args_copy(), tag=op.tag)


def record(op, identity, cycle):
    return dict(operation_id=identity, text=str(op), name=op.name,
                qubits=[t.value for t in op.targets_copy() if t.is_qubit_target],
                round=cycle, measurement_refs={},
                measurement_id='m_'+identity if op.name in MEASUREMENTS else None)


class OperationEditor(LayerEditing):
    def __init__(self, draft): self.draft = draft

    def __call__(self):
        rows, tick = [], 0
        for r in self.draft.document['operations']:
            row = deepcopy(r)
            if row['name'] == 'TICK': tick += 1
            row['tick'] = tick
            rows.append(row)
        return pd.DataFrame(rows)

    def _index(self, identity):
        for i,r in enumerate(self.draft.document['operations']):
            if r['operation_id'] == identity: return i
        raise ValueError(f'未知操作 ID：{identity}')

    def replace(self, operation_id, text, *, noise_policy='defer'):
        self._require_structure_edit()
        i = self._index(operation_id)
        op = self._physical(text)
        old = self.draft.document['operations'][i]
        new = record(op, operation_id, old['round'])
        with self.draft.transaction():
            self._handle_dependencies(operation_id, noise_policy)
            self.draft.document['operations'][i] = new
            if noise_policy != 'defer': self.draft._noisy()
        return operation_id

    def remove(self, operation_id, *, noise_policy='defer'):
        self._require_structure_edit()
        i = self._index(operation_id)
        with self.draft.transaction():
            self._handle_dependencies(operation_id, noise_policy)
            self.draft.document['operations'].pop(i)

    @staticmethod
    def _physical(text):
        op = one_instruction(text)
        atoms = list(atomic_instructions(stim.Circuit(text)))
        if len(atoms) != 1 or op.name in ANNOTATIONS:
            raise ValueError('需要一个单比特操作或一个双比特门；时间片请用 new_tick')
        return op

    def insert_before(self, operation_id, text, *, new_tick=False):
        return self._insert(operation_id, text, False, new_tick)

    def insert_after(self, operation_id, text, *, new_tick=False):
        return self._insert(operation_id, text, True, new_tick)

    def move_before(self, operation_id, anchor, *, new_tick=False):
        return self._move(operation_id, anchor, False, new_tick)

    def move_after(self, operation_id, anchor, *, new_tick=False):
        return self._move(operation_id, anchor, True, new_tick)

    def _move(self, identity, anchor, after, new_tick):
        self._require_structure_edit()
        if identity==anchor: raise ValueError('不能移动到自身')
        i=self._index(identity); j=self._index(anchor)
        if self.draft.document['operations'][i]['name'] in ANNOTATIONS:
            raise ValueError('移动接口仅用于物理操作')
        self.draft._checkpoint()
        row=self.draft.document['operations'].pop(i)
        j=self._index(anchor)
        row['round']=self.draft.document['operations'][j]['round']
        records=[row]
        if new_tick:
            records.insert(0,record(stim.CircuitInstruction('TICK',[],[]),self.draft._new_id('op'),row['round']))
            records.append(record(stim.CircuitInstruction('TICK',[],[]),self.draft._new_id('op'),row['round']))
        self.draft.document['operations'][j+int(after):j+int(after)]=records
        return identity

    def _insert(self, anchor, text, after, new_tick):
        self._require_structure_edit()
        i = self._index(anchor)
        cycle = self.draft.document['operations'][i]['round']
        op = self._physical(text)
        self.draft._checkpoint()
        identity = self.draft._new_id('op')
        records = [record(op, identity, cycle)]
        if new_tick:
            records.insert(0, record(stim.CircuitInstruction('TICK',[],[]),self.draft._new_id('op'),cycle))
            records.append(record(stim.CircuitInstruction('TICK',[],[]),self.draft._new_id('op'),cycle))
        self.draft.document['operations'][i+int(after):i+int(after)] = records
        return identity

    def set_check(self, operation_id, measurement_ids):
        """Explicitly replace a DETECTOR/OBSERVABLE's symbolic measurement references."""
        self._require_structure_edit()
        i = self._index(operation_id)
        row = self.draft.document['operations'][i]
        if row['name'] not in ('DETECTOR','OBSERVABLE_INCLUDE'):
            raise ValueError('set_check 只用于 DETECTOR 或 OBSERVABLE_INCLUDE')
        known = {r['measurement_id'] for r in self.draft.document['operations'] if r['measurement_id']}
        refs = list(measurement_ids)
        if not refs or set(refs)-known: raise ValueError('测量 ID 不存在或为空')
        self.draft._checkpoint()
        old = one_instruction(row['text'])
        row['text'] = str(stim.CircuitInstruction(old.name, [stim.target_rec(-1)]*len(refs), old.gate_args_copy()))
        row['measurement_refs'] = {str(k):m for k,m in enumerate(refs)}


class CircuitDraft:
    ANNOTATIONS = ANNOTATIONS

    def __init__(self, document):
        if document.get('schema') != 'qec_edit_v1': raise ValueError('未知编辑档案版本')
        self.document = deepcopy(document)
        self._undo = []
        self.undo_limit = 50
        self._transaction_depth = 0
        self._noise_cache = None
        self.noise = NoiseEditor(self)
        self.operations = OperationEditor(self)

    @classmethod
    def from_experiment(cls, experiment):
        if experiment.edit_plan is not None:
            return cls(experiment.edit_plan)
        ops, measurements = [], []
        namespace = hashlib.sha256(str(experiment.ideal_circuit).encode()).hexdigest()[:6]
        cycle, pending, initial = 1, False, True
        for i,op in enumerate(atomic_instructions(experiment.ideal_circuit)):
            if op.name == 'TICK':
                initial = False
                if pending: cycle += 1; pending = False
            r = record(op, f'op_{namespace}_{i:04d}', 0 if initial else min(cycle,experiment.spec.get('rounds',cycle)))
            for j,t in enumerate(op.targets_copy()):
                if t.is_measurement_record_target:
                    if not 0 <= len(measurements)+t.value < len(measurements):
                        raise ValueError('输入电路的测量引用无效')
                    r['measurement_refs'][str(j)] = measurements[t.value]
            if r['measurement_id']: measurements.append(r['measurement_id'])
            if op.name.startswith('MR'): pending = True
            ops.append(r)
        document = dict(schema='qec_edit_v1', name=experiment.name, spec=deepcopy(experiment.spec),
            hardware=deepcopy(experiment.hardware.document), rules=experiment.noisy.rules.to_dict(),
            decoder=experiment.decoder.kind, operations=ops, noise_overrides={}, noise_additions=[],
            baseline_ideal=str(experiment.ideal_circuit), baseline_hardware=deepcopy(experiment.hardware.document))
        document['baseline_operations'] = deepcopy(ops)
        return cls(document)

    def _checkpoint(self):
        self._noise_cache = None
        if not self._transaction_depth:
            self._undo.append(deepcopy(self.document))
            del self._undo[:-self.undo_limit]

    @contextmanager
    def transaction(self, *, validate=False):
        """Batch edits into one undo point; roll back the batch on failure."""
        snapshot = deepcopy(self.document)
        undo = list(self._undo)
        self._checkpoint()
        self._transaction_depth += 1
        try:
            yield self
            if validate:
                self.validate()
        except Exception:
            self.document, self._undo = snapshot, undo
            self._noise_cache = None
            raise
        finally:
            self._transaction_depth -= 1

    def insert_wait(self, *, before=None, after=None, duration=1.):
        """Insert a dedicated waiting layer for all qubits already active there."""
        self.operations._require_structure_edit()
        import math
        if (before is None) == (after is None) or isinstance(duration, bool) or not math.isfinite(duration) or duration <= 0:
            raise ValueError('指定一个 before/after 操作和有限正 duration')
        if self.document['rules'].get('idle') is None:
            raise ValueError('显式等待需要启用 rules.idle')
        anchor = before if before is not None else after
        index = self.operations._index(anchor) + int(after is not None)
        active = sorted({q for r in self.document['operations'][:index] if r['name'] not in ANNOTATIONS for q in r['qubits']})
        if not active:
            raise ValueError('该位置尚未启用比特，不能插入等待')
        cycle = self.document['operations'][self.operations._index(anchor)]['round']
        rows = [record(stim.CircuitInstruction('TICK', [], []), self._new_id('op'), cycle)]
        for q in active:
            rows.append(record(stim.CircuitInstruction('I', [q], [], tag=f'qec_wait_duration={float(duration)}'), self._new_id('op'), cycle))
        ids = [r['operation_id'] for r in rows[1:]]
        rows.append(record(stim.CircuitInstruction('TICK', [], []), self._new_id('op'), cycle))
        self._checkpoint()
        self.document['operations'][index:index] = rows
        return ids
    def _new_id(self, prefix): return prefix+'_'+uuid.uuid4().hex[:12]

    def undo(self):
        if not self._undo: raise ValueError('没有可撤销的编辑')
        self.document = self._undo.pop()
        self._noise_cache = None

    def copy(self): return CircuitDraft(self.document)

    def set_parameters(self, **values):
        from .hardware import load_hardware
        updated = load_hardware(self.document['hardware']).updated(**values)
        self._checkpoint()
        self.document['hardware'] = updated.document

    def parameter_table(self):
        from .hardware import load_hardware
        sites = self.noise_sites()
        used = sites.loc[sites.enabled, 'parameter'].dropna().unique() if len(sites) else ()
        return load_hardware(self.document['hardware']).table(used)

    def ideal_circuit(self):
        from .noise import wait_duration
        circuit, measurements = stim.Circuit(), {}
        count = 0
        for r in self.document['operations']:
            op = one_instruction(r['text'])
            targets = op.targets_copy()
            for j,reference in r['measurement_refs'].items():
                if reference not in measurements:
                    raise ValueError(f"{r['operation_id']} 引用已删除或尚未执行的测量 {reference}；请修正检查定义")
                targets[int(j)] = stim.target_rec(measurements[reference]-count)
            duration = wait_duration(op)
            tag = 'editor:'+r['operation_id'] + (f'|qec_wait_duration={duration}' if duration is not None else '')
            circuit.append(op.name,targets,op.gate_args_copy(),tag=tag)
            if r['measurement_id']:
                measurements[r['measurement_id']] = count
                count += 1
        return circuit

    def _noisy(self):
        from .noise import add_noise
        key = self.fingerprint()  # Also detects direct edits to the public document.
        if self._noise_cache is None or self._noise_cache[0] != key:
            self._noise_cache = (key, add_noise(self.ideal_circuit(), self.document['hardware'],self.document['rules'],edit_plan=self.document))
        return self._noise_cache[1]

    def noise_sites(self): return self._noisy().sites.copy(deep=True)

    def select_noise(self, *, expected=None, qubits=None, qubit_match='exact', **conditions):
        table = self.noise_sites()
        for key,value in conditions.items():
            if key not in table: raise ValueError(f'未知筛选字段 {key}')
            table = table[table[key].isin(value if isinstance(value,(list,tuple,set)) else [value])]
        if qubits is not None:
            desired = set(qubits)
            if qubit_match not in ('exact','contains'): raise ValueError('qubit_match 为 exact/contains')
            table = table[table.qubits.map(lambda q: set(map(int,q.split(','))) == desired if qubit_match=='exact'
                                           else desired.issubset(set(map(int,q.split(',')))))]
        if not len(table) or (expected is not None and len(table)!=expected):
            raise ValueError(f'选择命中 {len(table)} 个位置，预期 {expected or "至少一个"}')
        return table.site_id.tolist()

    def describe_site(self, identity):
        noisy = self._noisy()
        row = noisy.sites[noisy.sites.site_id == identity]
        if row.empty: raise ValueError('未知位置 ID')
        return dict(site=row.iloc[0].to_dict(), events=noisy.events[noisy.events.site_id==identity].copy())

    def changes(self):
        changes = []
        before = {r['operation_id']:r for r in self.document.get('baseline_operations',[])}
        after = {r['operation_id']:r for r in self.document['operations']}
        old_order = {r['operation_id']:i for i,r in enumerate(self.document.get('baseline_operations',[]))}
        new_order = {r['operation_id']:i for i,r in enumerate(self.document['operations'])}
        for key in before.keys() | after.keys():
            if before.get(key) != after.get(key):
                changes.append(dict(kind='operation', id=key, before=before.get(key), after=after.get(key)))
            elif old_order.get(key) != new_order.get(key):
                changes.append(dict(kind='operation_position', id=key, before=old_order.get(key), after=new_order.get(key)))
        old = self.document.get('baseline_hardware',{}).get('parameters',{})
        for key,value in self.document['hardware']['parameters'].items():
            if old.get(key)!=value: changes.append(dict(kind='parameter',id=key,before=old.get(key),after=value))
        for key,value in self.document['noise_overrides'].items():
            changes.append(dict(kind='noise_override',id=key,before='default',after=deepcopy(value)))
        for row in self.document['noise_additions']:
            changes.append(dict(kind='noise_addition',id=row['site_id'],before=None,after=deepcopy(row)))
        return pd.DataFrame(changes,columns=['kind','id','before','after'])

    def validate(self):
        """Validate references and deterministic checks, without claiming logical equivalence."""
        ideal = self.ideal_circuit()
        if not ideal.num_detectors or not ideal.num_observables:
            raise ValueError('需要 DETECTOR 和 OBSERVABLE_INCLUDE')
        from .noise import validate_schedule, load_rules
        validate_schedule(ideal, load_rules(self.document['rules']))
        ideal.detector_error_model()
        noisy = self._noisy()
        if noisy.diff_unavailable: raise ValueError(noisy.diff_unavailable)
        return dict(valid=True, operations=sum(r['name'] not in ANNOTATIONS for r in self.document['operations']),
                    noise_sites=int(noisy.sites.enabled.sum()), independent_events=len(noisy.events),
                    checks=dict(references=True, schedule=True, deterministic_checks=True,
                                noise_bindings=True, logical_equivalence='not_checked', distance='not_checked'),
                    note='检查确定性已验证；门编辑后的逻辑功能和码距需单独验证')

    def compile(self):
        from .experiments import build_experiment
        self.validate()
        exp = build_experiment(self.ideal_circuit(), hardware=self.document['hardware'], rules=self.document['rules'],
                              name=self.document['name'], decoder=self.document['decoder'],edit_plan=self.document)
        exp.spec = deepcopy(self.document['spec'])
        exp.spec['circuit_modified'] = self.document['operations'] != self.document.get('baseline_operations', self.document['operations'])
        exp.spec['distance_verified'] = False
        exp.edit_plan['spec'] = deepcopy(exp.spec)
        return exp

    def save(self, path):
        path = Path(path)
        with path.open('x',encoding='utf8') as f:
            json.dump(self.document,f,ensure_ascii=False,indent=2,allow_nan=False)
        return path

    @classmethod
    def load(cls, path): return cls(json.loads(Path(path).read_text(encoding='utf-8-sig')))

    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.document,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def prepare_experiment(source, *, case_index=0):
    """Prepare from an Experiment, a saved edit plan, or an existing experiment config."""
    from .experiments import Experiment
    from .workflow import load_config
    if isinstance(source, CircuitDraft): return source.copy()
    if isinstance(source, Experiment): return CircuitDraft.from_experiment(source)
    if isinstance(source, dict):
        document=source
    else:
        document=json.loads(Path(source).read_text(encoding='utf-8-sig'))
    if document.get('schema')=='qec_edit_v1': return CircuitDraft(document)
    _,cases,_ = load_config(source)
    return CircuitDraft.from_experiment(cases[case_index])
