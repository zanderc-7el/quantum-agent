"""Physical operations and noise sites, with persistent IDs and compact SVG layout."""
from html import escape
import json
from pathlib import Path

from .circuit_editor import prepare_experiment, ANNOTATIONS
from .noise import schedule_idle, load_rules, operation_identity, wait_duration


def _nodes(draft, selected, highlight, include_disabled):
    # Use precisely the same schedule and resolved sites as the noise compiler.
    sites = draft.noise_sites()
    operations = {r['operation_id']: r for r in draft.document['operations']}
    nodes = []
    current_tick = 0
    for index, op in enumerate(schedule_idle(draft.ideal_circuit(), load_rules(draft.document['rules'])).flattened()):
        if op.name == 'TICK':
            current_tick += 1
        if selected is not None and current_tick not in selected:
            continue
        identity = operation_identity(op)
        if identity in operations and op.name not in ANNOTATIONS:
            row = operations[identity]
            nodes.append(dict(id=identity, tick=current_tick, order=index*10+4, qubits=row['qubits'],
                              label='WAIT' if wait_duration(op) is not None else op.name,
                              role_label=f'{wait_duration(op):g} t_ref' if wait_duration(op) is not None else
                              ('inverted record' if any(t.is_inverted_result_target for t in op.targets_copy()) else ''),
                              detail=row, noise=False, enabled=True))
    for row in sites.to_dict('records'):
        if selected is not None and row['tick'] not in selected:
            continue
        if not row['enabled'] and not include_disabled and row['site_id'] not in highlight:
            continue
        label = {'depolarize1': 'DEP1', 'depolarize2': 'DEP2', 'flip': row['axis']+'_ERROR',
                 'pauli1': 'PAULI1', 'pauli2': 'PAULI2'}[row['channel']]
        role = {'idle': 'idle', 'measurement_idle': 'meas idle', 'reset': 'reset'}.get(row['role'], '')
        if row['placement'] == 'record':
            label, role = 'READOUT', 'record flip'
        elif row['source'] == 'added':
            role = row['placement'] + ' op'
        nodes.append(dict(id=row['site_id'], tick=row['tick'], order=row['instruction']*10+
                          (1 if row['placement']=='before' else 6 if row['placement']=='record' else 8),
                          qubits=list(map(int, row['qubits'].split(','))), label=label, role_label=role,
                          detail=row, noise=True, enabled=row['enabled']))
    # Stable ties retain compiler order (default after-noise precedes added after-noise).
    return sorted(nodes, key=lambda r: r['order'])


def _wrap_parameter(value, width=22):
    """Prefer identifier boundaries so q4, r2 and numerical values stay legible."""
    lines = []
    while len(value) > width:
        cut = max(value.rfind('_', 0, width+1), value.rfind('=', 0, width+1)) + 1
        cut = cut or width
        lines.append(value[:cut])
        value = value[cut:]
    return lines + [value]


def _text_lines(node, ids, labels, compact):
    lines = []
    if ids == 'all' or (ids == 'noise') == node['noise']:
        lines.append(node['id'])
    if node['noise'] and labels != 'id':
        row = node['detail']
        param = row['parameter'] or 'constant'
        value = param if labels == 'id_parameter' else _probability_label(row)
        if compact and row['channel'] in ('pauli1', 'pauli2') and labels == 'id_probability':
            # Keep each Pauli=value pair intact instead of wrapping after '='.
            current = ''
            for item in value.replace('; ', ', ').split(', '):
                if current and len(current)+len(item)+2 > 26:
                    lines.append(current)
                    current = ''
                current = current+', '+item if current else item
            if current: lines.append(current)
        else:
            lines.extend(_wrap_parameter(value) if compact else [value])
        if labels == 'id_probability' and 'before' in node:
            before = node['before']
            previous = 'was: '+_probability_label(before) if before is not None else 'new site'
            lines.extend(_wrap_parameter(previous) if compact else [previous])
    return lines


def _probability_label(row):
    """Distinguish the adjustable probability from duration-scaled site noise."""
    if row['channel'] in ('pauli1', 'pauli2'):
        probs = row['pauli_probabilities']
        nonzero = [f'{k}={v:.5g}' for k,v in probs.items() if set(k) != {'I'} and v]
        label = f"total={row['p']:.5g}; " + ', '.join(nonzero)
        if not row['enabled']: label += ' (disabled)'
        return label
    param = row['parameter'] or 'constant'
    reference = row['reference_p'] if row['parameter'] else row['p']
    label = f'{param}={reference:.5g}'
    if not row['enabled']:
        label += ' (disabled)'
    elif abs(reference-row['p']) > 1e-12:
        label += f'; site p={row["p"]:.5g}'
    return label


def _baseline_sites(draft):
    """Resolve original sites using persistent IDs, without changing the draft."""
    baseline = draft.copy()
    baseline.document['operations'] = baseline.document['baseline_operations']
    baseline.document['hardware'] = baseline.document['baseline_hardware']
    baseline.document['noise_overrides'] = {}
    baseline.document['noise_additions'] = []
    return {r['site_id']: r for r in baseline.noise_sites().to_dict('records')}


