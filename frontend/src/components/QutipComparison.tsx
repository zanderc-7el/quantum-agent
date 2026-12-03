import { useEffect, useMemo, useRef, useState, type ComponentType } from "react";
import { finite, formatScience as format, type PlotSeries } from "../lib/scienceModels";
import { type ResultComparisonSource } from "../lib/resultComparisonSource";
import { operationId, type WorkspaceGateway, type Configuration } from "../lib/workspaceGateway";
import { type ScienceRecord } from "../lib/scienceGateway";
import { publishedVersions, type PublishedConfiguration } from "../lib/workflowCreationBinding";
import QutipGrid, { observableLabels, observableUnit, type GridPoint } from "./QutipGrid";
import PublicationComparison, { PUBLICATIONS_QUERY, type PublicationCatalog } from "./PublicationComparison";
import NativeObservableChart from "./NativeObservableChart";
import ComparisonDatasetPicker, {
  experimentKey,
  initialPublication,
  selectPublication,
} from "./ComparisonDatasetPicker";
import "./qutip-comparison.css";

export const JOB_QUERY = "qutipJob";
const endpoint = "/science/qutip";
const statuses: Record<string, string> = {
  queued: "排队中",
  running: "运行中",
  completed: "已完成",
  cancelled: "已取消",
  failed: "失败",
  interrupted: "已中断",
};
const metrics: Record<string, string> = {
  predictedPeriod: "预测周期",
  measuredPeriod: "复测周期",
  periodBias: "周期残差",
  predictedPiAmplitude: "预测 π 幅度",
  measuredPiAmplitude: "复测 π 幅度",
  projectedContrast: "复测投影对比度",
  predictedPiTime: "预测 π 时长",
  measuredPiTime: "复测 π 时长",
  meanBias: "平均偏差",
  rmse: "RMSE",
  plannedCount: "计划点数",
  comparableCount: "有效比较点",
  missingCount: "缺点",
  excludedCount: "已排除",
  predictedT1S: "预测 T₁",
  measuredT1S: "实测 T₁",
  zzHz: "ZZ",
  periodComparable: "周期可比",
  predictedPeriodS: "预测周期",
  measuredPeriodS: "复测周期",
  predictedPiTimeS: "预测 π 时长",
  measuredPiTimeS: "复测 π 时长",
  predictedFringeHz: "预测条纹频率",
  measuredFringeHz: "复测条纹频率",
  predictedT2S: "预测退相干时间",
  measuredT2S: "复测退相干时间",
  predictedResonanceHz: "预测共振频率",
  measuredResonanceHz: "复测共振频率",
  predictedLinewidthHz: "预测线宽",
  measuredLinewidthHz: "复测线宽",
};
const phaseLabels: Record<string, string> = { measure: "首测", verify: "独立复测" };
const methods: Record<string, string> = {
  sq_rabi_amplitude: "幅度 Rabi",
  sq_rabi_time: "时间域 Rabi",
  sq_t1: "T₁",
  sq_ramsey: "Ramsey",
  sq_echo: "Echo",
  sq_spectroscopy: "比特谱",
  ro_s21: "腔谱",
  ro_resonator_survey: "腔谱",
  pair_conditional_ramsey: "条件 Ramsey",
  pair_exchange: "交换振荡",
  pair_cz: "CZ 幅度 × 时长",
};
const axisNames: Record<string, string> = {
  drive_amplitude: "驱动幅度",
  amplitude: "磁通幅度",
  time: "时长",
  drive_frequency: "驱动频率",
  readout_frequency: "读出频率",
};
const modelFields: Record<string, [string, number, number]> = {
  driveGainHzPerAU: ["驱动增益 (Hz/a.u.)", 1e3, 500e6],
  qubitFrequencyHz: ["比特频率 (Hz)", 0, 1e11],
  resonanceHz: ["腔频 (Hz)", 0, 1e11],
  linewidthHz: ["线宽 (Hz)", 1e3, 1e9],
  couplingHz: ["交换耦合 (Hz)", 0, 500e6],
  zzHz: ["ZZ (Hz)", -2e8, 2e8],
  pairDetuningHz: ["比特间失谐 (Hz)", -2e9, 2e9],
  pairAnharmonicityHz: ["目标位非谐性 (Hz)", -5e8, -1e8],
  pairT1S: ["目标位 T₁ (s)", 1e-7, 10],
  pairTphiS: ["目标位纯退相干时间 (s)", 1e-7, 10],
  fluxHzPerAU: ["磁通换算 (Hz/a.u.)", -2e9, 2e9],
  analysisPhaseRad: ["分析相位 (rad)", -100 * Math.PI, 100 * Math.PI],
};
const evidenceLabels: Record<string, string> = {
  calibrationFit: "首测拟合",
  independentFit: "复测独立拟合",
  predictedFit: "预测曲线拟合",
  contrast: "对比度",
  detrendedExplainedFraction: "去趋势解释方差占比",
  fitPoints: "拟合样点数",
  period: "周期",
  repeatStatistics: "分次拟合",
  repeatIntervalStatus: "重复性说明",
  capture: "采集序号",
  fit: "拟合",
  targetRawSha256: "复测原始数据摘要",
  repeatCaptureCount: "重复采集次数",
  block: "块号",
  shots: "有效 shots",
  plannedShots: "计划 shots",
  i: "I",
  q: "Q",
  levels: "能级数",
  detuningHz: "失谐 (Hz)",
  t1S: "T₁ (s)",
  tphiS: "纯退相干时间 (s)",
  anharmonicityHz: "非谐性 (Hz)",
  rtol: "相对容差",
  atol: "绝对容差",
};
type Axis = { name: string; label?: string; unit: string; values: number[] };
interface Method {
  id: string;
  label: string;
  axes: Axis[];
  modelDefaults: Record<string, unknown>;
  requiredData?: string[];
  orderedQubits?: string[];
  dim?: number;
}
interface Source {
  id: string;
  stage: string;
  workflowId: string;
  nodeId: string;
  attemptId: string;
  operationId: string;
  procedureId: string;
  orderedQubits: string[];
  acquiredAt?: string;
  planHash?: string;
  rawSha256?: string;
  artifacts?: { name: string; sha256: string }[];
  chipId?: string;
  chipVersionId?: string;
  chipVersionStatus?: string;
  readoutCalibrationContext?: unknown;
  axes: Axis[];
  controls?: {
    durationS?: number;
    shape?: string;
    bufferS?: number;
    repeats?: number;
    driveHz?: number;
    readoutHz?: number;
    captures?: number;
    blocksPerCapture?: number;
    shotsPerBlock?: number;
  };
}
interface Point {
  coordinate: number;
  measured?: number | null;
  predicted?: number | null;
  population?: number | null;
  residual?: number | null;
  i?: number | null;
  q?: number | null;
  observables?: Record<string, number>;
  exclusionReason?: string;
  missing?: boolean;
  captures?: {
    capture: number;
    meanI?: number;
    meanQ?: number;
    stdI?: number;
    stdQ?: number;
    archiveRow?: number;
    blocks?: unknown[];
  }[];
}
interface Diagnostic {
  title: string;
  observation?: unknown;
  sources?: unknown;
  evidence?: unknown;
  nextStep?: unknown;
  status?: string;
}
interface Comparison {
  metrics: Record<string, unknown>;
  rows: (Point | GridPoint)[];
  quantity?: string;
  predictionQuantity?: string;
  unit?: string;
  reason?: string | null;
  periodUnit?: string;
  periodComparable?: boolean;
  physicalAcceptance?: string;
  diagnostics?: Diagnostic[];
}
interface Job {
  id: string;
  status: string;
  completed: number;
  total: number;
  createdAt?: string;
  endedAt?: string;
  planHash?: string;
  engineVersion?: string;
  calibrationSource?: Source;
  targetSource?: Source;
  plan?: Source;
  procedureId?: string;
  mode?: string;
  orderedQubits?: string[];
  missingData?: string[];
  options?: Record<string, number>;
  seed?: number;
  model?: Record<string, unknown>;
  readoutCalibrationId?: string;
  modelHash?: string;
  predictionHash?: string;
  predictionFrozenAt?: string;
  predictions?: (number | Record<string, number>)[];
  comparison?: Comparison;
  error?: string;
  mask?: Record<string, string>;
}
type Plot = ComponentType<{ series: PlotSeries[]; label: string; cursor?: number; onPoint?: (index: number) => void }>;
const active = (job?: Job) => job?.status === "queued" || job?.status === "running";
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const displayDate = (date?: string) =>
  date ? new Date(date).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }) : "未记录";
