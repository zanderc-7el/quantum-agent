"""Layer-aware operations used by CircuitDraft.operations.

Local imports avoid a cycle with the editor's record/Stim parsing helpers.
Legacy instruction-level editing remains available in circuit_editor.
"""
from copy import deepcopy
import pandas as pd
import stim


class LayerEditing:
    def _require_structure_edit(self):
        if 'device_timing' in self.draft.document:
            raise ValueError('已应用设备时序；请先在原始草稿编辑门，再重新应用设备时序和局部等待设置')

    def select(self, *, name=None, qubits=None, expected=1, **conditions):
        """Select stable operation IDs, requiring an explicit expected count by default."""
        table = self()
        if name is not None: conditions['name'] = name
        for key, value in conditions.items():
            if key not in table: raise ValueError(f'未知操作字段 {key}')
            table = table[table[key].isin(value if isinstance(value, (list, tuple, set)) else [value])]
        if qubits is not None:
            # Ordered targets: CX control/target must not be exchanged by selection.
            table = table[table.qubits.map(lambda qs: list(qs) == list(qubits))]
        if table.empty or (expected is not None and len(table) != expected):
            raise ValueError(f'操作选择命中 {len(table)} 个，预期 {expected}；请明确 round/tick/ID')
        return table.operation_id.tolist()

    def _bounds(self, anchor):
        i = self._index(anchor)
        ops = self.draft.document['operations']
        if ops[i]['name'] in self.draft.ANNOTATIONS:
            raise ValueError('层锚点必须是物理操作 ID')
        start, end = i, i+1
        while start and ops[start-1]['name'] != 'TICK': start -= 1
        while end < len(ops) and ops[end]['name'] != 'TICK': end += 1
        return start, end

    def layers(self):
        table = self()
        physical = table[~table.name.isin(self.draft.ANNOTATIONS)]
        return pd.DataFrame([
            dict(tick=int(t), operation_ids=rows.operation_id.tolist(),
                 gates=rows.name.tolist(), qubits=sorted({q for qs in rows.qubits for q in qs}))
            for t, rows in physical.groupby('tick', sort=False)
        ])

    def dependencies(self, operation_id):
        """List manually edited/added noise sites anchored to this operation."""
        self._index(operation_id)
        sites = self.draft.noise_sites()
        return sites[(sites.operation_id == operation_id) & sites.modified].copy()

    def _handle_dependencies(self, operation_id, policy):
        if policy not in ('defer', 'error', 'drop'):
            raise ValueError('noise_policy 为 error/drop/defer；defer 仅兼容旧流程')
        if policy == 'defer': return
        rows = self.dependencies(operation_id)
        if not rows.empty and policy == 'error':
            raise ValueError(f'{operation_id} 有局部噪声依赖 {rows.site_id.tolist()}；明确 noise_policy="drop" 或先清理绑定')
        if policy == 'drop':
            self.draft.noise.clear_edit(site_ids=rows.site_id.tolist())

    def _fragment(self, text, cycle, *, unitary=False):
        from .circuit_editor import atomic_instructions, record
        circuit = stim.Circuit(text)
        if any(isinstance(op, stim.CircuitRepeatBlock) for op in circuit):
            raise ValueError('片段需显式展开，不接受 REPEAT')
        atoms = list(atomic_instructions(circuit))
        if not atoms or atoms[0].name == 'TICK' or atoms[-1].name == 'TICK':
            raise ValueError('片段不能为空，且首尾不能是 TICK')
        busy = set()
        for op in atoms:
            if op.name == 'TICK':
                if not busy: raise ValueError('片段不能包含空时间层')
                busy.clear()
                continue
            if op.name in self.draft.ANNOTATIONS or (unitary and not stim.gate_data(op.name).is_unitary):
                raise ValueError('片段仅接受物理操作和 TICK；门替换片段要求全为 Clifford 酉门')
            qs = {t.value for t in op.targets_copy()}
            if busy & qs: raise ValueError(f'片段同一时间片冲突：{op.name} {sorted(qs)}')
            busy.update(qs)
        return [record(op, self.draft._new_id('op'), cycle) for op in atoms]

    def _tick(self, cycle):
        from .circuit_editor import record
        return record(stim.CircuitInstruction('TICK', [], []), self.draft._new_id('op'), cycle)

    def insert_layers(self, anchor, text, *, where='before'):
        """Insert a TICK-separated fragment before/after the WHOLE anchor layer."""
        self._require_structure_edit()
        if where not in ('before', 'after'): raise ValueError('where 为 before/after')
        start, end = self._bounds(anchor)
        cycle = self.draft.document['operations'][self._index(anchor)]['round']
        rows = self._fragment(text, cycle)
        ids = [r['operation_id'] for r in rows if r['name'] != 'TICK']
        with self.draft.transaction():
            index = start if where == 'before' else end
            inserted = rows+[self._tick(cycle)] if where == 'before' else [self._tick(cycle)]+rows
            self.draft.document['operations'][index:index] = inserted
            self._check_schedule()
        return ids

    def insert_in_layer(self, anchor, text):
        """Add disjoint operations to an existing layer; reject resource conflicts."""
        self._require_structure_edit()
        self._bounds(anchor)
        i = self._index(anchor)
        rows = self._fragment(text, self.draft.document['operations'][i]['round'])
        if any(r['name'] == 'TICK' for r in rows): raise ValueError('同层插入不能包含 TICK')
        with self.draft.transaction():
            self.draft.document['operations'][i+1:i+1] = rows
            self._check_schedule()
        return [r['operation_id'] for r in rows]

    def split_layer(self, operation_id):
        """Explicitly insert a barrier immediately BEFORE this physical operation."""
        self._require_structure_edit()
        self._bounds(operation_id)
        i = self._index(operation_id)
        self.draft._checkpoint()
        row = self._tick(self.draft.document['operations'][i]['round'])
        self.draft.document['operations'].insert(i, row)
        return row['operation_id']

    def move_to_layer(self, operation_id, anchor, *, where='in'):
        """Move an operation, retaining its ID and local gate noise bindings.

        where='in' joins the anchor layer; before/after creates a separate layer.
        Existing barriers are retained: no implicit cancellation or rescheduling.
        """
        self._require_structure_edit()
        if where not in ('in','before','after'): raise ValueError('where 为 in/before/after')
        if operation_id == anchor: raise ValueError('不能移动到自身')
        self._bounds(operation_id); self._bounds(anchor)
        with self.draft.transaction():
            ops = self.draft.document['operations']
            row = ops.pop(self._index(operation_id))
            start, end = self._bounds(anchor)
            row['round'] = ops[self._index(anchor)]['round']
            if where == 'in':
                index, rows = self._index(anchor)+1, [row]
            elif where == 'before':
                index, rows = start, [row,self._tick(row['round'])]
            else:
                index, rows = end, [self._tick(row['round']),row]
            ops[index:index] = rows
            self._check_schedule()
            self.draft._noisy()
        return operation_id

    def _check_schedule(self):
        # Enforce layer semantics even for a formerly unticked legacy circuit.
        from .noise import load_rules, validate_schedule
        circuit = self.draft.ideal_circuit()
        circuit.append('TICK')
        validate_schedule(circuit, load_rules(self.draft.document['rules']))

    def replace_block(self, operation_id, text, *, check_equivalent=True, noise_policy='error'):
        """Replace one unitary by a unitary fragment on its original qubits.

        Other gates in the original parallel layer stay together in the first
        replacement layer. They wait during subsequent layers. No hidden optimizer.
        Manual noise dependencies require explicit removal; no arbitrary transfer.
        """
        from .circuit_editor import one_instruction
        self._require_structure_edit()
        if noise_policy not in ('error', 'drop'): raise ValueError('片段替换要求 noise_policy=error/drop')
        i = self._index(operation_id)
        _, end = self._bounds(operation_id)
        old = self.draft.document['operations'][i]
        if not stim.gate_data(old['name']).is_unitary: raise ValueError('片段替换只用于酉门，测量/重置需显式编辑检查定义')
        rows = self._fragment(text, old['round'], unitary=True)
        qubits = {q for row in rows for q in row['qubits']}
        if qubits-set(old['qubits']): raise ValueError('片段只能使用原门比特，其他比特请显式重构时间层')
        if check_equivalent:
            left, right = stim.Circuit(), stim.Circuit(text)
            left.append(one_instruction(old['text']))
            # Equalize tableau width even if a non-equivalent fragment omits a target.
            left.append('I', old['qubits']); right.append('I', old['qubits'])
            if left.to_tableau() != right.to_tableau(): raise ValueError('替换片段与原门的理想 Clifford 变换不等价')
        cut = next((k for k,r in enumerate(rows) if r['name']=='TICK'), len(rows))
        with self.draft.transaction():
            self._handle_dependencies(operation_id, noise_policy)
            ops = self.draft.document['operations']
            # Work on the old layer snapshot so untouched siblings retain order/IDs.
            layer_end = deepcopy(ops[i+1:end])
            ops[i:end] = rows[:cut]+layer_end+rows[cut:]
            self._check_schedule()
            self.draft._noisy()
        return [r['operation_id'] for r in rows if r['name'] != 'TICK']