def _layout(group, qubits, compact):
    """Pack only disjoint wire spans; keep each wire's operation order intact."""
    bands = []
    x = 58
    ticks = sorted({n['tick'] for n in group})
    for tick in ticks:
        if compact:
            # Pack each occupied wire span independently. A wide label on one
            # wire must not widen every other column in the same time slice.
            left = x
            last_right = {q: x+4 for q in qubits}
            for node in (n for n in group if n['tick'] == tick):
                span = [q for q in qubits if min(node['qubits']) <= q <= max(node['qubits'])]
                start = max(last_right[q] for q in span)
                node['x'] = start + node['text_width']/2
                for q in span:
                    last_right[q] = start + node['text_width'] + 8
            x = max(last_right.values()) + 4
            bands.append((tick, left, x-left))
            continue
        last = {q: -1 for q in qubits}
        columns = {}
        for node in (n for n in group if n['tick'] == tick):
            span = [q for q in qubits if min(node['qubits']) <= q <= max(node['qubits'])]
            col = 1 + max(last[q] for q in span)
            for q in span:
                last[q] = col
            columns.setdefault(col, []).append(node)
        left = x
        x += 8 if compact else 25
        for col in sorted(columns):
            members = columns[col]
            pitch = max(n['text_width'] for n in members) + (16 if compact else 40)
            if not compact:
                pitch = max(210, pitch)
            for node in members:
                node['x'] = x + pitch/2
            x += pitch
        x += 8 if compact else 25
        bands.append((tick, left, x-left))
    return bands, x+16