const value = (n: unknown, unit = "") => (finite(n) ? `${format(n)}${unit ? ` ${unit}` : ""}` : "—");
const sourceName = (s: Source) =>
  `${s.orderedQubits.join(" → ")} · ${methods[s.procedureId] ?? s.procedureId} · ${phaseLabels[s.stage] ?? s.stage}`;

function stationPair(sources: Source[], experiment: string, qubit?: string) {
  const records = sources.filter(s => experimentKey(s.procedureId) === experiment &&
    (!qubit || (s.orderedQubits.length === 1 && s.orderedQubits[0] === qubit)));
  for (const first of records.filter(s => s.stage === "measure")) {
    const second = records.find(s => s.stage === "verify" && s.procedureId === first.procedureId &&
      s.orderedQubits.join("|") === first.orderedQubits.join("|") && !!s.attemptId &&
      s.workflowId === first.workflowId && s.nodeId === first.nodeId && s.attemptId === first.attemptId &&
      s.chipId === first.chipId && s.chipVersionId === first.chipVersionId && s.operationId !== first.operationId);
    if (second) return { first, second };
  }
}


function SourceCard({ source }: { source: Source }) {
  const c = source.controls;
  const axis = source.axes[0];
  return (
    <section className="qutip-source">
      <h4>{sourceName(source)}</h4>
      <dl>
        {source.chipId && (
          <div>
            <dt>芯片</dt>
            <dd>
              {source.chipId} · {source.chipVersionId ?? source.chipVersionStatus ?? "版本未记录"}
            </dd>
          </div>
        )}
        <div>
          <dt>采集时间</dt>
          <dd>{displayDate(source.acquiredAt)}</dd>
        </div>
        <div>
          <dt>扫描轴</dt>
          <dd>
            {axis.label ?? axisNames[axis.name] ?? axis.name} · {value(axis.values[0])}–
            {value(axis.values.at(-1), axis.unit)} · {axis.values.length} 点
          </dd>
        </div>
        {c && (
          <>
            <div>
              <dt>驱动序列</dt>
              <dd>
                {value(c.durationS == null ? null : c.durationS * 1e9, "ns")} × {value(c.repeats)} ·{" "}
                {c.shape ?? "包络未记录"}
              </dd>
            </div>
            <div>
              <dt>读出频率</dt>
              <dd>{value(c.readoutHz == null ? null : c.readoutHz * 1e-9, "GHz")}</dd>
            </div>
            <div>
              <dt>采样</dt>
              <dd>
                {value(c.captures)} 个 capture × {value(c.blocksPerCapture)} 块 × {value(c.shotsPerBlock)} shots
              </dd>
            </div>
          </>
        )}
      </dl>
      <details>
        <summary>来源与文件摘要</summary>
        <dl>
          <div>
            <dt>工作流</dt>
            <dd>{source.workflowId}</dd>
          </div>
          <div>
            <dt>尝试</dt>
            <dd>{source.attemptId}</dd>
          </div>
          <div>
            <dt>操作</dt>
            <dd>{source.operationId}</dd>
          </div>
          <div>
            <dt>计划 SHA-256</dt>
            <dd>{source.planHash}</dd>
          </div>
          <div>
            <dt>原始数据 SHA-256</dt>
            <dd>
              {source.rawSha256 ??
                source.artifacts?.find(artifact => artifact.name === "raw_scan.npz")?.sha256 ??
                "未记录"}
            </dd>
          </div>
        </dl>
      </details>
    </section>
  );
}

const optionFields = [
  ["detuningHz", "失谐", "Hz", -1e7, 1e7, "0"],
  ["t1S", "T₁", "s", 1e-7, 10, "关闭弛豫项"],
  ["tphiS", "纯退相干时间", "s", 1e-7, 10, "关闭退相干项"],
  ["rtol", "相对容差", "", 1e-10, 1e-4, "1e-7"],
  ["atol", "绝对容差", "", 1e-12, 1e-5, "1e-9"],
] as const;

function evidence(value: unknown): string {
  if (value == null) return "";
  if (Array.isArray(value)) return value.map(evidence).filter(Boolean).join(" · ");
  if (typeof value === "object")
    return Object.entries(value)
      .map(([key, item]) => `${evidenceLabels[key] ?? metrics[key] ?? key} ${evidence(item)}`)
      .join(" · ");
  return typeof value === "number" ? format(value) : String(value);
}

function metricUnit(key: string, axis: Axis, answer: Comparison) {
  if (key.endsWith("Hz")) return "Hz";
  if (key.endsWith("S")) return "s";
  if (/[Pp]eriod|PiAmplitude/.test(key) && key !== "periodComparable") return answer.periodUnit ?? axis.unit;
  return ["meanBias", "rmse", "projectedContrast"].includes(key) ? answer.unit : "";
}

