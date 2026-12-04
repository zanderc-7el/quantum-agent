"""Strict probability-table adapter, not an automatic T1/T2 or tomography fit."""
from copy import deepcopy
import json
from pathlib import Path
import pandas as pd
from ..circuit_editor import prepare_experiment
from ..noise_editor import validate_probability


FIELDS = {'parameter','value','source','unit','category','qubits','site_id','operation_id',
          'gate','round','tick','expected','approximation'}


def read_calibration(source):
    if isinstance(source, list):
        return deepcopy(source)
    path = Path(source)
    if path.suffix.lower() == '.csv':
        # Read strings so a typo cannot silently become NaN or a rounded index.
        return pd.read_csv(path, dtype=str, keep_default_na=False).to_dict('records')
    if path.suffix.lower() == '.json':
        rows = json.loads(path.read_text(encoding='utf-8-sig'))
        if isinstance(rows,list): return rows
    raise ValueError('标定输入需要 CSV、JSON 记录列表或内存 list[dict]')


def apply_calibration(source, rows, *, mode):
    """Bind explicit selectors to named adjustable probability parameters.

    Conflicting/overlapping selections and unexpected match counts are errors.
    Sources are preserved in hardware and edit-plan metadata for replay.
    """
    if mode not in ('legacy','timed'):
        raise ValueError('mode 必须为 legacy/timed')
    draft = prepare_experiment(source)
    sites = draft.noise_sites()
    operations = {r['operation_id']:r for r in draft.document['operations']}
    used, planned, values, reports = set(), [], {}, []
    rows = read_calibration(rows)
    for index, original in enumerate(rows):
        row = {k:v for k,v in original.items() if v is not None and v != ''}
        if set(row)-FIELDS:
            raise ValueError(f'标定第 {index+1} 行包含未知字段 {set(row)-FIELDS}')
        if not {'parameter','value','source','unit','expected'}.issubset(row):
            raise ValueError('标定每行需要 parameter/value/source/unit/expected')
        name = row['parameter']
        if not isinstance(name,str) or not name.isidentifier():
            raise ValueError('标定参数名需要有效标识符')
        if not isinstance(row['source'],str) or not row['source'].strip():
            raise ValueError('标定 source 不能为空')
        if isinstance(row['value'], bool): raise ValueError('概率不能是布尔值')
        value = validate_probability(float(row['value']))
        if name in values and values[name] != value:
            raise ValueError(f'标定参数 {name} 有冲突数值')
        values[name] = value
        selected = sites[sites.enabled].copy()
        selectors = set(row) & {'category','qubits','site_id','operation_id','gate','round','tick'}
        if not selectors:
            raise ValueError('标定必须明确选择位置；不允许隐式覆盖全电路')
        for field in selectors-{'qubits','gate'}:
            val = row[field]
            if field in ('round','tick'):
                if isinstance(val,bool) or str(val) != str(int(val)):
                    raise ValueError(f'{field} 必须为整数')
                val = int(val)
            selected = selected[selected[field] == val]
        if 'qubits' in row:
            val = row['qubits']
            qs = [int(q) for q in val.split(',')] if isinstance(val,str) else val
            if not isinstance(qs,list) or len(set(qs)) != len(qs) or any(isinstance(q,bool) or not isinstance(q,int) or q<0 for q in qs):
                raise ValueError('qubits 需要不同非负整数的列表或逗号分隔字符串')
            selected = selected.loc[selected.qubits.map(lambda s: set(map(int,s.split(',')))==set(qs)).astype(bool)]
        if 'gate' in row:
            selected = selected[selected.operation_id.map(lambda k: operations.get(k,{}).get('name')) == row['gate']]
        expected = row['expected']
        if isinstance(expected,bool) or str(expected) != str(int(expected)) or int(expected) <= 0:
            raise ValueError('expected 必须为正整数，防止位置数量意外改变')
        if len(selected) != int(expected):
            raise ValueError(f'标定第 {index+1} 行命中 {len(selected)} 个位置，预期 {expected}')
        for category in selected.category.unique():
            unit = ('probability_per_idle_reference' if category=='idle' else
                    ('probability_per_measurement_reference' if mode=='timed' else 'probability_per_measurement_window')
                    if category=='measurement_idle' else 'probability_per_operation')
            if row['unit'] != unit:
                raise ValueError(f'{category} 需要 unit={unit}；不自动转换保真度/T1/T2')
        ids = selected.site_id.tolist()
        if used.intersection(ids):
            raise ValueError('标定行选择了重复位置；请合并或明确划分选择范围')
        used.update(ids)
        planned.append((row, ids, value))
        reports.extend(dict(row_index=index+1,site_id=sid,parameter=name,value=value,
            source=row['source'],unit=row['unit'],approximation=row.get('approximation','provided_probability')) for sid in ids)
    for row, ids, value in planned:
        draft.noise.set(site_ids=ids, parameter=row['parameter'], value=value)
    for name, value in values.items():
        provenance = [dict(r) for r,_,_ in planned if r['parameter']==name]
        draft.document['hardware']['parameters'][name] = dict(value=value,
            meaning='位置标定概率；导数针对此概率，不是原始设备量',calibration=provenance)
    draft.document['calibration'] = deepcopy(rows)
    return draft, pd.DataFrame(reports, columns=['row_index','site_id','parameter','value','source','unit','approximation'])