def circuit_ids_svg(source, *, tick=None, ids='all', labels='id_probability', highlight=(),
                    include_disabled=False, compact=True, ticks_per_panel=None):
    """Draw physical gates/sites, omitting detector/observable annotations.

    IDs are never shortened. READOUT is a classical record-flip badge belonging
    to M/MR, not a second quantum operation. Horizontal distance is not duration.
    ticks_per_panel folds selected ticks into panels with repeated wire labels.
    Modified gates/sites always have a red border; explicit selection is orange.
    Default labels show parameter values and, for modified sites, original values.
    Pass labels='id' to retain the ID-only view.
    """
    if ids not in ('all', 'operations', 'noise'):
        raise ValueError('ids 为 all/operations/noise')
    if labels not in ('id', 'id_parameter', 'id_probability'):
        raise ValueError('未知 labels')
    if ticks_per_panel is not None and (isinstance(ticks_per_panel, bool) or not isinstance(ticks_per_panel, int) or ticks_per_panel < 1):
        raise ValueError('ticks_per_panel 必须为正整数或 None')
    draft = prepare_experiment(source)
    changes = draft.changes()
    changed = set(changes.loc[changes.kind != 'parameter', 'id'])
    changed_parameters = set(changes.loc[changes.kind == 'parameter', 'id'])
    sites = draft.noise_sites()
    changed.update(sites.loc[sites.modified | sites.parameter.isin(changed_parameters), 'site_id'])
    highlight = changed if highlight == 'changed' else set([highlight] if isinstance(highlight, str) else highlight)
    selected = None if tick is None else ({tick} if isinstance(tick, int) else set(tick))
    nodes = _nodes(draft, selected, highlight, include_disabled)
    baseline_sites = (_baseline_sites(draft) if labels == 'id_probability'
                      and any(n['noise'] and n['id'] in changed for n in nodes) else {})
    qubits = sorted({q for r in draft.document['operations'] for q in r['qubits']})
    for node in nodes:
        if labels == 'id_probability' and node['noise'] and node['id'] in changed:
            node['before'] = baseline_sites.get(node['id'])
        node['lines'] = _text_lines(node, ids, labels, compact)
        node['display_label'] = node['label'] + (' ['+','.join(map(str, node['qubits']))+']' if len(node['qubits']) > 1 else '')
        node['box_width'] = max(54 if compact else 102, len(node['display_label'])*8+16)
        node['text_width'] = max(node['box_width'], max((len(s)*7.3+8 for s in node['lines']), default=0))
    max_lines = max((len(n['lines']) for n in nodes), default=0)
    row_gap = max(112, 38+14*max_lines)
    # Only the wire carrying a long annotation needs extra space beneath it.
    # This keeps one modified site's before/after label from stretching all rows.
    row_lines = {q: max((len(n['lines']) for n in nodes if n['qubits'][0] == q), default=0)
                 for q in qubits}
    ymap = {}
    y = 40
    for q in qubits:
        ymap[q] = y
        y += max(44, 38+14*row_lines[q]) if compact else row_gap
    ticks = sorted({n['tick'] for n in nodes})
    step = ticks_per_panel or max(1, len(ticks))
    groups = [[n for n in nodes if n['tick'] in ticks[i:i+step]] for i in range(0, len(ticks), step)] or [[]]
    layouts = [_layout(group, qubits, compact) for group in groups]
    panel_height = (ymap[qubits[-1]] + max(32, 34+14*(row_lines[qubits[-1]] if compact else max_lines))
                    if qubits else 40+max(32, 34+14*max_lines))
    width = max(840, *(w for _, w in layouts))
    height = 76 + len(groups)*panel_height
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="circuit-positions" viewBox="0 0 {width:g} {height:g}" width="{width:g}" height="{height:g}">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<style>.circuit-positions text{font-family:Arial,sans-serif;fill:#152536}.circuit-positions .small{font-family:Consolas,monospace;font-size:12px}</style>',
           '<text x="12" y="23" font-size="18">Circuit positions: op = operation, ns = physical noise site</text>',
           '<text x="12" y="43" font-size="12">Red border = modified. Orange = selected. Dashed = disabled. READOUT = record flip in M/MR. Hover for details.</text>',
           '<text x="12" y="60" font-size="12">Physical operations and noise only; detector/observable annotations omitted. Tick spacing is not duration.</text>']
    for panel, (group, (bands, panel_width)) in enumerate(zip(groups, layouts)):
        out.append(f'<g data-panel="{panel}" transform="translate(0,{76+panel*panel_height:g})">')
        for t, left, w in bands:
            bg = '#f5f8fc' if t%2 else '#ffffff'
            out.append(f'<rect x="{left:g}" y="0" width="{w:g}" height="{panel_height-10:g}" fill="{bg}"/>')
            out.append(f'<text x="{left+6:g}" y="15" font-size="12">tick {t}</text>')
        for q, y in ymap.items():
            out.append(f'<text x="10" y="{y+5:g}" font-size="14">q{q}</text><line x1="42" x2="{panel_width-8:g}" y1="{y:g}" y2="{y:g}" stroke="#a5b1bd"/>')
        for node in group:
            xx = node['x']
            ys = [ymap[q] for q in node['qubits']]
            yy = ys[0]
            is_record = node['noise'] and node['detail']['placement'] == 'record'
            modified = node['id'] in changed
            color = '#fff0ce' if node['id'] in highlight else '#f2e9ff' if is_record else '#e7f1ff' if node['noise'] else '#ffffff'
            stroke = '#c62828' if modified else '#d07b00' if node['id'] in highlight else '#506b88'
            stroke_width = 3 if modified else 2 if node['id'] in highlight else 1
            dash = '' if node['enabled'] else ' stroke-dasharray="5 3" opacity="0.55"'
            attrs = dict(id=node['id'], tick=node['tick'], order=node['order'], qubits=','.join(map(str, node['qubits'])),
                         x=f'{xx:g}', y=f'{yy:g}', kind='noise' if node['noise'] else 'operation',
                         modified=str(modified).lower())
            out.append('<g '+' '.join(f'data-{k}="{escape(str(v), quote=True)}"' for k,v in attrs.items())+'>')
            out.append(f'<title>{escape(json.dumps(node["detail"], ensure_ascii=False, default=str))}</title>')
            if len(ys) > 1:
                out.append(f'<line x1="{xx:g}" x2="{xx:g}" y1="{min(ys):g}" y2="{max(ys):g}" stroke="{stroke}" stroke-width="2"{dash}/>')
                for y in ys:
                    out.append(f'<circle cx="{xx:g}" cy="{y:g}" r="4" fill="{stroke}"/>')
            bw = node['box_width']
            bh = 32 if node['role_label'] else 24
            out.append(f'<rect x="{xx-bw/2:g}" y="{yy-bh/2:g}" width="{bw:g}" height="{bh}" rx="{12 if is_record else 3}" fill="{color}" stroke="{stroke}" stroke-width="{stroke_width}"{dash}/>')
            out.append(f'<text x="{xx:g}" y="{yy+(-2 if node["role_label"] else 5):g}" text-anchor="middle" font-size="13">{escape(node["display_label"])}</text>')
            if node['role_label']:
                out.append(f'<text x="{xx:g}" y="{yy+11:g}" text-anchor="middle" font-size="10">{escape(node["role_label"])}</text>')
            if node['lines']:
                tw = node['text_width']
                out.append(f'<rect x="{xx-tw/2:g}" y="{yy+20:g}" width="{tw:g}" height="{14*len(node["lines"]):g}" fill="white" opacity="0.96"/>')
            for line, text in enumerate(node['lines']):
                out.append(f'<text x="{xx:g}" y="{yy+31+line*14:g}" text-anchor="middle" class="small">{escape(text)}</text>')
            out.append('</g>')
        out.append('</g>')
    out.append('</svg>')
    return ''.join(out)


def show_circuit_ids(source, **options):
    from IPython.display import display, HTML
    display(HTML('<div style="overflow:auto;max-height:900px;background:white">'+circuit_ids_svg(source, **options)+'</div>'))


def save_circuit_ids(source, path, **options):
    path = Path(path)
    with path.open('x', encoding='utf8') as f:
        f.write(circuit_ids_svg(source, **options))
    return path
