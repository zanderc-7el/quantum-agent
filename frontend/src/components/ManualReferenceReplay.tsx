import { useState } from 'react';
import records from '../assets/manualReplay.json';
import Plot, { type Series } from '../console/Plot';
import './manual-reference-replay.css';

type RecordSnapshot = typeof records[number];
type Point = NonNullable<RecordSnapshot['points']>[number];
type Measure = 'modu' | 'phase' | 'iq';

const measureLabels = { modu: '幅值', phase: '相位', iq: 'I / Q' };
const fields = {
  record_count: '测量次数',
  freq_step: '扫描步长',
  left_freq_span: '左侧扫描宽度',
  right_freq_span: '右侧扫描宽度',
  is_concurrent: '并行采集',
  is_first_measure: '初次测量',
  meas_amp: '探测幅度',
};
function formatParameter(name: string, value: number | boolean) {
  if (typeof value === 'boolean') return value ? '是' : '否';
  if (['freq_step', 'left_freq_span', 'right_freq_span'].includes(name)) return `${value / 1e6} MHz`;
  return String(value);
}
const primary = 'var(--trace-i, var(--cyan, #177f78))';
const secondary = 'var(--trace-q, #ae722e)';

function RecordedScan({ points, analysis }: { points: Point[]; analysis: NonNullable<RecordSnapshot['analysis']> }) {
  const [measure, setMeasure] = useState<Measure>('modu');
  const [selected, setSelected] = useState(() => Math.max(0, points.findIndex(p => p.frequency_hz === analysis.value)));
  const sample = points[selected];
  const x = points.map(p => p.frequency_hz / 1e9);
  const channels: (keyof Omit<Point, 'frequency_hz'>)[] = measure === 'iq' ? ['I', 'Q'] : [measure];
  const series: Series[] = channels.map((key, i) => ({
    name: key, x, y: points.map(p => p[key]), color: i === 0 ? primary : secondary,
  }));
  const index = points.findIndex(p => p.frequency_hz === analysis.value);
  if (measure === 'modu' && index >= 0) {
    series.push({ name: '分析标记', color: secondary, x: [x[index]], y: [points[index].modu], dots: true });
  }
  return (
    <>
      <div className="mrp-analysis">
        <div><span>分析结果 · 腔读取频率</span><strong>{analysis.value / 1e9} <small>GHz</small></strong></div>
        <code>{analysis.name} = {analysis.value} {analysis.unit}</code>
      </div>
      <div className="mrp-measures" role="group" aria-label="回放曲线">
        {(Object.keys(measureLabels) as Measure[]).map(key =>
          <button type="button" key={key} aria-pressed={measure === key} onClick={() => setMeasure(key)}>{measureLabels[key]}</button>)}
      </div>
      <figure className="mrp-scan">
        <figcaption>{measureLabels[measure]} · {points.length} 个实测频点</figcaption>
        <Plot title={`历史扫频 · ${measureLabels[measure]}`} xLabel="读取频率 / GHz"
          yLabel={measure === 'phase' ? '相位 / rad' : `${measureLabels[measure]} / 原始读数`}
          series={series} selected={selected} onSelect={setSelected} height={196} />
        {measure !== 'phase' && <div className="mrp-legend">{series.map(s =>
          <span key={s.name}><i style={{ background: s.color }} />{s.name === 'modu' ? '实测幅值' : s.name}</span>)}</div>}
      </figure>
      <div className="mrp-inspect">
        <label>查看频点
          <select value={selected} onChange={e => setSelected(Number(e.target.value))}>
            {points.map((p, i) => <option key={p.frequency_hz} value={i}>{p.frequency_hz / 1e9} GHz</option>)}
          </select>
        </label>
        <output>{channels.map(key => `${key} = ${sample[key].toPrecision(7)}${key === 'phase' ? ' rad' : ''}`).join(' · ')}</output>
      </div>
    </>
  );
}

/** Historical snapshots from the reference package; this view requires no gateway. */
export default function ManualReferenceReplay({ initialExperimentType }: { initialExperimentType?: string }) {
  const [selectedId, setSelectedId] = useState(() =>
    (records.find(r => r.experimentType === initialExperimentType) ?? records[0]).experimentId);
  const record = records.find(r => r.experimentId === selectedId)!;
  return (
    <section className="manual-reference-replay" aria-label="历史样例回放">
      <header>
        <div><h3>历史样例回放</h3><small>2026-12-01 采集的只读快照</small></div>
        <label>历史记录
          <select value={selectedId} onChange={e => setSelectedId(Number(e.target.value))}>
            {records.map(r => <option key={r.experimentId} value={r.experimentId}>#{r.experimentId} · {r.experimentType}</option>)}
          </select>
        </label>
      </header>
      <div className="mrp-record">
        <strong>#{record.experimentId} · {record.experimentType}</strong>
        <span>{record.qubits.join(' / ')}</span>
        <span>快照状态 · {record.status === 3 ? '已完成' : '运行中'} {record.progress}%</span>
      </div>
      {record.points && record.analysis
        ? <RecordedScan key={record.experimentId} points={record.points} analysis={record.analysis} />
        : <p className="mrp-empty">这份快照没有结果行，已保存的实验对象和执行参数可在下方查看。</p>}
      <details key={`config-${record.experimentId}`}>
        <summary>执行参数与配置快照</summary>
        <dl>{Object.entries(record.parameters).map(([key, value]) => <div key={key}>
          <dt>{fields[key as keyof typeof fields] ?? key}</dt><dd>{formatParameter(key, value)}</dd>
        </div>)}</dl>
        <dl>
          <div><dt>计算资源</dt><dd>{record.resource}</dd></div>
          <div><dt>芯片配置</dt><dd>{record.chip}</dd></div>
          <div><dt>运行配置</dt><dd>{record.runConfig}</dd></div>
          <div><dt>任务 ID</dt><dd>{record.taskId}</dd></div>
          <div><dt>配置快照 ID</dt><dd>{record.snapshotId}</dd></div>
          {record.resultId && <div><dt>结果 ID</dt><dd>{record.resultId}</dd></div>}
        </dl>
      </details>
    </section>
  );
}
