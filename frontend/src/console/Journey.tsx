import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Database,
  GitBranch,
  Pause,
  Play,
  X,
} from "lucide-react";
import type {
  Catalog,
  Detail,
  FlowHeader,
  FlowQuantity,
  Journey,
  JourneyRequest,
  Mode,
  Run,
  Stage,
} from "./model";
import { chipLabel, compareReadout, cyan, dateLabel, gold, journeys, precision } from "./model";
import { Modal } from "./RunDialogs";
import Plot from "./Plot";
import { continuousWaveSeries } from "./ReadoutScope";

const labels = ["网分找腔", "比特定频", "Rabi 定幅", "IQ 分类", "读出优化", "T₁ 弛豫", "CPMG T₂", "随机基准"];
const signals = [
  "逐频发射连续微波，用同一频点的入射与透射复幅求 S₂₁。",
  "逐频发一段弱 XY 驱动，交替采集开驱动和关驱动的读出。",
  "固定载频与脉宽，逐点改变 XY 幅度，再发读出脉冲。",
  "交替制备 |0⟩ 和 |1⟩。每个制备态留存单次积分 I/Q。",
  "在各个频率与幅度组合下制备 0/1，比较留出样本的可分性。",
  "发一个 π 脉冲制备 |1⟩，等待扫描时长，再读出。",
  "用 π/2 脉冲制备相干态，在等待期间插入重聚焦 π 脉冲，最后旋转并读出。",
  "按种子编译随机 Clifford 门串与逆门，测量能否回到 |0⟩。",
];
const number = (v: number) => Number(v.toPrecision(6)).toString();
function quantity(q: FlowQuantity) {
  if (Array.isArray(q.value))
    return (
      q.value.map(([i, j], k) => "C" + k + " (" + number(i) + ", " + number(j) + ")").join(" · ") +
      " " +
      q.unit
    );
  return number(q.value) + (q.unit === "1" ? "" : " " + q.unit);
}
export function JourneyDialog({
  catalog,
  run,
  onStart,
  onResume,
  onClose,
}: {
  catalog: Catalog;
  run?: Run;
  onStart: (r: JourneyRequest) => Promise<void>;
  onResume: (id: string) => Promise<void>;
  onClose: () => void;
}) {
  const [chip, setChip] = useState(run?.chip ?? catalog.chips[0].id),
    [qubit, setQubit] = useState(run?.qubit ?? catalog.chips[0].qubits[0]);
  const [useSource, setSource] = useState(run?.experiment === "vna"),
    [seed, setSeed] = useState("31");
  const [rows, setRows] = useState<(FlowHeader & { count: number })[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const key = useRef<{ config: string; op: string } | null>(null);
  useEffect(() => {
    let active = true;
    journeys()
      .then((rows) => {
        if (active) setRows(rows);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  const available = run?.experiment === "vna" && run.chip === chip && run.qubit === qubit;
  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function start() {
    const body = {
      chip,
      qubit,
      seed: Number(seed),
      ...(available && useSource ? { sourceRun: run!.id } : {}),
    };
    if (!key.current || key.current.config !== JSON.stringify(body))
      key.current = { config: JSON.stringify(body), op: crypto.randomUUID() };
    return act(() => onStart({ ...body, operationId: key.current!.op }));
  }
  return (
    <Modal title="单比特蓝图回放" onClose={onClose} busy={busy}>
      <div className="journey-dialog">
        <p>
          从网分找腔开始，按八个主步骤运行虚拟实验。每次推进都会保存设备波形、Reading 和传给后续步骤的参数。
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void start();
          }}
        >
          <fieldset disabled={busy}>
            <div className="field-grid">
              <label className="field">
                <span>虚拟芯片</span>
                <select
                  value={chip}
                  onChange={(e) => {
                    setChip(e.target.value);
                    setQubit(catalog.chips.find((c) => c.id === e.target.value)!.qubits[0]);
                  }}
                >
                  {catalog.chips.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>比特</span>
                <select value={qubit} onChange={(e) => setQubit(e.target.value)}>
                  {catalog.chips
                    .find((c) => c.id === chip)!
                    .qubits.map((q) => (
                      <option key={q}>{q}</option>
                    ))}
                </select>
              </label>
              <label className="field">
                <span>采集随机种子</span>
                <input
                  required
                  type="number"
                  min={0}
                  max={2147483600}
                  step={1}
                  value={seed}
                  onChange={(e) => setSeed(e.target.value)}
                />
              </label>
            </div>
            {available && (
              <label className="checkbox">
                <input type="checkbox" checked={useSource} onChange={(e) => setSource(e.target.checked)} />
                以当前网分归档作为第一步
              </label>
            )}
            <button className="primary" disabled={busy}>
              <Play size={16} />
              {busy ? "正在打开…" : "从网分开始"}
            </button>
          </fieldset>
        </form>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {rows.length > 0 && (
          <section>
            <h3>已保存的蓝图回放</h3>
            {rows.map((r) => (
              <button
                key={r.id}
                className="history-row"
                disabled={busy}
                onClick={() => void act(() => onResume(r.id))}
              >
                <div>
                  <strong>
                    {chipLabel(r.chip)} · {r.qubit}
                  </strong>
                  <small>
                    {r.count} / 8 步已归档 · {dateLabel(r.createdAt)}
                  </small>
                </div>
                <ArrowRight size={15} />
              </button>
            ))}
          </section>
        )}
      </div>
    </Modal>
  );
}

function transfer(detail: Detail, run: Run) {
  const p = detail.point;
  if ("incident" in p)
    return {
      tx: "网分端口 1 · 连续波",
      send: number(p.x) + " MHz · |a₁| " + number(Math.hypot(p.incident.i, p.incident.q)) + " a.u.",
      rx: "网分端口 2 · 透射波",
      change:
        "|b₂| " +
        number(Math.hypot(p.returned.i, p.returned.q)) +
        " a.u. · " +
        precision(p.magnitudeDb, 3) +
        " dB · Δφ " +
        precision(p.phaseDeg, 2) +
        "°",
      reading: "S₂₁ = " + number(p.i) + (p.q < 0 ? " − " : " + ") + number(Math.abs(p.q)) + "i",
    };
  const { inc, out, phase } = compareReadout(p);
  const delta = phase === undefined ? "—" : precision(phase, 2) + "°";
  const active = p.events?.filter(
    (e) => e.channel.startsWith("XY") && e.wave?.i.some((v, i) => v !== 0 || e.wave!.q[i] !== 0),
  );
  const peak = (i: number[], q: number[]) => i.reduce((max, v, k) => Math.max(max, Math.hypot(v, q[k])), 0);
  const first = active?.[0],
    firstWave = first?.wave ?? p.xy;
  const shape = run.recipe.controls.xyShape,
    readShape = run.recipe.controls.readShape;
  const envelope = (v: unknown) =>
    v === "square" ? "矩形" : v === "gaussian" ? "高斯" : v === "blackman" ? "Blackman" : String(v);
  const xy =
    active?.length === 0 || !firstWave.i.length || !peak(firstWave.i, firstWave.q)
      ? "此点无 XY 激励"
      : (active ? active.length + " 段 XY，首段" : "XY ") +
        envelope(shape) +
        " " +
        number(first?.carrierMHz ?? p.driveMHz) +
        " MHz，" +
        firstWave.i.length * p.dtNs +
        " ns × " +
        number(peak(firstWave.i, firstWave.q)) +
        " a.u.";
  const read =
    envelope(readShape) +
    "读出 " +
    number(p.readMHz) +
    " MHz，" +
    run.recipe.controls.readWidthNs +
    " ns × " +
    number(peak(p.readIn.i, p.readIn.q)) +
    " a.u.";
  return {
    tx: "微波源 / AWG · XY 与 Read in",
    send: xy + "。" + read,
    rx: "下变频 / ADC · Read out",
    change: "窗内复均值幅度 " + number(inc) + " a.u. → " + number(out) + " " + run.unit + " · Δφ " + delta,
    reading: "I " + number(p.i) + "，Q " + number(p.q) + " " + run.unit + " · " + p.gateNs.join("–") + " ns",
  };
}

function evidencePlots({ point: p }: Detail, run: Run) {
  const cw = "incident" in p;
  const unit = cw ? "1" : run.unit;
  const reading = (
    <Plot
      title="当前 Reading 的复平面向量"
      height={100}
      xLabel={"I / " + unit}
      yLabel={"Q / " + unit}
      vectors
      equalScale
      series={[{ name: "Reading", x: [0, p.i], y: [0, p.q], color: gold }]}
    />
  );
  if (cw) {
    const traces = continuousWaveSeries(p);
    const limit =
      1.05 * Math.max(Math.hypot(p.incident.i, p.incident.q), Math.hypot(p.returned.i, p.returned.q));
    return [
      ...traces.map((s) => (
        <Plot
          key={s.name}
          title={s.name + " 载波重建"}
          height={100}
          xLabel="参考时间 / ps"
          yLabel="载波重建实部 / a.u."
          rangeY={[-limit, limit]}
          series={[s]}
        />
      )),
      reading,
    ];
  }
  const n = p.readIn.i.length,
    duration = n * p.dtNs;
  const gate: [number, number] = [p.gateNs[0] - p.readStartNs, p.gateNs[1] - p.readStartNs];
  return [
    ...([false, true] as const).map((output) => {
      const w = output ? p.readOut : p.readIn;
      const y = w.i.map((v, k) => Math.hypot(v, w.q[k]));
      const x = y.map((_, k) => (k + Number(output)) * p.dtNs);
      if (!output) {
        x.push(duration);
        y.push(y[y.length - 1]);
      }
      const name = output ? "Read out" : "Read in";
      return (
        <Plot
          key={name}
          title={name + " 包络与积分窗"}
          height={100}
          xLabel="读出起点后 / ns"
          yLabel={"包络模 / " + (output ? run.unit : "a.u.")}
          gate={gate}
          rangeX={[0, duration]}
          series={[{ name, x, y, step: !output, color: output ? gold : cyan }]}
        />
      );
    }),
    reading,
  ];
}

export function JourneyPanel({
  doc,
  position,
  detail,
  run,
  stage,
  mode,
  auto,
  speed,
  busy,
  onSpeed,
  onAuto,
  onMove,
  onStage,
  onExit,
  embedded = false,
}: {
  doc: Journey;
  position: number;
  detail: Detail;
  run: Run;
  stage: Stage;
  mode: Mode;
  auto: boolean;
  speed: number;
  busy: boolean;
  onSpeed: (n: number) => void;
  onAuto: () => void;
  onMove: (i: number) => void;
  onStage: (s: Stage) => void;
  onExit?: () => void;
  embedded?: boolean;
}) {
  const step = doc.steps[position],
    t = transfer(detail, run);
  const plots = useMemo(() => evidencePlots(detail, run), [detail, run]);
  const lastAvailable = Math.min(doc.plan.length - 1, embedded ? doc.steps.length - 1 : doc.steps.length);
  return (
    <section
      className={embedded ? "science-card journey-panel" : "panel journey-panel"}
      aria-label="单比特蓝图连续回放"
      data-step={position}
      data-run={step.runId}
      data-stage={stage}
    >
      <div className="panel-head">
        <h2>
          <GitBranch />
          单比特蓝图回放
        </h2>
        <div className="journey-tools">
          <code>
            {chipLabel(doc.chip)} · {doc.qubit}
          </code>
          {onExit && (
            <button className="quiet" onClick={onExit}>
              <X size={14} />
              退出回放
            </button>
          )}
        </div>
      </div>
      <nav className="journey-track" aria-label="单比特实验步骤">
        {doc.plan.map((p, i) => (
          <button
            key={p.owner}
            aria-label={"第 " + (i + 1) + " 步 " + labels[i]}
            aria-current={i === position ? "step" : undefined}
            disabled={busy || i > lastAvailable}
            onClick={() => onMove(i)}
          >
            <span>
              {i < doc.steps.length && i !== position ? <Check size={12} /> : String(i + 1).padStart(2, "0")}
            </span>
            {labels[i]}
          </button>
        ))}
      </nav>
      <div className="journey-core">
        <div className="journey-experiment">
          <div className="journey-step-line">
            <code>STEP {String(position + 1).padStart(2, "0")} / 08</code>
            <h3>{step.label}</h3>
          </div>
          <p>{signals[position]}</p>
        </div>
        <div className="journey-controls">
          <button className="quiet" disabled={busy || position === 0} onClick={() => onMove(position - 1)}>
            <ChevronLeft size={15} />
            上一步
          </button>
          <button className="primary" disabled={busy && !auto} aria-pressed={auto} onClick={onAuto}>
            {auto ? <Pause size={15} /> : <Play size={15} />} {auto ? "暂停流程" : "连续回放"}
          </button>
          <button className="quiet" disabled={busy || position >= lastAvailable} onClick={() => onMove(position + 1)}>
            下一步
            <ChevronRight size={15} />
          </button>
          <select aria-label="每个信号阶段停留时间" value={speed} onChange={(e) => onSpeed(+e.target.value)}>
            <option value={1200}>1.2 秒 / 阶段</option>
            <option value={3000}>3 秒 / 阶段</option>
            <option value={6000}>6 秒 / 阶段</option>
          </select>
        </div>
      </div>
      <div className="journey-evidence">
        {(
          [
            { id: "input", title: mode !== "data" ? t.tx : "入射", value: t.send, icon: ArrowUpRight },
            { id: "output", title: mode !== "data" ? t.rx : "返回", value: t.change, icon: ArrowDownLeft },
            { id: "record", title: "当前点 Reading", value: t.reading, icon: Database },
          ] as const
        ).map((c, i) => (
          <div key={c.id} className="journey-signal" data-active={stage === c.id}>
            <button aria-pressed={stage === c.id} onClick={() => onStage(c.id)}>
              <span>
                <c.icon size={15} />
                {c.title}
              </span>
              <strong>{c.value}</strong>
            </button>
            {plots[i]}
          </div>
        ))}
      </div>
      <div className="journey-handoff">
        <div>
          <small>整步扫描的结论</small>
          <div className="journey-readings">
            {step.readings.map((q) => (
              <span key={q.label}>
                {q.label} <b>{quantity(q)}</b>
              </span>
            ))}
          </div>
          <p>{step.rule}</p>
        </div>
        <div>
          <small>{position < 7 ? "传给后续步骤" : "结束条件"}</small>
          <p>{step.handoff}</p>
        </div>
      </div>
      {step.inputs.length > 0 && (
        <details className="journey-inputs">
          <summary>本步实际采用的上游读数 · {step.inputs.length} 项</summary>
          {step.inputs.map((p, i) => (
            <div key={i}>
              <button className="text-btn" onClick={() => onMove(p.fromStep)}>
                第 {p.fromStep + 1} 步 · {p.label}
              </button>
              <code>{quantity(p)}</code>
              <span>→ {p.setting}</span>
            </div>
          ))}
        </details>
      )}
      <p className="journey-status" role="status">
        {busy ? "正在载入…" : doc.steps.length + " / " + doc.plan.length + " 步已归档"}
        {!embedded && (
          <a
            href="#readout"
            onClick={(e) => {
              e.preventDefault();
              const readout = document.getElementById("readout");
              const parent = readout?.closest("details.schematic-details");
              if (parent instanceof HTMLDetailsElement) parent.open = true;
              readout?.scrollIntoView({ block: "start" });
            }}
          >
            查看完整波形 ↓
          </a>
        )}
      </p>
    </section>
  );
}