function NativeCalculationSteps({ job }: { job: Job }) {
  const plan = job.plan;
  if (!plan) return null;
  const axes = plan.axes;
  const axis = axes[0];
  const method = job.procedureId ?? plan.procedureId;
  const simulation = job.mode === "simulation" || (!job.mode && !job.calibrationSource);
  const model = job.model;
  const fit = model?.calibrationFit as { period?: number } | null | undefined;
  const archived = Boolean(job.comparison && job.status === "completed");
  const score = job.comparison?.metrics;
  const status = (done: boolean, started: boolean) =>
    done ? "已完成" : !started ? "待执行" : statuses[job.status] ?? job.status;
  const engine = `QuTiP ${job.engineVersion ?? ""}`.trim();
  const solver = method.startsWith("sq_")
    ? "mesolve 按脉冲与空闲段演化密度矩阵"
    : method.startsWith("pair_") ? "双比特矩阵指数演化" : "相干稳态的场算符期望值";
  const parameters = [finite(model?.driveGainHzPerAU) && `驱动增益 ${value(model.driveGainHzPerAU / 1e6, "MHz/a.u.")}`,
    finite(model?.t1S) && `T₁ ${value(model.t1S * 1e6, "μs")}`,
    finite(model?.resonanceHz) && `腔频 ${value(model.resonanceHz / 1e9, "GHz")}`,
    finite(model?.couplingHz) && `交换耦合 ${value(model.couplingHz / 1e6, "MHz")}`].filter(Boolean);
  return (
    <section className="qutip-native-process" aria-label="QuTiP 运算过程" data-run-id={job.id}>
      <h4>QuTiP 运算过程</h4>
      <ol>
        <li data-step="plan">
          <strong>冻结扫描计划</strong><small>{job.planHash || plan.planHash ? "已登记" : "计划已载入"}</small>
          <p>{[plan.orderedQubits.join(" → "), methods[method] ?? method, `${job.total} 点`].join(" · ")}</p>
          {axes.map(a => <p key={a.name}>{a.label ?? axisNames[a.name] ?? a.name} {value(a.values[0])}–{value(a.values.at(-1), a.unit)}</p>)}
        </li>
        <li data-step="model">
          <strong>{simulation ? "确定模型参数" : "首测校准模型"}</strong><small>{model ? "已登记" : status(false, job.status !== "queued")}</small>
          {axis && finite(fit?.period) && <p>首测拟合周期 {value(fit.period, axis.unit)}</p>}
          {parameters.length > 0 && <p>{parameters.join(" · ")}</p>}
        </li>
        <li data-step="predict">
          <strong>逐点求解</strong><small>{status(Boolean(job.predictionHash), !!model && job.status !== "queued")}</small>
          <p>{engine} · {solver}</p>
          <p>{job.completed} / {job.total} 点{job.predictionFrozenAt && ` · 预测已于 ${displayDate(job.predictionFrozenAt)} 冻结`}</p>
        </li>
        <li data-step="validate">
          <strong>{simulation ? "汇总仿真结果" : "独立复测评分"}</strong><small>{status(archived, !!job.predictionHash)}</small>
          {archived && job.comparison && <p>{simulation ? "仅仿真" : `复测曲线 ${job.comparison.rows.length} 个扫描坐标`}</p>}
          {score && finite(score.periodBias) && <p>复测周期 − 预测周期 {value(score.periodBias, job.comparison?.periodUnit ?? axis?.unit)}</p>}
          {score && finite(score.rmse) && <p>RMSE {value(score.rmse, job.comparison?.unit)}</p>}
          {archived && job.endedAt && <p>{displayDate(job.endedAt)}</p>}
        </li>
      </ol>
    </section>
  );
}

