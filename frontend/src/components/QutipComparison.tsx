import { useEffect, useRef, useState, type ComponentType } from "react";
import { finite, formatScience as format, type PlotSeries } from "../lib/scienceModels";
import { type ResultComparisonSource } from "../lib/resultComparisonSource";
import { operationId, type WorkspaceGateway } from "../lib/workspaceGateway";
import { type ScienceRecord } from "../lib/scienceGateway";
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
};
const phaseLabels: Record<string, string> = { measure: "首测", verify: "独立复测" };
const methods: Record<string, string> = { sq_rabi_amplitude: "幅度 Rabi" };
const evidenceLabels: Record<string,string> = {
  calibrationFit:"首测拟合", independentFit:"复测独立拟合", predictedFit:"预测曲线拟合",
  contrast:"对比度", detrendedExplainedFraction:"去趋势解释方差占比", fitPoints:"拟合样点数",
  period:"周期", repeatStatistics:"分次拟合", repeatIntervalStatus:"重复性说明", capture:"采集序号",
  fit:"拟合", targetRawSha256:"复测原始数据摘要", repeatCaptureCount:"重复采集次数",
  block:"块号", shots:"有效 shots", plannedShots:"计划 shots", i:"I", q:"Q",
  levels:"能级数", detuningHz:"失谐 (Hz)", t1S:"T₁ (s)", tphiS:"纯退相干时间 (s)",
  anharmonicityHz:"非谐性 (Hz)", rtol:"相对容差", atol:"绝对容差",
};
type Axis = { name: string; unit: string; values: number[] };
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
  rows: Point[];
  quantity?: string;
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
  engineVersion?: string;
  calibrationSource?: Source;
  targetSource?: Source;
  plan?: Source;
  options?: Record<string, number>;
  seed?: number;
  model?: Record<string, unknown>;
  readoutCalibrationId?: string;
  modelHash?: string;
  predictionHash?: string;
  predictionFrozenAt?: string;
  predictions?: number[];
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
            {axis.name === "drive_amplitude" ? "驱动幅度" : axis.name} · {value(axis.values[0])}–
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
    answer?.rows ??
    axis.values.map((coordinate, index) => ({ coordinate, population: job.predictions?.[index] }) as Point);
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
  const quantity =
    answer?.quantity === "iq_projection" ? "I/Q 投影" : answer?.quantity === "iq_i" ? "I" : answer?.quantity;
  return (
    <div className="qutip-result">
      {answer?.reason && <p className="qutip-notice">{answer.reason}</p>}
      {answer?.physicalAcceptance && <small>{answer.physicalAcceptance}</small>}
      {answer && (
        <dl className="qutip-metrics">
          {Object.entries(answer.metrics)
            .filter(([key, v]) => key in metrics && typeof v !== "object" && typeof v !== "boolean")
            .map(([key, n]) => (
              <div key={key}>
                <dt>{metrics[key]}</dt>
                <dd>{value(n, /[Pp]eriod|Amplitude|PiTime/.test(key) && key !== "periodComparable" ? (answer.periodUnit ?? axis.unit) : "")}</dd>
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
          {plot("残差 · 实测 − 预测", [makeSeries("残差", unit, "residual")])}
          {finite(residualMetric) && <p>残差统计使用 {residualMetric} 个有效配对点。</p>}
        </>
      ) : (
        <div className="qutip-grid">
          {plot("QuTiP 预测 · 激发态布居 P₁", [makeSeries("预测 P₁", "概率", "population")])}
          {hasProjection
            ? plot("独立复测 · I/Q 投影", [makeSeries("实测投影", unit, "measured")])
            : hasIQ
              ? plot("独立复测 · 接收 I/Q", [makeSeries("实测 I", unit, "i"), makeSeries("实测 Q", unit, "q")])
              : null}
        </div>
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
                    {axis.name === "drive_amplitude" ? "幅度" : axis.name} ({axis.unit})
                  </th>
                  <th>预测 P₁</th>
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
      {!!answer?.diagnostics?.length && (
        <section>
          <h4>差异诊断</h4>
          <div className="qutip-grid">
            {answer.diagnostics.map((item, index) => (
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
      )}
    </div>
  );
}

export default function QutipComparison({
  gateway,
  source,
  reportId,
  records,
  Plot,
}: {
  gateway: WorkspaceGateway;
  source?: ResultComparisonSource;
  reportId?: string;
  records: ScienceRecord[];
  Plot: Plot;
}) {
  const [sources, setSources] = useState<Source[]>([]);
  const [version, setVersion] = useState<string | null>();
  const [calibration, setCalibration] = useState("");
  const [target, setTarget] = useState("");
  const [readout, setReadout] = useState("");
  const [jobId, setJobId] = useState(reportId ?? "");
  const [job, setJob] = useState<Job>();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [changed, setChanged] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [fields, setFields] = useState<Record<string, string>>({ levels: "2", seed: "0" });
  const [pendingId, setPendingId] = useState("");
  const pending = useRef(false);
  const restored = useRef("");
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
    setError("");
    void gateway
      .get<{ sources: Source[]; engineVersion: string | null }>(endpoint + "/sources")
      .then(data => {
        if (!live) return;
        setVersion(data.engineVersion);
        setSources(data.sources);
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
        const related = first
          ? data.sources.filter(
              s =>
                s.workflowId === first.workflowId &&
                s.attemptId === first.attemptId &&
                s.procedureId === first.procedureId,
            )
          : data.sources;
        if (!source || first) {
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
  }, [gateway, source, loadAttempt]);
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
          setCalibration(result.calibrationSource?.id ?? "");
          setTarget(result.targetSource?.id ?? "");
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
  const historySelection = (id: string) => {
    restored.current = "";
    setJob(undefined);
    setError("");
    setChanged(false);
    setJobId(id);
    const url = new URL(location.href);
    if (id) url.searchParams.set(JOB_QUERY, id);
    else url.searchParams.delete(JOB_QUERY);
    history.replaceState(null, "", url);
  };
  const edit = () => {
    if (jobId) historySelection("");
    setChanged(true);
    setPendingId("");
  };
  const field = (name: string, v: string) => {
    setFields(values => ({ ...values, [name]: v }));
    edit();
  };
  async function run() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    const id = pendingId || operationId();
    setPendingId(id);
    try {
      const options = Object.fromEntries(
        Object.entries(fields)
          .filter(([key, v]) => key !== "seed" && v.trim() && (key !== "anharmonicityHz" || fields.levels === "3"))
          .map(([key, v]) => [key, Number(v)]),
      );
      const created = await gateway.write<Job>(endpoint + "/jobs", {
        calibrationId: calibration,
        targetId: target,
        model: options,
        seed: Number(fields.seed),
        operationId: id,
        ...(readout && { readoutCalibrationId: readout }),
      });
      historySelection(created.id);
      setJob(created);
      setPendingId("");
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
  const second = job?.targetSource ?? sources.find(s => s.id === target);
  const calibrationCandidates = records.filter(
    r =>
      r.kind === "readout_calibration" &&
      r.evidenceIntact !== false &&
      r.validity !== "stale" &&
      r.scope.resourceId === second?.orderedQubits[0] &&
      (!second?.chipVersionId || r.scope.chipVersionId === second.chipVersionId),
  );
  return (
    <article className="science-card qutip-comparison">
      <header className="science-card-title">
        <h3>QuTiP 仿真实测对照</h3>
        <span className="science-pill">
          {version ? `QuTiP ${version}` : version === null ? "本机未安装 QuTiP" : "读取引擎…"}
        </span>
      </header>
      {source && version !== undefined && !bound && (
        <p className="qutip-notice">该采集尚无匹配的 QuTiP 来源。请手动选择记录。</p>
      )}
      <form
        onSubmit={e => {
          e.preventDefault();
          void run();
        }}
      >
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
              required
            >
              <option value="">选择首测</option>
              {sources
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
              required
            >
              <option value="">选择复测</option>
              {sources
                .filter(s => s.stage === "verify")
                .map(s => (
                  <option key={s.id} value={s.id}>
                    {sourceName(s)} · {displayDate(s.acquiredAt)}
                  </option>
                ))}
            </select>
          </label>
        </div>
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
        <div className="qutip-grid">
          {first && <SourceCard source={first} />} {second && <SourceCard source={second} />}
        </div>
        <details className="qutip-options">
          <summary>模型参数与求解设置</summary>
          <div className="science-form">
            <label className="science-field">
              <span>模型能级</span>
              <select value={fields.levels} disabled={busy} onChange={e => field("levels", e.target.value)}>
                <option>2</option>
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
                  required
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
        <div className="science-actions">
          <button
            className="science-primary"
            type="submit"
            disabled={!version || !calibration || !target || busy || active(job)}
          >
            运行仿真
          </button>
          {changed && <span>输入已更新 · 待运行</span>}
        </div>
      </form>
      <label className="science-field qutip-history">
        <span>仿真历史</span>
        <select aria-label="仿真历史" value={jobId} disabled={busy} onChange={e => historySelection(e.target.value)}>
          <option value="">选择记录</option>
          {jobId && !jobs.some(j => j.id === jobId) && <option value={jobId}>{jobId}</option>}
          {jobs.map(j => (
            <option key={j.id} value={j.id}>
              {displayDate(j.createdAt)} · {j.targetSource?.orderedQubits.join(" → ")} ·{" "}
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
          {job.completed > 0 && (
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
                  href={`/api${endpoint}/jobs/${encodeURIComponent(job.id)}/export?format=${kind}`}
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
