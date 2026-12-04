import { useState } from "react";
import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Database,
  Download,
  FileJson,
  GitBranch,
  Pause,
  Play,
  Radio,
  ScanLine,
  SlidersHorizontal,
} from "lucide-react";
import Plot, { Legend } from "./Plot";
import type { Series } from "./Plot";
import type { Detail, IQ, Method, Mode, PulsePoint, Run, Sample, Stage, VnaPoint } from "./model";
import { cyan, dateLabel, download, downloadCsv, fieldNames, gold, pointLabel, precision } from "./model";

type Metric = "i" | "q" | "p1" | "magnitudeDb" | "linear" | "phaseDeg";
const metrics: Record<Method, Metric[]> = {
  vna: ["magnitudeDb", "linear", "phaseDeg"],
  rabi: ["i", "q", "p1"],
  resonator: ["i", "q", "p1"],
};
const names: Record<Metric, string> = {
  i: "接收 I",
  q: "接收 Q",
  p1: "P₁",
  magnitudeDb: "幅值",
  linear: "线性",
  phaseDeg: "相位",
};
const xyUnit = (run: Run) => (run.experiment === "vna" ? "1" : run.unit);
type Bounds = [number, number];
type Axes = { x: Bounds; y: Bounds };
function AxisSettings({
  x,
  y,
  xUnit,
  yUnit,
  axes,
  onApply,
  frequency,
  onUnit,
}: {
  x: number[];
  y: number[];
  xUnit: string;
  yUnit: string;
  axes?: Axes;
  onApply: (a?: Axes) => void;
  frequency: boolean;
  onUnit: (v: string) => void;
}) {
  const min = Math.min(...y),
    max = Math.max(...y),
    pad = Math.max((max - min) * 0.1, Math.abs(min) * 1e-4, 1e-8);
  const initial = axes || { x: [Math.min(...x), Math.max(...x)], y: [min - pad, max + pad] };
  const [draft, setDraft] = useState(
    [...initial.x, ...initial.y].map((v) => String(Number(v.toPrecision(10)))),
  );
  const [error, setError] = useState("");
  return (
    <form
      className="axes-form"
      onSubmit={(e) => {
        e.preventDefault();
        const [a, b, c, d] = draft.map(Number);
        if (!(a < b && c < d && [a, b, c, d, b - a, d - c].every(Number.isFinite))) {
          setError("每个坐标轴的上限必须大于下限。");
          return;
        }
        setError("");
        onApply({ x: [a, b], y: [c, d] });
      }}
    >
      {frequency && (
        <label className="field">
          <span>横轴单位</span>
          <select value={xUnit} onChange={(e) => onUnit(e.target.value)}>
            <option>GHz</option>
            <option>MHz</option>
          </select>
        </label>
      )}
      {["X 下限", "X 上限", "Y 下限", "Y 上限"].map((label, i) => (
        <label key={label} className="field">
          <span>
            {label} ({i < 2 ? xUnit : yUnit})
          </span>
          <input
            type="number"
            required
            step="any"
            value={draft[i]}
            onChange={(e) => setDraft(draft.map((v, n) => (i === n ? e.target.value : v)))}
          />
        </label>
      ))}
      <div className="axes-actions">
        <button className="quiet" type="button" onClick={() => onApply(undefined)}>
          自动范围
        </button>
        <button className="quiet" type="submit">
          应用范围
        </button>
      </div>
      {error && <span role="alert">{error}</span>}
    </form>
  );
}