function Diagnosis({ items }: { items: Diagnostic[] }) {
  return (
    <section>
      <h4>差异诊断</h4>
      <div className="qutip-grid">
        {items.map((item, index) => (
          <article className="qutip-source" key={index}>
            <h5>{item.title}</h5>
            <p>
              {evidence(item.observation)} {item.status}
            </p>
            {item.nextStep != null && <p>下一项验证 · {evidence(item.nextStep)}</p>}
            {(item.evidence != null || item.sources != null) && (
              <details>
                <summary>依据与来源</summary>
                {item.evidence != null && <p>{evidence(item.evidence)}</p>}
                {item.sources != null && <p>{evidence(item.sources)}</p>}
              </details>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}

function ComparisonView({
  job,
  Plot,
  onMask,
  busy,
}: {
  job: Job;
  Plot: Plot;
  onMask: (point: number, reason: string | null) => void;
  busy: boolean;
}) {
  const [selected, setSelected] = useState<number>();
  const [reason, setReason] = useState("");
  const answer = job.comparison;
  const axis = job.plan?.axes[0] ?? job.targetSource?.axes[0];
  if (!axis) return null;
  const rows =
    answer?.rows.filter((row): row is Point => !Array.isArray(row.coordinate)) ??
    axis.values.map((coordinate, index) => {
      const point = job.predictions?.[index];
      return { coordinate, population: typeof point === "number" ? point : undefined } as Point;
    });
  const selectedPoint = selected === undefined ? undefined : rows[selected];
  const pointMask = selectedPoint && (selectedPoint.exclusionReason ?? job.mask?.[String(selectedPoint.coordinate)]);
  const makeSeries = (
    name: string,
    unit: string,
    field: "measured" | "predicted" | "population" | "residual" | "i" | "q",
  ): PlotSeries => ({
    name,
    x: rows.map(row => row.coordinate),
    y: rows.map(row => row[field] ?? null),
    pointsOnly: ["i", "q", "measured", "residual"].includes(field),
    xUnit: axis.unit,
    yUnit: unit,
  });
  const plot = (label: string, series: PlotSeries[]) => (
    <Plot label={label} series={series} cursor={selected} onPoint={setSelected} />
  );
  const comparable = rows.some(row => finite(row.residual));
  const hasProjection = answer?.quantity === "iq_projection" && rows.some(row => finite(row.measured));
  const hasIQ = rows.some(row => finite(row.i) || finite(row.q));
  const unit = answer?.unit ?? "ADC";
  const residualMetric = answer?.metrics.comparableCount;
  const field = answer?.predictionQuantity ?? "p1";
  const modelQuantity = observableLabels[field] ?? field;
  const modelUnit = observableUnit(field);
  const quantity =
    answer?.quantity === "iq_projection" ? "I/Q 投影" : answer?.quantity?.startsWith("iq_") ? "I" : answer?.quantity;
  return (
    <div className="qutip-result">
      {answer?.reason && <p className="qutip-notice">{answer.reason}</p>}
      {answer?.physicalAcceptance && <small>{answer.physicalAcceptance}</small>}
      {answer && (
        <dl className="qutip-metrics">
          {Object.entries(answer.metrics)
            .filter(([key, v]) => key in metrics && (v === null || finite(v)))
            .map(([key, n]) => (
              <div key={key}>
                <dt>{metrics[key]}</dt>
                <dd>{value(n, metricUnit(key, axis, answer))}</dd>
              </div>
            ))}
        </dl>
      )}
      {comparable ? (
        <>
          {plot(`${quantity ?? "同观测量"} · 实测与预测`, [
            makeSeries("独立复测", unit, "measured"),
            makeSeries("QuTiP 预测", unit, "predicted"),
          ])}
          {plot("残差 · 实测 − 预测", [
            makeSeries("残差", unit, "residual"),
            { ...makeSeries("零偏差", unit, "residual"), y: rows.map(() => 0), pointsOnly: false },
          ])}
          {finite(residualMetric) && <p>残差统计使用 {residualMetric} 个有效配对点。</p>}
        </>
      ) : hasProjection || hasIQ ? (
        <NativeObservableChart
          observed={
            hasProjection
              ? [makeSeries("实测投影", unit, "measured")]
              : [makeSeries("实测 I", unit, "i"), makeSeries("实测 Q", unit, "q")]
          }
          simulated={[makeSeries(modelQuantity, modelUnit, "population")]}
          xLabel={axis.label ?? axisNames[axis.name] ?? axis.name}
          cursor={selected}
          onPoint={setSelected}
        />
      ) : (
        plot(`QuTiP 预测 · ${modelQuantity}`, [makeSeries(modelQuantity, modelUnit, "population")])
      )}
      {rows.length > 0 && (
        <details className="qutip-points" open={!!selectedPoint || undefined}>
          <summary>逐点数据</summary>
          {selectedPoint && (
            <section className="qutip-point">
              <h4>扫描点 {value(selectedPoint.coordinate, axis.unit)}</h4>
              {job.targetSource && <p>复测操作 {job.targetSource.operationId}</p>}
              {selectedPoint.captures?.length ? (
                <ul>
                  {selectedPoint.captures.map((item, index) => (
                    <li key={index}>
                      capture {item.capture} · 归档行 {value(item.archiveRow)} · I {value(item.meanI, unit)} · Q{" "}
                      {value(item.meanQ, unit)} · 块间 σ(I) {value(item.stdI, unit)} · σ(Q) {value(item.stdQ, unit)} ·{" "}
                      {item.blocks?.length ?? 0} 块
                      {!!item.blocks?.length && (
                        <details>
                          <summary>块数据</summary>
                          <ul>
                            {item.blocks.map((block, i) => (
                              <li key={i}>{evidence(block)}</li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>该点暂无复测分块记录。</p>
              )}
              {answer && (
                <div className="science-actions">
                  {pointMask ? (
                    <>
                      <span>排除原因 {pointMask}</span>
                      <button disabled={busy} onClick={() => onMask(selectedPoint.coordinate, null)}>
                        恢复此点
                      </button>
                    </>
                  ) : (
                    <>
                      <label>
                        排除原因 <input value={reason} onChange={e => setReason(e.target.value)} maxLength={250} />
                      </label>
                      <button
                        disabled={busy || !reason.trim()}
                        onClick={() => {
                          onMask(selectedPoint.coordinate, reason.trim());
                          setReason("");
                        }}
                      >
                        排除此点
                      </button>
                    </>
                  )}
                </div>
              )}
            </section>
          )}
          <div className="science-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>
                    {axis.label ?? axisNames[axis.name] ?? axis.name} ({axis.unit})
                  </th>
                  <th>预测 {modelQuantity}</th>
                  <th>
                    实测 {quantity ?? "读数"} ({unit})
                  </th>
                  <th>预测读数</th>
                  <th>实测 − 预测</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((point, index) => (
                  <tr key={point.coordinate} className={index === selected ? "qutip-selected" : undefined}>
                    <td>
                      <button
                        onClick={() => {
                          setSelected(index);
                          setReason("");
                        }}
                      >
                        {value(point.coordinate)}
                      </button>
                    </td>
                    <td>{value(point.population)}</td>
                    <td>{value(point.measured)}</td>
                    <td>{value(point.predicted)}</td>
                    <td>{value(point.residual)}</td>
                    <td>
                      {point.exclusionReason ??
                        job.mask?.[String(point.coordinate)] ??
                        (point.missing
                          ? "缺点"
                          : finite(point.residual)
                            ? "可比"
                            : finite(point.measured)
                              ? "观测量不同"
                              : "待计算")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {!!answer?.diagnostics?.length && <Diagnosis items={answer.diagnostics} />}
    </div>
  );
}

function ExplorationView({
  job,
  Plot,
  onMask,
  busy,
}: {
  job: Job;
  Plot: Plot;
  onMask: (coordinate: number[], reason: string | null) => void;
  busy: boolean;
}) {
  const axes = (job.plan?.axes ?? job.targetSource?.axes ?? []).map(axis => ({
    ...axis,
    label: axis.label ?? axisNames[axis.name],
  }));
  const [axis] = axes;
  if (!axis) return null;
  const predictions = job.predictions ?? [];
  const rows = job.comparison?.rows?.length
    ? job.comparison.rows
    : predictions.map((point, index) => {
        const coordinate =
          axes.length === 2
            ? [axis.values[Math.floor(index / axes[1].values.length)], axes[1].values[index % axes[1].values.length]]
            : axis.values[index];
        return typeof point === "number" ? { coordinate, population: point } : { coordinate, observables: point };
      });
  const grid = rows.filter((row): row is GridPoint => Array.isArray(row.coordinate));
  const points = rows.filter((row): row is Point => !Array.isArray(row.coordinate));
  const observables = Array.from(new Set(points.flatMap(p => Object.keys(p.observables ?? {}))));
  const single = (name: string, read: (point: Point) => number | null | undefined): PlotSeries => ({
    name: observableLabels[name] ?? name,
    x: points.map(p => p.coordinate),
    y: points.map(p => read(p) ?? null),
    xUnit: axis.unit,
    yUnit: observableUnit(name),
  });
  const series = observables.length
    ? observables.map(name => single(name, p => p.observables?.[name]))
    : [single("预测 P₁", p => p.population)];
  return (
    <section className="qutip-result">
      {job.comparison?.reason && <p className="qutip-notice">{job.comparison.reason}</p>}
      {job.comparison?.physicalAcceptance && <small>{job.comparison.physicalAcceptance}</small>}
      {!!job.comparison && (
        <dl className="qutip-metrics">
          {Object.entries(job.comparison.metrics)
            .filter(([, v]) => finite(v))
            .map(([key, v]) => (
              <div key={key}>
                <dt>{metrics[key] ?? observableLabels[key] ?? key}</dt>
                <dd>{value(v, metricUnit(key, axis, job.comparison!))}</dd>
              </div>
            ))}
        </dl>
      )}
      {axes.length === 2 && grid.length > 0 ? (
        <QutipGrid
          axes={axes}
          rows={grid}
          Plot={Plot}
          unit={job.comparison?.unit}
          onMask={job.comparison && job.mode !== "simulation" ? onMask : undefined}
          busy={busy}
        />
      ) : (
        series.length > 0 && points.length > 0 && <Plot series={series} label="QuTiP 模型预测" />
      )}
      {!!job.comparison?.diagnostics?.length && <Diagnosis items={job.comparison.diagnostics} />}
    </section>
  );
}

interface QutipProps {
  gateway: WorkspaceGateway;
  source?: ResultComparisonSource;
  reportId?: string;
  records: ScienceRecord[];
  Plot: Plot;
}

export default function QutipComparison({ gateway, source, reportId, records, Plot }: QutipProps) {
  const [publications, setPublications] = useState<PublicationCatalog>();
  const [publicationId, setPublicationId] = useState(() =>
    source || reportId ? "" : new URLSearchParams(globalThis.location?.search).get(PUBLICATIONS_QUERY) ?? "",
  );
  const [publicationError, setPublicationError] = useState("");
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const publication = useMemo(() => selectPublication(publications, publicationId), [publications, publicationId]);
  const [sources, setSources] = useState<Source[]>([]);
  const [version, setVersion] = useState<string | null>();
  const [calibration, setCalibration] = useState("");
  const [target, setTarget] = useState("");
  const [readout, setReadout] = useState("");
  const [catalog, setCatalog] = useState<Method[]>([]);
  const [methodId, setMethod] = useState("sq_rabi_amplitude");
  const selectedMethod = useRef(methodId);
  selectedMethod.current = methodId;
  const [chip, setChip] = useState("");
  const [chips, setChips] = useState<PublishedConfiguration[]>([]);
  const [qubits, setQubits] = useState<string[]>([]);
  const [jobId, setJobId] = useState(reportId ?? "");
  const [job, setJob] = useState<Job>();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [changed, setChanged] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [fields, setFields] = useState<Record<string, string>>({ levels: "2", seed: "0" });
  const submission = useRef<{ signature: string; id: string } | undefined>(undefined);
  const pending = useRef(false);
  const restored = useRef("");
  const method = catalog.find(item => item.id === methodId);
  const paired = methodId.startsWith("pair_");
  const [axisDraft, setAxisDraft] = useState<string[]>([]);
  const chosenAxes =
    method?.axes.map((axis, index) => ({
      ...axis,
      values:
        axisDraft[index] == null
          ? axis.values
          : axisDraft[index]
              .trim()
              .split(/[,，\s]+/)
              .filter(Boolean)
              .map(Number),
    })) ?? [];
  const validAxes =
    chosenAxes.length > 0 &&
    chosenAxes.every(
      axis =>
        axis.values.length >= 2 &&
        axis.values.length <= 401 &&
        axis.values.every((v, i) => Number.isFinite(v) && (i === 0 || v > axis.values[i - 1])),
    ) &&
    chosenAxes.reduce((count, axis) => count * axis.values.length, 1) <= 2500;
  const matching = sources.filter(
    s =>
      source &&
      s.workflowId === source.workflowId &&
      s.nodeId === source.nodeId &&
      s.attemptId === source.attemptId &&
      (!source.operationId || s.operationId === source.operationId) &&
      (!source.stage || s.stage === source.stage),
  );
  const bound = matching.length === 1 ? matching[0] : undefined;
  useEffect(() => {
    let live = true;
    setPublicationError("");
    gateway
      .get<PublicationCatalog>(endpoint + "/publications")
      .then(result => {
        if (live) setPublications(result);
      })
      .catch(e => {
        if (live) setPublicationError(errorText(e));
      });
    return () => {
      live = false;
    };
  }, [gateway, catalogAttempt]);
  useEffect(() => {
    if (publicationId !== "1" || !publications) return;
    const id = initialPublication(publications)?.id ?? "";
    setPublicationId(id);
    if (id) {
      const url = new URL(location.href);
      url.searchParams.set(PUBLICATIONS_QUERY, id);
      history.replaceState(null, "", url);
    }
  }, [publicationId, publications]);
  useEffect(() => {
    let live = true;
    setError("");
    void gateway
      .get<{ sources: Source[]; engineVersion: string | null; methods?: Method[] }>(endpoint + "/sources")
      .then(data => {
        if (!live) return;
        setVersion(data.engineVersion);
        setSources(data.sources);
        setCatalog(data.methods ?? []);
        const linked = data.sources.filter(
          s =>
            source &&
            s.workflowId === source.workflowId &&
            s.nodeId === source.nodeId &&
            s.attemptId === source.attemptId &&
            (!source.operationId || s.operationId === source.operationId) &&
            (!source.stage || s.stage === source.stage),
        );
        const first = linked[0] && linked.length === 1 ? linked[0] : undefined;
        const defaultPair = stationPair(data.sources, experimentKey(selectedMethod.current), "Q11");
        const related = first
          ? data.sources.filter(
              s =>
                s.workflowId === first.workflowId &&
                s.attemptId === first.attemptId &&
                s.procedureId === first.procedureId,
            )
          : defaultPair ? [defaultPair.first, defaultPair.second] : [];
        if ((!source && !reportId) || first) {
          if (first) {
            setMethod(first.procedureId);
            setQubits(first.orderedQubits);
          }
          setCalibration(current => current || related.find(s => s.stage === "measure")?.id || "");
          setTarget(current => current || related.find(s => s.stage === "verify")?.id || "");
        }
      })
      .catch(e => {
        if (live) setError(errorText(e));
      });
    return () => {
      live = false;
    };
  }, [gateway, source, reportId, loadAttempt]);
  useEffect(() => {
    let live = true;
    void gateway
      .get<Configuration[] | { items: Configuration[] }>("/chips")
      .then(value => {
        if (live) setChips(publishedVersions(Array.isArray(value) ? value : (value.items ?? [])));
      })
      .catch(() => {
        if (live) setChips([]);
      });
    return () => {
      live = false;
    };
  }, [gateway]);
  useEffect(() => {
    let live = true;
    void gateway
      .get<{ jobs: Job[] }>(endpoint + "/jobs")
      .then(data => {
        if (live) setJobs(data.jobs);
      })
      .catch(e => {
        if (live) setError(errorText(e));
      });
    return () => {
      live = false;
    };
  }, [gateway, job?.status, loadAttempt]);
  useEffect(() => {
    if (!jobId || busy) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const read = async () => {
      try {
        const result = await gateway.get<Job>(endpoint + "/jobs/" + encodeURIComponent(jobId));
        if (!live) return;
        if (restored.current !== result.id) {
          restored.current = result.id;
          setMethod(result.procedureId ?? result.targetSource?.procedureId ?? "sq_rabi_amplitude");
          setQubits(result.orderedQubits ?? result.targetSource?.orderedQubits ?? []);
          setChip(result.plan?.chipVersionId ?? "");
          setAxisDraft(
            result.mode === "simulation" ? (result.plan?.axes ?? []).map(axis => axis.values.join(", ")) : [],
          );
          setCalibration(result.calibrationSource?.id ?? "");
          setTarget(result.mode === "simulation" ? "" : (result.targetSource?.id ?? ""));
          setReadout(result.readoutCalibrationId ?? "");
          setFields(
            Object.fromEntries(
              Object.entries({ levels: 2, ...result.options, seed: result.seed ?? 0 }).map(([key, value]) => [
                key,
                String(value),
              ]),
            ),
          );
        }
        setJob(result);
        if (active(result)) timer = setTimeout(read, 300);
      } catch (e) {
        if (live) setError(errorText(e));
      }
    };
    void read();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [gateway, jobId, busy, loadAttempt]);
  const historySelection = (id: string, explicitReport = true) => {
    restored.current = "";
    setJob(undefined);
    setError("");
    setChanged(false);
    setJobId(id);
    const url = new URL(location.href);
    url.searchParams.delete(PUBLICATIONS_QUERY);
    if (id && explicitReport) {
      url.searchParams.set(JOB_QUERY, id);
      url.searchParams.delete("qutipSetup");
    } else {
      url.searchParams.delete(JOB_QUERY);
      url.searchParams.set("qutipSetup", "1");
    }
    history.replaceState(null, "", url);
  };
  const edit = () => {
    if (jobId) historySelection("");
    setChanged(true);
  };
  const field = (name: string, v: string) => {
    setFields(values => ({ ...values, [name]: v }));
    edit();
  };
  const selectMethod = (id: string) => {
    const definition = catalog.find(item => item.id === id);
    const associated = sources.filter(s => s.procedureId === id);
    setMethod(id);
    setCalibration(associated.find(s => s.stage === "measure")?.id ?? "");
    setTarget(associated.find(s => s.stage === "verify")?.id ?? "");
    setReadout("");
    setAxisDraft([]);
    setQubits(
      definition?.orderedQubits ?? associated[0]?.orderedQubits ?? (id.startsWith("pair_") ? ["Q11", "Q18"] : ["Q11"]),
    );
    const useMeasured = associated.some(s => s.stage === "measure") && associated.some(s => s.stage === "verify");
    setFields(
      Object.fromEntries(
        Object.entries({
          levels: id.startsWith("pair_") ? 3 : 2,
          seed: 0,
          ...(!useMeasured && definition?.modelDefaults),
        })
          .filter(([, value]) => value != null)
          .map(([key, value]) => [key, String(value)]),
      ),
    );
    edit();
  };
  async function run(pair?: ReturnType<typeof stationPair>) {
    if (pending.current) return;
    pending.current = true;
    if (jobId) historySelection("");
    setBusy(true);
    setError("");
    try {
      const options = pair ? { levels: 2 } : Object.fromEntries(
        Object.entries(fields)
          .filter(([key, v]) => key !== "seed" && v.trim() && (key !== "anharmonicityHz" || fields.levels === "3"))
          .map(([key, v]) => [key, Number(v)]),
      );
      const request =
        pair ? { calibrationId: pair.first.id, targetId: pair.second.id } : calibration && target
          ? { calibrationId: calibration, targetId: target, ...(readout && { readoutCalibrationId: readout }) }
          : { procedureId: methodId, orderedQubits: qubits, axes: chosenAxes, ...(chip && { chipVersionId: chip }) };
      const payload = { ...request, model: options, seed: pair ? 0 : Number(fields.seed) };
      const signature = JSON.stringify(payload);
      if (submission.current?.signature !== signature) submission.current = { signature, id: operationId() };
      const created = await gateway.write<Job>(endpoint + "/jobs", { ...payload, operationId: submission.current.id });
      if (pair) {
        setPublicationId("");
        selectMethod(pair.first.procedureId);
        setCalibration(pair.first.id);
        setTarget(pair.second.id);
      }
      historySelection(created.id, false);
      setJob(created);
      submission.current = undefined;
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
      pending.current = false;
    }
  }
  async function action(kind: string, body: Record<string, unknown> = {}) {
    if (!job || pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      setJob(await gateway.write<Job>(endpoint + "/jobs/" + encodeURIComponent(job.id) + "/" + kind, body));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
      pending.current = false;
    }
  }
  const first = job?.calibrationSource ?? sources.find(s => s.id === calibration);
  const second = job?.mode === "simulation" ? undefined : (job?.targetSource ?? sources.find(s => s.id === target));
  const archived = sources.filter(s => s.procedureId === methodId);
  const experiment = publication ? (publication.curve?.experiment ?? "reference") : experimentKey(methodId);
  const pairedArchive = publication?.curve && stationPair(sources, experiment, "Q11");
  const archivedExperiments = useMemo(() => {
    const experiments = new Set(sources.map(s => experimentKey(s.procedureId)));
    return new Set([...experiments].filter(key => stationPair(sources, key)));
  }, [sources]);
  const nativeMethods = useMemo(() => {
    const options = [...catalog];
    if (!options.some(m => m.id === "sq_rabi_amplitude") && sources.some(s => s.procedureId === "sq_rabi_amplitude"))
      return [{ id: "sq_rabi_amplitude", label: methods.sq_rabi_amplitude }, ...options];
    return options;
  }, [catalog, sources]);
  const matchingMethod = nativeMethods.find(m => experimentKey(m.id) === experiment);
  const experimentSources = sources.filter(s => experimentKey(s.procedureId) === experiment);
  const experimentJobs = jobs.filter(
    j =>
      j.status === "completed" &&
      (j.procedureId || j.targetSource?.procedureId) &&
      experimentKey(j.procedureId ?? j.targetSource!.procedureId) === experiment,
  );
  const nativeDatasets = [
    ...(matchingMethod
      ? [
          {
            id: "setup",
            label: experimentSources.length
              ? [...new Set(experimentSources.map(s => s.orderedQubits.join(" → ")))].join("、") + " · 采集记录"
              : matchingMethod.label + " · 仿真参数",
          },
        ]
      : []),
    ...experimentJobs.map(j => ({
      id: "job-" + j.id,
      label:
        (j.orderedQubits ?? j.targetSource?.orderedQubits ?? []).join(" → ") +
        " · " +
        displayDate(j.createdAt) +
        ((j.mode ?? (j.calibrationSource ? "comparison" : "simulation")) === "simulation" ? " · 仿真" : " · 对照"),
    })),
  ];
  if (jobId && !publicationId && !nativeDatasets.some(d => d.id === "job-" + jobId)) {
    nativeDatasets.push({
      id: "job-" + jobId,
      label: job
        ? [job.orderedQubits?.join(" → "), displayDate(job.createdAt), job.mode === "simulation" ? "仿真" : "对照", statuses[job.status]]
            .filter(Boolean).join(" · ")
        : "正在载入记录…",
    });
  }
  const choosePublication = (id: string) => {
    if (!id) return;
    if (jobId) historySelection("");
    setPublicationId(id);
    const url = new URL(location.href);
    url.searchParams.delete(JOB_QUERY);
    url.searchParams.delete("qutipSetup");
    url.searchParams.set(PUBLICATIONS_QUERY, id);
    history.replaceState(null, "", url);
  };
  const chooseNative = (method: string, id?: string) => {
    setPublicationId("");
    selectMethod(method);
    historySelection(id ?? "");
  };
  const pickExperiment = (key: string, native?: string) => {
    const curves = publications?.sources.flatMap(p => p.curves.filter(c => c.experiment === key)) ?? [];
    const preferred =
      curves.find(c => c.hasLocalModel && c.hasAuthorModel) ?? curves.find(c => c.hasLocalModel) ?? curves[0];
    if (native && stationPair(sources, key)) chooseNative(native);
    else if (preferred && (publication || !native)) choosePublication(preferred.id);
    else if (native) chooseNative(native);
    else if (preferred) choosePublication(preferred.id);
  };
  const pickDataset = (id: string, native?: string) => {
    if (id.startsWith("source-")) {
      const paper = publications?.sources.find(p => "source-" + p.id === id);
      if (paper) choosePublication(paper.curves.find(c => c.experiment === experiment)?.id ?? id);
    } else if (native) {
      chooseNative(native, id.startsWith("job-") ? id.slice(4) : undefined);
    }
  };
  const isExploration = methodId !== "sq_rabi_amplitude" && (!calibration || !target);
  const availableResources = chips.find(v => v.id === chip)?.qubits ?? [];
  const targetCount = paired ? 2 : 1;
  const validQubits =
    qubits.slice(0, targetCount).length === targetCount &&
    qubits.slice(0, targetCount).every(q => q.trim()) &&
    new Set(qubits.slice(0, targetCount)).size === targetCount;
  const inactive =
    !version || busy || active(job) || !(isExploration ? validAxes && validQubits : calibration && target);
  const calibrationCandidates = records.filter(
    r =>
      r.kind === "readout_calibration" &&
      r.evidenceIntact !== false &&
      r.validity !== "stale" &&
      r.scope.resourceId === second?.orderedQubits[0] &&
      (!second?.chipVersionId || r.scope.chipVersionId === second.chipVersionId),
  );
  const header = (
    <>
      <header className="science-card-title">
        <h3>QuTiP 仿真实测对照</h3>
        <span className="science-pill">
          {version ? `QuTiP ${version}` : version === null ? "本机未安装 QuTiP" : "读取引擎…"}
        </span>
      </header>
      <ComparisonDatasetPicker
        methods={nativeMethods}
        archivedExperiments={archivedExperiments}
        catalog={publications}
        publication={publication}
        nativeMethod={methodId}
        nativeDatasets={nativeDatasets}
        datasetValue={jobId ? "job-" + jobId : "setup"}
        disabled={busy}
        onExperiment={pickExperiment}
        onDataset={pickDataset}
        onCurve={choosePublication}
      />
      {publicationError && (
        <p className="science-error" role="alert">
          {publicationError} <button onClick={() => setCatalogAttempt(v => v + 1)}>重新加载数据集</button>
        </p>
      )}
    </>
  );
  if (publication && publications) {
    return (
      <article className="science-card qutip-comparison pub-workbench">
        {header}
        <PublicationComparison
          gateway={gateway}
          catalog={publications}
          paper={publication.paper}
          curve={publication.curve}
          onSelect={choosePublication}
          nativeSimulation={version && pairedArchive ? {
            procedureId: pairedArchive.first.procedureId, target: "八号机 Q11",
            run: () => { void run(pairedArchive); }, busy, error,
          } : undefined}
        />
      </article>
    );
  }
  if (publicationId && !publications && !publicationError) {
    return (
      <article className="science-card qutip-comparison pub-workbench">
        {header}
        <p role="status">正在读取数据集…</p>
      </article>
    );
  }
  return (
    <article className="science-card qutip-comparison pub-workbench">
      {header}
      {publicationId && publications && !publication && (
        <p role="status">链接中的数据已不在此目录，可重新选择数据集。</p>
      )}
      {source && version !== undefined && !bound && (
        <p className="qutip-notice">该采集尚无匹配的 QuTiP 来源。请手动选择记录。</p>
      )}
      <form
        onSubmit={e => {
          e.preventDefault();
          void run();
        }}
      >
        <div className="science-actions">
          <button className="science-primary" type="submit" disabled={inactive}>
            {busy && !job ? "正在提交…" : job ? "重新模拟" : "模拟"}
          </button>
          {changed && <span>输入已更新 · 待模拟</span>}
        </div>
        {archived.length > 0 && (
          <div className="science-form">
            <label className="science-field">
              <span>校准记录</span>
              <select
                aria-label="校准记录"
                value={calibration}
                disabled={busy}
                onChange={e => {
                  setCalibration(e.target.value);
                  edit();
                }}
                required={methodId === "sq_rabi_amplitude"}
              >
                <option value="">选择首测</option>
                {archived
                  .filter(s => s.stage === "measure")
                  .map(s => (
                    <option key={s.id} value={s.id}>
                      {sourceName(s)} · {displayDate(s.acquiredAt)}
                    </option>
                  ))}
              </select>
            </label>
            <label className="science-field">
              <span>验证记录</span>
              <select
                aria-label="验证记录"
                value={target}
                disabled={busy}
                onChange={e => {
                  setTarget(e.target.value);
                  setReadout("");
                  edit();
                }}
                required={methodId === "sq_rabi_amplitude"}
              >
                <option value="">选择复测</option>
                {archived
                  .filter(s => s.stage === "verify")
                  .map(s => (
                    <option key={s.id} value={s.id}>
                      {sourceName(s)} · {displayDate(s.acquiredAt)}
                    </option>
                  ))}
              </select>
            </label>
          </div>
        )}
        {isExploration && (
          <section className="qutip-source">
            <h4>{paired ? "仅仿真" : "探索仿真"}</h4>
            {paired && !job?.missingData?.length && (
              <>
                <p>完成实测对照需要</p>
                <ul>
                  {(
                    method?.requiredData ?? [
                      "匹配当前有序比特对与实验的原始采集",
                      "已执行控制计划与扫描轴",
                      "独立联合读出标定",
                    ]
                  ).map(item => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </>
            )}
            <div className="science-form">
              <label className="science-field">
                <span>芯片版本</span>
                <select
                  value={chip}
                  disabled={busy}
                  onChange={e => {
                    setChip(e.target.value);
                    setQubits([]);
                    edit();
                  }}
                >
                  <option value="">模型示例 · 未关联芯片</option>
                  {chips.map(item => (
                    <option key={item.id} value={item.id}>
                      {item.choiceLabel}
                    </option>
                  ))}
                </select>
              </label>
              {Array.from({ length: targetCount }, (_, index) => {
                const label = paired ? (index === 0 ? "控制比特" : "目标比特") : "比特";
                const onChange = (id: string) => {
                  setQubits(current =>
                    Array.from({ length: targetCount }, (_, i) => (i === index ? id : (current[i] ?? ""))),
                  );
                  edit();
                };
                return (
                  <label key={index} className="science-field">
                    <span>{label}</span>
                    {chip ? (
                      <select
                        aria-label={label}
                        value={qubits[index] ?? ""}
                        disabled={busy}
                        required
                        onChange={e => onChange(e.target.value)}
                      >
                        <option value="">选择比特</option>
                        {availableResources.map(q => (
                          <option key={q.id} value={q.id}>
                            {q.label || q.id}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        aria-label={label}
                        value={qubits[index] ?? ""}
                        disabled={busy}
                        required
                        onChange={e => onChange(e.target.value)}
                      />
                    )}
                  </label>
                );
              })}
            </div>
            <details>
              <summary>探索扫描坐标</summary>
              <div className="science-form">
                {method?.axes.map((axis, index) => (
                  <label key={axis.name} className="science-field">
                    <span>
                      {axis.label ?? axisNames[axis.name] ?? axis.name} ({axis.unit})
                    </span>
                    <input
                      value={axisDraft[index] ?? axis.values.join(", ")}
                      disabled={busy}
                      onChange={e => {
                        const v = e.target.value;
                        setAxisDraft(previous => {
                          const copy = previous.slice();
                          copy[index] = v;
                          return copy;
                        });
                        edit();
                      }}
                    />
                    <small>用逗号分隔递增的采样坐标</small>
                  </label>
                ))}
              </div>
            </details>
          </section>
        )}
        {!isExploration && (
          <label className="science-field">
            <span>独立读出标定</span>
            <select
              value={readout}
              disabled={!second?.readoutCalibrationContext || busy}
              onChange={event => {
                setReadout(event.target.value);
                edit();
              }}
            >
              <option value="">
                {second?.readoutCalibrationContext ? "未选择 · 按周期对照" : "来源缺少独立标定所需的读出配置"}
              </option>
              {calibrationCandidates.map(r => (
                <option key={r.id} value={r.id}>
                  {r.result?.fileName ?? r.label ?? r.id}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="qutip-grid">
          {first && <SourceCard source={first} />} {second && <SourceCard source={second} />}
        </div>
        <details className="qutip-options">
          <summary>模型参数与求解设置</summary>
          <div className="science-form">
            <label className="science-field">
              <span>模型能级</span>
              <select value={fields.levels} disabled={busy || paired} onChange={e => field("levels", e.target.value)}>
                {!paired && <option>2</option>}
                <option>3</option>
              </select>
            </label>
            {fields.levels === "3" && (
              <label className="science-field">
                <span>非谐性 (Hz)</span>
                <input
                  type="number"
                  step="any"
                  min={-5e8}
                  max={-1e8}
                  required={!paired}
                  value={fields.anharmonicityHz ?? ""}
                  disabled={busy}
                  onChange={e => field("anharmonicityHz", e.target.value)}
                />
              </label>
            )}
            {optionFields.map(([key, label, unit, min, max, placeholder]) => (
              <label className="science-field" key={key}>
                <span>
                  {label}
                  {unit && ` (${unit})`}
                </span>
                <input
                  type="number"
                  step="any"
                  min={min}
                  max={max}
                  placeholder={placeholder}
                  value={fields[key] ?? ""}
                  disabled={busy}
                  onChange={e => field(key, e.target.value)}
                />
              </label>
            ))}
            {Object.keys(method?.modelDefaults ?? {})
              .filter(key => key in modelFields)
              .map(key => {
                const [label, min, max] = modelFields[key];
                return (
                  <label className="science-field" key={key}>
                    <span>{label}</span>
                    <input
                      type="number"
                      step="any"
                      min={min}
                      max={max}
                      value={fields[key] ?? ""}
                      disabled={busy}
                      placeholder={finite(method?.modelDefaults[key]) ? String(method?.modelDefaults[key]) : "模型默认"}
                      onChange={e => field(key, e.currentTarget.value)}
                    />
                  </label>
                );
              })}
            <label className="science-field">
              <span>随机种子</span>
              <input
                type="number"
                step="1"
                min="0"
                max="4294967295"
                required
                value={fields.seed}
                disabled={busy}
                onChange={e => field("seed", e.target.value)}
              />
            </label>
          </div>
        </details>
      </form>
      <label className="science-field qutip-history">
        <span>仿真历史</span>
        <select aria-label="仿真历史" value={jobId} disabled={busy} onChange={e => historySelection(e.target.value)}>
          <option value="">选择记录</option>
          {jobId && !jobs.some(j => j.id === jobId) && <option value={jobId}>{jobId}</option>}
          {jobs.map(j => (
            <option key={j.id} value={j.id}>
              {displayDate(j.createdAt)} · {(j.orderedQubits ?? j.targetSource?.orderedQubits)?.join(" → ")} ·{" "}
              {statuses[j.status] ?? j.status}
            </option>
          ))}
        </select>
      </label>
      {error && (
        <div role="alert" className="science-error">
          {error} <button onClick={() => setLoadAttempt(v => v + 1)}>重新读取</button>
        </div>
      )}
      {jobId && !job && !error && <p role="status">正在载入仿真记录…</p>}
      {job && (
        <>
          <div className="qutip-run">
            <span role="status">
              {statuses[job.status] ?? job.status} · {job.completed} / {job.total} 点
              {job.completed > 0 &&
                job.completed < job.total &&
                ` · 覆盖 ${Math.round((100 * job.completed) / job.total)}%`}
            </span>
            <a href={`?qutipJob=${encodeURIComponent(job.id)}#science`}>打开本次报告</a>
            {active(job) && (
              <button type="button" onClick={() => void action("cancel")} disabled={busy}>
                取消仿真
              </button>
            )}
            {["failed", "cancelled", "interrupted"].includes(job.status) && (
              <button type="button" onClick={() => void action("retry")} disabled={busy}>
                用冻结输入重试
              </button>
            )}
          </div>
          {job.error && (
            <p role="alert" className="science-error">
              {job.error}
            </p>
          )}
          <NativeCalculationSteps job={job} />
          {job.mode === "simulation" && (
            <>
              <h4>{job.orderedQubits?.length === 2 ? "仅仿真" : "探索仿真"}</h4>
              {!!job.missingData?.length && (
                <ul aria-label="完成实测对照缺少的数据">
                  {job.missingData.map(item => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              )}
            </>
          )}
          {job.completed > 0 && (job.mode === "simulation" || job.plan?.axes.length === 2) && (
            <ExplorationView
              key={job.id}
              job={job}
              Plot={Plot}
              busy={busy}
              onMask={(coordinate, reason) => void action("mask", { coordinate, reason })}
            />
          )}
          {job.completed > 0 && job.mode !== "simulation" && job.plan?.axes.length !== 2 && (
            <ComparisonView
              key={job.id}
              job={job}
              Plot={Plot}
              busy={busy}
              onMask={(coordinate, reason) => void action("mask", { coordinate, reason })}
            />
          )}
          {job.model && (
            <details>
              <summary>冻结模型与预测登记</summary>
              <dl>
                <div>
                  <dt>引擎</dt>
                  <dd>QuTiP {job.engineVersion}</dd>
                </div>
                <div>
                  <dt>参数</dt>
                  <dd>{evidence(job.model)}</dd>
                </div>
                <div>
                  <dt>模型摘要</dt>
                  <dd>{job.modelHash}</dd>
                </div>
                <div>
                  <dt>预测摘要</dt>
                  <dd>{job.predictionHash}</dd>
                </div>
                <div>
                  <dt>预测冻结时间</dt>
                  <dd>{displayDate(job.predictionFrozenAt)}</dd>
                </div>
              </dl>
            </details>
          )}
          {job.status === "completed" && (
            <div className="science-actions qutip-exports">
              {(["html", "csv", "json"] as const).map(kind => (
                <a
                  key={kind}
                  aria-disabled={busy}
                  href={busy ? undefined : `/api${endpoint}/jobs/${encodeURIComponent(job.id)}/export?format=${kind}`}
                  download
                >
                  {kind === "html" ? "导出 HTML 报告" : `导出 ${kind.toUpperCase()}`}
                </a>
              ))}
            </div>
          )}
        </>
      )}
    </article>
  );
}
