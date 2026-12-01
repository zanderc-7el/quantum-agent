"""Stand-alone HTML report and reproducible exports for an offline job."""
import csv
from html import escape
from io import StringIO
import json
import math

from .common import APIError


def _cell(value):
    if value is None:
        return '—'
    if type(value) is float:
        return format(value, '.8g')
    return escape(str(value))


METRICS = {
    'predictedPeriod': '预测周期', 'measuredPeriod': '复测周期', 'periodBias': '周期差（复测减预测）',
    'predictedPiAmplitude': '预测 π 幅度', 'measuredPiAmplitude': '复测 π 幅度',
    'projectedContrast': '读出投影对比度', 'meanBias': '残差均值', 'rmse': 'RMSE',
    'plannedCount': '计划点数', 'comparableCount': '可比较点数（均值和 RMSE 分母）',
    'missingCount': '缺点数', 'excludedCount': '排除点数',
}


def _chart(rows, columns, label):
    if not rows:
        return ''
    values = [r[k] for r in rows for k, _ in columns if isinstance(r.get(k), (int, float))]
    if not values:
        return ''
    low, high = min(values), max(values)
    x0, x1 = rows[0]['coordinate'], rows[-1]['coordinate']
    paths = []
    palette = ('#086a88', '#be5207')
    for j, (field, name) in enumerate(columns):
        commands, pen = [], False
        for r in rows:
            val = r.get(field)
            if r.get('excluded') or type(val) not in (int, float) or not math.isfinite(val):
                pen = False
                continue
            x = 70 + (r['coordinate']-x0)/(x1-x0 or 1)*650
            y = 168 - (val-low)/(high-low or 1)*123
            commands.append(f'{"L" if pen else "M"}{x:.2f},{y:.2f}')
            pen = True
        paths.append(f'<path d="{" ".join(commands)}" stroke="{palette[j]}" stroke-width="2" fill="none"/>'
                     f'<text x="{85+240*j}" y="24" fill="{palette[j]}">{escape(name)}</text>')
    return (f'<h3>{escape(label)}</h3><svg viewBox="0 0 750 205" role="img" aria-label="{escape(label)}">'
            f'<path d="M70,42V170H720" fill="none" stroke="#8294a5"/>{"".join(paths)}'
            f'<text x="5" y="54">{_cell(high)}</text><text x="5" y="170">{_cell(low)}</text>'
            f'<text x="70" y="194">{_cell(x0)}</text><text x="690" y="194">{_cell(x1)}</text></svg>')


def _list(data):
    return '<dl>' + ''.join(f'<dt>{escape(str(k))}</dt><dd>{_cell(v)}</dd>' for k, v in data.items()) + '</dl>'


def _source(source):
    if not source:
        return '<p>未绑定采集</p>'
    return _list({key: source.get(key) for key in ('id', 'stage', 'acquiredAt', 'workflowId', 'attemptId', 'operationId', 'planHash', 'rawSha256')})


def _html(job):
    comp, rows = job['comparison'], job['comparison'].get('rows', [])
    matched = comp.get('metrics', {}).get('comparableCount', 0)
    charts = (_chart(rows, [('measured', '实测'), ('predicted', '预测')], '读出对照') +
              _chart(rows, [('residual', '实测减预测')], '残差')) if matched else (
                  _chart(rows, [('i', 'I'), ('q', 'Q')], '复测 I/Q（a.u.）') +
                  _chart(rows, [('population', 'P₁')], 'QuTiP 预测布居'))
    diagnostics = ''.join(f'<article><h3>{_cell(card["title"])}</h3><p>{_cell(card["observation"])}</p>'
                          f'<p>{_cell(card["status"])} · {_cell(card["nextStep"])}</p>'
                          f'<details><summary>来源和证据</summary>{_list({"来源":card["sources"],"证据":card["evidence"]})}</details></article>'
                          for card in comp.get('diagnostics', []))
    headers = ('coordinate','measured','predicted','residual','population','i','q','exclusionReason')
    table = ''.join('<tr>'+''.join(f'<td>{_cell(row.get(k))}</td>' for k in headers)+'</tr>' for row in rows)
    labels = ''.join(f'<th>{s}</th>' for s in ('扫描坐标','实测','预测读数','残差','布居','I','Q','排除原因'))
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>QuTiP 仿真实测对照</title>
<style>
body{{font:16px/1.55 system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem;color:#142638}}
section,article{{border-top:1px solid #dce4eb;padding:1rem 0}} h1,h2,h3{{line-height:1.25}} svg{{width:100%;background:#f7fafc}}
dl{{display:grid;grid-template-columns:minmax(140px,1fr) 3fr;gap:.4rem}} dd{{margin:0;overflow-wrap:anywhere}} dt,th{{font-weight:600}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}} th,td{{border:1px solid #bdcad6;padding:.3rem .6rem;color:#142638}} th{{background:#eef5f9}}
</style></head><body><h1>QuTiP 仿真实测对照</h1><p>{_cell(job["id"])} · {_cell(" / ".join(job["orderedQubits"]))} · {_cell(job["procedureId"])}</p>
<section><h2>结果</h2><p>{_cell(comp.get("physicalAcceptance"))}</p><p>{_cell(comp.get("reason") or "")}</p>{charts}
{_list({METRICS.get(k,k):v for k,v in comp.get('metrics',{}).items()})}</section>
<section><h2>首测校准</h2>{_source(job.get('calibrationSource'))}<h2>独立复测</h2>{_source(job.get('targetSource'))}</section>
<section><h2>冻结模型和执行计划</h2>{_list({k:job.get(k) for k in ('engine','engineVersion','modelHash','planHash','seed','predictionHash','predictionFrozenAt')})}
<details><summary>模型参数和控制条件</summary>{_list(job.get('model') or {})}{_list(job.get('plan',{}).get('controls',{}))}</details></section>
<section><h2>诊断与下一项验证实验</h2>{diagnostics}</section>
<section><h2>逐点数据</h2><table><thead><tr>{labels}</tr></thead><tbody>{table}</tbody></table></section></body></html>'''


def export(job, formats):
    if not job.get('comparison') or job['status'] != 'completed':
        raise APIError('QUTIP_EXPORT_INCOMPLETE', '仿真完成后可导出报告', 409)
    if len(formats) != 1 or formats[0] not in {'html','csv','json'}:
        raise APIError('QUTIP_EXPORT_FORMAT', '可导出 HTML、CSV 或 JSON')
    fmt = formats[0]
    if fmt == 'json':
        return json.dumps(job, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8'), 'application/json; charset=utf-8', fmt
    if fmt == 'csv':
        stream = StringIO()
        keys = ('coordinate','measured','predicted','residual','population','i','q','captureStdI','captureStdQ','missing','excluded','exclusionReason')
        writer = csv.DictWriter(stream, keys, extrasaction='ignore')
        writer.writeheader()
        for row in job['comparison']['rows']:
            clean = dict(row)
            if isinstance(clean.get('exclusionReason'), str) and clean['exclusionReason'].lstrip().startswith(('=', '+', '-', '@')):
                clean['exclusionReason'] = "'" + clean['exclusionReason']
            writer.writerow(clean)
        return stream.getvalue().encode('utf-8-sig'), 'text/csv; charset=utf-8', fmt
    return _html(job).encode('utf-8'), 'text/html; charset=utf-8', fmt