export function ResponsePlot({
  run,
  index,
  onPoint,
}: {
  run: Run;
  index: number;
  onPoint: (n: number) => void;
}) {
  const [metric, setMetric] = useState<Metric>(metrics[run.experiment][0]),
    [reference, setReference] = useState(true);
  const [frequencyUnit, setFrequencyUnit] = useState("GHz"),
    [edit, setEdit] = useState(false),
    [axes, setAxes] = useState<Axes>();
  const allowed = metrics[run.experiment],
    selected = allowed.includes(metric) ? metric : allowed[0];
  const unit =
    selected === "magnitudeDb"
      ? "dB"
      : selected === "phaseDeg"
        ? "°"
        : selected === "p1" || selected === "linear"
          ? "1"
          : run.unit;
  const isFreq = run.experiment !== "rabi",
    title = run.experiment === "vna" ? "传输响应" : run.experiment === "rabi" ? "Rabi 响应" : "腔谱响应";
  const xUnit = isFreq ? frequencyUnit : "a.u.";
  const x = run.points.map((p) => (isFreq && frequencyUnit === "GHz" ? p.x / 1000 : p.x));
  const y = run.points.map((p) => (selected === "linear" ? Math.hypot(p.i, p.q) : p[selected]!));
  const series: Series[] = [
    { name: run.experiment === "vna" ? "S₂₁ · 模拟" : names[selected] + " · 模拟", x, y, color: cyan },
  ];
  const observed = selected === "i" ? "observedI" : selected === "q" ? "observedQ" : null;
  const hasReference = !!(run.score && observed && run.points.some((p) => p[observed] != null));
  if (hasReference && reference && observed) {
    const included = run.points.map((p, i) => ({ p, x: x[i] })).filter(({ p }) => p[observed] != null);
    series.push({
      name: "实测参考",
      color: gold,
      dots: true,
      x: included.map((s) => s.x),
      y: included.map((s) => s.p[observed]!),
    });
  }
  return (
    <section className="panel response" aria-label={title}>
      <div className="panel-head">
        <h2>
          <Activity />
          {title}
        </h2>
        <code>{run.experiment === "vna" ? "S₂₁" : run.experiment === "rabi" ? "RABI" : "I/Q"}</code>
      </div>
      <div className="reading-row">
        <div className="reading">
          <strong>{precision(y[index], 3)}</strong>
          <span>{unit}</span>
        </div>
        <div className="seg small" aria-label="响应纵轴">
          {allowed.map((key) => (
            <button
              key={key}
              aria-pressed={selected === key}
              onClick={() => {
                setMetric(key);
                setAxes(undefined);
              }}
            >
              {names[key]}
            </button>
          ))}
        </div>
      </div>
      <Plot
        title={title}
        series={series}
        selected={index}
        onSelect={onPoint}
        yLabel={(selected === "p1" ? "模型布居 P₁" : names[selected]) + " / " + unit}
        xLabel={
          { vna: "频率", resonator: "名义探测频率", rabi: "驱动幅度设定" }[run.experiment] + " / " + xUnit
        }
        area
        fill
        rangeX={axes?.x}
        rangeY={axes?.y}
      />
      <div className="chart-foot">
        <Legend items={series} />
        {hasReference && (
          <label className="checkbox">
            <input type="checkbox" checked={reference} onChange={(e) => setReference(e.target.checked)} />
            实测对照
          </label>
        )}
        <button className="text-btn" aria-expanded={edit} onClick={() => setEdit(!edit)}>
          <SlidersHorizontal size={13} />
          坐标设置
        </button>
      </div>
      {edit && (
        <AxisSettings
          key={selected + xUnit}
          x={x}
          y={y}
          xUnit={xUnit}
          yUnit={unit}
          axes={axes}
          frequency={isFreq}
          onUnit={(v) => {
            setFrequencyUnit(v);
            setAxes(undefined);
          }}
          onApply={(a) => {
            setAxes(a);
            setEdit(false);
          }}
        />
      )}
    </section>
  );
}
export function Plane({ run, index, onPoint }: { run: Run; index: number; onPoint: (n: number) => void }) {
  const series = [
    {
      name: run.experiment === "vna" ? "复数 S₂₁" : "积分 I/Q",
      x: run.points.map((p) => p.i),
      y: run.points.map((p) => p.q),
      color: gold,
    },
  ];
  return (
    <section className="panel plane" aria-label="复平面">
      <div className="panel-head">
        <h2>
          <Crosshair />
          复平面
        </h2>
        <code>I × Q</code>
      </div>
      <div className="plane-readouts">
        <span>
          I <b>{precision(run.points[index].i)}</b>
        </span>
        <span>
          Q <b>{precision(run.points[index].q)}</b>
        </span>
      </div>
      <Plot
        title="扫描点复平面"
        series={series}
        selected={index}
        onSelect={onPoint}
        equalScale
        fill
        yLabel={"Q / " + xyUnit(run)}
        xLabel={"I / " + xyUnit(run)}
      />
      <div className="chart-foot">
        <Legend items={series} />
        <code>{pointLabel(index, run.count)}</code>
      </div>
    </section>
  );
}
function Phasors({ p, stage }: { p: VnaPoint; stage: Stage }) {
  const one = (iq: IQ, name: string, color: string) => ({ name, color, x: [0, iq.i], y: [0, iq.q] });
  const series = [one(p.incident, "入射 a₁", cyan), one(p.returned, "返回 b₂", gold)];
  return (
    <div className="trace-chart">
      <div className="chart-title">
        <h3>{stage === "input" ? "入射与返回相量" : "返回与入射相量"}</h3>
        <Legend items={series} />
      </div>
      <Plot
        title="归一化参考面上的入射与返回复相量"
        series={series}
        xLabel="I / a.u."
        yLabel="Q / a.u."
        equalScale
        vectors
        height={158}
      />
    </div>
  );
}
function Waveforms({ p, unit, stage }: { p: PulsePoint; unit: string; stage: Stage }) {
  const [input, selectInput] = useState<"xy" | "readIn">("readIn");
  const output = stage === "output",
    key = output ? "readOut" : input,
    wave = p[key];
  const start = key === "xy" ? 0 : p.readStartNs,
    time = wave.i.map((_, i) => start + (i + (output ? 1 : 0)) * p.dtNs);
  // Control samples are held throughout [t,t+dt). Receiver samples are saved at the right edge.
  const xs = output ? time : [...time, time[time.length - 1] + p.dtNs];
  const series = (["i", "q"] as const).map((ch, i) => ({
    name: ch.toUpperCase(),
    color: i ? gold : cyan,
    x: xs,
    y: output ? wave[ch] : [...wave[ch], wave[ch][wave[ch].length - 1]],
    step: !output,
  }));
  return (
    <div className="trace-chart">
      <div className="chart-title">
        <h3>{output ? "返回波形" : "入射包络"}</h3>
        {!output && (
          <div className="seg small">
            {(["readIn", "xy"] as const).map((s) => (
              <button key={s} aria-pressed={input === s} onClick={() => selectInput(s)}>
                {s === "xy" ? "XY" : "Read in"}
              </button>
            ))}
          </div>
        )}
        <Legend items={series} />
      </div>
      <Plot
        title={output ? "返回波形及积分窗" : "实际提交的输入包络"}
        series={series}
        yLabel={"I, Q / " + (output ? unit : "a.u.")}
        xLabel="序列时间 / ns"
        height={158}
        gate={output ? p.gateNs : undefined}
      />
    </div>
  );
}
function KeyValues({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="key-values">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
function facts(run: Run, p: VnaPoint | PulsePoint, stage: Stage): [string, string][] {
  const f = (x: number) => precision(x, 4);
  if ("incident" in p) {
    const isIn = stage === "input",
      wave = isIn ? p.incident : p.returned;
    return [
      ["参考面", isIn ? "Port 1 · a₁" : "Port 2 · b₂"],
      ["探测频率", (p.x / 1000).toFixed(6) + " GHz"],
      ["同相 I", f(wave.i) + " a.u."],
      ["正交 Q", f(wave.q) + " a.u."],
    ];
  }
  return stage === "input"
    ? [
        ["XY 载频", f(p.driveMHz) + " MHz"],
        ["读出载频", f(p.readMHz) + " MHz"],
        ["XY 脉宽", p.xy.i.length * p.dtNs + " ns"],
        ["读出起点", p.readStartNs + " ns"],
      ]
    : [
        ["积分窗", p.gateNs.join(" – ") + " ns"],
        ["采样间隔", p.dtNs + " ns"],
        ["积分 I", f(p.i) + " " + run.unit],
        ["积分 Q", f(p.q) + " " + run.unit],
      ];
}
function Record({ run, index, detail }: { run: Run; index: number; detail: Detail }) {
  const p = detail.point;
  const extra: [string, string][] =
    "incident" in p
      ? [
          ["Re S₂₁", precision(p.i, 6)],
          ["Im S₂₁", precision(p.q, 6)],
          ["传输幅值", precision(p.magnitudeDb) + " dB"],
          ["传输相位", precision(p.phaseDeg) + " °"],
        ]
      : [
          ["积分 I", precision(p.i, 6) + " " + run.unit],
          ["积分 Q", precision(p.q, 6) + " " + run.unit],
          ["模型布居 P₁", precision(p.p1, 6)],
          ["积分窗", p.gateNs.join(" – ") + " ns"],
        ];
  function exportPoint() {
    const { points, ...metadata } = run;
    download(
      `${run.id}-${index + 1}.json`,
      JSON.stringify({ ...metadata, pointIndex: index, sample: points[index], trace: p }, null, 2),
      "application/json",
    );
  }
  return (
    <div className="record-view">
      <div className="record-numbers">
        {extra.map(([k, v]) => (
          <div key={k}>
            <span>{k}</span>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <div className="record-end">
        <span>
          <Database size={14} />
          <code>{run.id.slice(-12)}</code> · {dateLabel(run.createdAt)} · {run.engine.name}{" "}
          {run.engine.version}
        </span>
        <button className="quiet" onClick={exportPoint}>
          <FileJson size={15} />
          导出当前点 JSON
        </button>
      </div>
      <details className="provenance">
        <summary>查看冻结配方与数据来源</summary>
        <KeyValues
          rows={Object.entries(run.recipe.controls).map(([k, v]) => [fieldNames[k] || k, String(v)])}
        />
        <p>
          扫描轴 <code>{run.axis}</code> · {run.points[0].x} 至 {run.points.at(-1)!.x} · {run.count} 点
        </p>
        <p>
          模型标识 <code>{run.modelId}</code>
        </p>
        {run.record && (
          <p>
            参考记录{" "}
            <a href={run.record.url} target="_blank" rel="noreferrer">
              {run.record.record}
            </a>
            {run.score && ` · 标定 ${run.score.train} 点，留出 ${run.score.count} 点`}
          </p>
        )}
      </details>
    </div>
  );
}
const stageInfo = {
  input: { name: "入射微波", icon: ArrowUpRight },
  output: { name: "返回信号", icon: ArrowDownLeft },
  record: { name: "采集记录", icon: Database },
};
export function Replay({
  run,
  index,
  detail,
  mode,
  stage,
  onStage,
  onPoint,
  playing,
  onPlay,
  pointError,
  onRetry,
}: {
  run: Run;
  index: number;
  detail?: Detail;
  mode: Mode;
  stage: Stage;
  onStage: (s: Stage) => void;
  onPoint: (n: number) => void;
  playing: boolean;
  onPlay: () => void;
  pointError: string;
  onRetry: () => void;
}) {
  const sample: Sample = run.points[index];
  const stageKeys = Object.keys(stageInfo) as Stage[];
  const description =
    run.experiment === "vna"
      ? stage === "input"
        ? "网分在当前频率发出连续微波，保存端口 1 的复幅 a₁。"
        : "端口 2 保存透射复幅 b₂。用 b₂ 除以 a₁ 得到这个频点的复数 S₂₁。"
      : stage === "input"
        ? "每个样本记录基带包络的 I/Q。载频和包络共同定义送入芯片的微波。"
        : "阴影标出归档的积分窗。窗内返回样本的复数均值就是此点记录的 I/Q。";
  return (
    <section className="panel replay" aria-label="信号回溯">
      <div className="panel-head">
        <h2>
          <GitBranch />
          {mode === "bench" ? "信号回溯" : "采样点数据"}
        </h2>
        <button className="quiet" onClick={() => downloadCsv(run)}>
          <Download size={15} />
          曲线 CSV
        </button>
      </div>
      <div className="transport">
        <button
          className={"play " + (playing ? "on" : "")}
          onClick={onPlay}
          aria-label={playing ? "暂停回放" : "逐点回放"}
          aria-pressed={playing}
        >
          {playing ? <Pause /> : <Play />}
        </button>
        <div className="point-count">
          <span>扫描点</span>
          <b>{pointLabel(index, run.count)}</b>
        </div>
        <input
          aria-label="扫描点"
          type="range"
          min={0}
          max={run.count - 1}
          value={index}
          onChange={(e) => onPoint(Number(e.target.value))}
          style={{
            background: `linear-gradient(to right, var(--mint) ${(index * 100) / (run.count - 1)}%, var(--line) 0)`,
          }}
        />
        <span className="coord">
          {run.experiment === "rabi" ? precision(sample.x) + " a.u." : (sample.x / 1000).toFixed(6) + " GHz"}
        </span>
        <div className="arrows">
          <button
            className="icon-btn"
            aria-label="上一个扫描点"
            disabled={!index}
            onClick={() => onPoint(index - 1)}
          >
            <ChevronLeft />
          </button>
          <button
            className="icon-btn"
            aria-label="下一个扫描点"
            disabled={index === run.count - 1}
            onClick={() => onPoint(index + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      <div className="stage-tabs" aria-label="信号阶段">
        {stageKeys.map((s, i) => {
          const Icon = stageInfo[s].icon;
          return (
            <button key={s} onClick={() => onStage(s)} aria-pressed={s === stage}>
              <Icon size={16} />
              <span>{stageInfo[s].name}</span>
              <small>0{i + 1}</small>
            </button>
          );
        })}
      </div>
      {!detail ? (
        <div className="trace-placeholder" role="status">
          {pointError ? (
            <>
              {pointError}
              <button className="quiet" onClick={onRetry}>
                重新读取
              </button>
            </>
          ) : (
            "正在读取归档采样点…"
          )}
        </div>
      ) : stage === "record" ? (
        <Record run={run} index={index} detail={detail} />
      ) : (
        <div className="trace-content">
          {"incident" in detail.point ? (
            <Phasors p={detail.point} stage={stage} />
          ) : (
            <Waveforms p={detail.point} unit={run.unit} stage={stage} />
          )}
          <div className="trace-facts">
            {mode === "bench" && (
              <p>
                {stage === "input" ? <Radio /> : <ScanLine />}
                {description}
              </p>
            )}
            <KeyValues rows={facts(run, detail.point, stage)} />
          </div>
        </div>
      )}
    </section>
  );
}
