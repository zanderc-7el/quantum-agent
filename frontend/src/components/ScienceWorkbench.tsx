import BlochProtocolTimeline from "./BlochProtocolTimeline";
import BlochLabWorkspace from "./BlochLabWorkspace";
import ReadoutCalibrationImport from "./ReadoutCalibrationImport";
import QutipComparison, { JOB_QUERY } from "./QutipComparison";
import { blochDefaults, deriveBlochReplay } from "../lib/blochReplay";
import type { BlochReplay } from "../lib/blochReplay";
import { plotAxis, discreteAxisIndices } from "../lib/sciencePlotAxis";
import { acquiredTime } from "../lib/scienceRecordTime";
import { scienceRecordLabel, scienceRecordTimes } from "../lib/scienceRecordLabel";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Workflow, NodeDetail } from "../types";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import { createScienceGateway } from "../lib/scienceGateway";
import { sameHalfGateEvidence, scienceGateCoefficientLabel } from "../lib/scienceGateEvidence";
import ScienceAcquisitionEvidence from "./ScienceAcquisitionEvidence";
import { pulseFromCurrentParameters } from "../lib/scienceCurrentPulse";
import { createScienceRecordLoader } from "../lib/scienceRecordLoader";
import { loadComparisonSource } from "../lib/scienceComparisonSource";
import type { ResultComparisonSource } from "../lib/resultComparisonSource";
import type {
  ScienceInput,
  ScienceRecord,
  ScienceResult,
  ScienceManualContext,
  ScienceOverview,
} from "../lib/scienceGateway";
import { AttemptAdcEvidence } from "./AttemptAdcEvidence";
import {
  finite,
  formatScience as fmt,
  measurementScope,
  measuredModelSequence,
  comparisonModelParameters,
  modelInputFromRecord,
  projectBloch,
  pulseEdges,
  readWorkingPoint,
  resultPlots,
  fluxRecheckOverlay,
} from "../lib/scienceModels";
import type { PlotSeries } from "../lib/scienceModels";
import "./science-workbench.css";
import NativePulseCompiler from "./NativePulseCompiler";
import StabilityReportPanel from "./StabilityReportPanel";
import {
  stabilityScheduleParameters,
  stabilityScheduleBounds,
  stabilityRoundClock,
  stabilityClockNote,
} from "../lib/stabilitySchedule";
import ScienceShelveResult from "./ScienceShelveResult";
import ExternalPredistortionPanel, { ExternalPredistortionResult } from "./ExternalPredistortionPanel";
export type { ScienceManualContext } from "../lib/scienceGateway";
export interface ScienceWorkbenchProps {
  gateway: WorkspaceGateway;
  workflow?: Workflow;
  onManual?: (context: ScienceManualContext) => void;
  comparisonSource?: ResultComparisonSource;
}
const tabs = [
  ["pulse", "脉冲时序"],
  ["signals", "信号与预补偿"],
  ["bloch", "布洛赫演化"],
  ["compare", "仿真实测对照"],
  ["stability", "长期稳定性"],
  ["drag", "DRAG 与门验证"],
  ["shelve", "SHELVE 读出"],
  ["flux", "磁通与工作点"],
  ["temperature", "制冷机温度"],
] as const;
const colors = ["#0b9db0", "#9a70dc", "#df9240", "#d96184", "#6ea552"];
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const plotLabel = (value: string) =>
  (
    ({
      "reference measured": "参考 RB 实测",
      "reference exponential fit": "参考 RB 指数拟合",
      "interleaved measured": "交错 IRB 实测",
      "interleaved exponential fit": "交错 IRB 指数拟合",
    })[value] ?? value
  ).replace(/^capture (\d+) \{\}$/, (_, capture) => `第 ${capture} 次采集`);
const sourceLabel = (s?: string) =>
  ({
    external_measurement: "外部测量文件",
    external_comparison: "外部数据比较",
    provided_target: "外部目标",
    test_fixture: "测试夹具 · 非实测",
    external_channel_comparison: "外部预补偿对照",
    external_calibration: "外部读出标定",
    provided_grid_derived: "输入谱图派生 / 非实测",
    commanded_point_derived: "设定电压采集派生 / 未独立测压",
    measured_point_derived: "实测记录派生 / 需复核",
    native_compiler: "原生编译样点",
    compiled: "原生编译样点",
    simulation: "模型预测",
    model: "模型预测",
    provided_data: "输入数据计算",
    provided_counts: "输入计数计算",
    provided_grid: "输入谱图计算",
    acquisition: "真实采集",
    derived: "记录推导",
    analysis: "记录分析",
    provided_record: "来源记录",
    measured: "真实记录",
    real: "真实记录",
    historical: "历史记录",
    reconstructed: "重建",
  })[s ?? ""] ??
  s ??
  "来源未记录";
function Details({ value, title = "参数与来源详情" }: { value: unknown; title?: string }) {
  return (
    <details className="science-details">
      <summary>{title}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}
function Empty({ children }: { children: React.ReactNode }) {
  return <div className="science-empty">{children}</div>;
}
function NumberField({
  label,
  value,
  onChange,
  unit,
  min,
  max,
  step = "any",
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  unit?: string;
  min?: number;
  max?: number;
  step?: string | number;
}) {
  return (
    <label className="science-field">
      <span>
        {label}
        {unit && <small>{unit}</small>}
      </span>
      <input
        type="number"
        value={Number.isFinite(value) ? value : ""}
        min={min}
        max={max}
        step={step}
        onChange={e => onChange(e.target.value === "" ? NaN : Number(e.target.value))}
      />
    </label>
  );
}
function RecordSelect({
  records,
  value,
  onChange,
  label,
  kind,
  onLoad,
}: {
  records: ScienceRecord[];
  value: string;
  onChange: (id: string) => void;
  label: string;
  kind?: string;
  onLoad?: (id: string, retry?: boolean) => void;
}) {
  const selected = records.find(r => r.id === value);
  useEffect(() => {
    if (value) onLoad?.(value);
  }, [value, onLoad]);
  return (
    <label className="science-field">
      <span>{label}</span>
      <select aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
        <option value="">请选择保存记录</option>
        {records
          .filter(r => !kind || r.kind === kind)
          .map(r => (
            <option key={r.id} value={r.id}>
              {scienceRecordLabel(r)} · {scienceRecordTimes(r)} ·{" "}
              {r.evidenceIntact === false || r.validity === "stale"
                ? "证据已失效"
                : sourceLabel(
                    r.result?.source ??
                      r.provenance?.source ??
                      r.result?.dataKind ??
                      (r.kind === "working_point" &&
                      records.find(parent => parent.id === r.sourceRecordId)?.result?.source === "provided_grid"
                        ? "provided_grid_derived"
                        : undefined),
                  )}
            </option>
          ))}
      </select>
      {selected?.summary === true && (
        <small>
          详情按需载入；
          <button type="button" onClick={() => onLoad?.(value, true)}>
            载入完整记录
          </button>
        </small>
      )}
      {records.find(r => r.id === value)?.evidenceIntact === false && (
        <small className="science-error">原始证据已失效，不能用于校准或下发</small>
      )}
    </label>
  );
}
function Plot({
  series,
  label,
  cursor,
  onPoint,
}: {
  series: PlotSeries[];
  label: string;
  cursor?: number;
  onPoint?: (index: number) => void;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const groups = [...new Set(series.map(s => `${s.xUnit}|${s.yUnit}|${s.quantity ?? ""}`))];
  if (groups.length > 1)
    return (
      <>
        {groups.map(group => (
          <Plot
            key={group}
            series={series.filter(s => `${s.xUnit}|${s.yUnit}|${s.quantity ?? ""}` === group)}
            label={label}
            cursor={cursor}
            onPoint={onPoint}
          />
        ))}
      </>
    );
  const all = series.flatMap(s => s.x.flatMap((x, i) => (finite(x) && finite(s.y[i]) ? [[x, s.y[i] as number]] : [])));
  if (!all.length) return <Empty>暂无可绘制样点</Empty>;
  const x0 = all.reduce((a, p) => Math.min(a, p[0]), Infinity),
    x1 = all.reduce((a, p) => Math.max(a, p[0]), -Infinity);
  const rawY0 = all.reduce((a, p) => Math.min(a, p[1]), Infinity),
    rawY1 = all.reduce((a, p) => Math.max(a, p[1]), -Infinity);
  const flatPadding = rawY0 === rawY1 ? Math.max(Math.abs(rawY0), 1) * 0.05 : 0;
  const y0 = rawY0 - flatPadding,
    y1 = rawY1 + flatPadding;
  const xAxis = plotAxis(x0, x1, series[0]?.xUnit),
    yAxis = plotAxis(y0, y1, series[0]?.yUnit);
  const xp = (n: number) => 96 + ((n - x0) / (x1 - x0 || 1)) * 554,
    yp = (n: number) => 220 - ((n - y0) / (y1 - y0 || 1)) * 177;
  const index = hover ?? cursor;
  const selected = index != null ? series[0]?.x[index] : undefined;
  const sampleText = (trace: PlotSeries, x: number | undefined) => {
    const at = x === undefined ? -1 : trace.x.indexOf(x);
    return at < 0 ? "此频点未采样" : `${fmt(trace.y[at])} ${trace.yUnit}`;
  };
  return (
    <figure className="science-plot">
      <figcaption>{label}</figcaption>
      <svg viewBox="0 0 700 270" role="img" aria-label={label} onMouseLeave={() => setHover(null)}>
        {[0, 0.25, 0.5, 0.75, 1].map(t => (
          <g key={t}>
            <line x1={96} y1={43 + t * 177} x2={650} y2={43 + t * 177} className="science-grid" />
            <text x={88} y={47 + t * 177} textAnchor="end">
              {yAxis.format(y1 - t * (y1 - y0))}
            </text>
            <text x={96 + t * 554} y={240} textAnchor="middle">
              {xAxis.format(x0 + t * (x1 - x0))}
            </text>
          </g>
        ))}
        {series.map((s, j) => {
          let pen = false;
          const path = s.x
            .map((x, i) => {
              const y = s.y[i];
              if (!finite(x) || !finite(y)) {
                pen = false;
                return "";
              }
              const command = pen ? "L" : "M";
              pen = true;
              return `${command}${xp(x)},${yp(y)}`;
            })
            .join(" ");
          return (
            <g key={j}>
              <path d={path} fill="none" stroke={colors[j % colors.length]} strokeWidth={2.3} />
              {s.x.length < 180 &&
                s.x.map(
                  (x, i) =>
                    finite(x) &&
                    finite(s.y[i]) && (
                      <circle
                        key={i}
                        cx={xp(x)}
                        cy={yp(s.y[i] as number)}
                        r={selected === x ? 5 : 2.5}
                        fill={colors[j % colors.length]}
                      />
                    ),
                )}
            </g>
          );
        })}
        {finite(selected) && <line x1={xp(selected)} x2={xp(selected)} y1={33} y2={224} className="science-cursor" />}
        {series.map(
          (s, i) =>
            finite(s.markerX) &&
            s.markerX >= x0 &&
            s.markerX <= x1 && (
              <line
                key={`marker-${i}`}
                x1={xp(s.markerX)}
                x2={xp(s.markerX)}
                y1={33}
                y2={224}
                stroke={colors[i % colors.length]}
                strokeWidth={1.5}
                strokeDasharray="5 4"
              >
                <title>
                  {s.name} · {s.markerX} {s.xUnit}
                </title>
              </line>
            ),
        )}
        {(series[0]?.x ?? []).map(
          (x, i) =>
            finite(x) && (
              <rect
                key={i}
                x={xp(x) - Math.max(3, 292 / (series[0].x.length || 1))}
                y={32}
                width={Math.max(6, 584 / (series[0].x.length || 1))}
                height={192}
                fill="transparent"
                onMouseEnter={() => setHover(i)}
                onClick={() => onPoint?.(i)}
              >
                <title>
                  {fmt(x)} {series[0].xUnit}
                  {series.map(s => ` · ${s.name}: ${sampleText(s, x)}`).join("")}
                </title>
              </rect>
            ),
        )}
        <text x={350} y={264} textAnchor="middle">
          {xAxis.unit || "横轴单位未记录"}
        </text>
        <text x={58} y={20}>
          {yAxis.unit || "纵轴单位未记录"}
        </text>
      </svg>
      <div className="science-legend">
        {series.map((s, i) => (
          <span key={i}>
            <i style={{ background: colors[i % colors.length] }} />
            {plotLabel(s.name)}
            {s.source && ` · ${sourceLabel(s.source)}`}
          </span>
        ))}
      </div>
      {index != null && finite(selected) && (
        <div className="science-point">
          第 {index + 1} 点 · {fmt(selected)} {series[0]?.xUnit}
          {series.map((s, i) => (
            <span key={i}>
              {s.name}: {sampleText(s, selected)}
            </span>
          ))}
        </div>
      )}
    </figure>
  );
}
export function ScienceFluxComparison({
  result,
}: {
  result?: { procedureId?: unknown; scienceFlux?: any; provenance?: any };
}) {
  const series = fluxRecheckOverlay(result);
  return series.length ? (
    <>
      <Plot series={series} label="同偏置新旧局部腔谱对照" />
      <p className="science-note">
        保留两次原始频率样点与 ADC 幅值，共用坐标；未插值、未归一为 S21。虚线标出各自共振候选。
        {(result?.scienceFlux ?? result?.provenance?.scienceFlux)?.route?.schema === "qcal-bias-command-route/1"
          ? "偏置为设定电压，未独立测压；返回声明设置的命令回执见来源详情。"
          : "偏置实测与恢复回执见来源详情。"}
      </p>
    </>
  ) : null;
}
function Result({ result }: { result?: ScienceResult }) {
  if (!result) return null;
  if (result.kind === "predistortion_comparison") return <ExternalPredistortionResult result={result} Plot={Plot} />;
  return (
    <>
      <div className="science-source">
        <span>{sourceLabel(result.source ?? result.dataKind)}</span>
        {result.modelVersion && <span>{result.modelVersion}</span>}
        {acquiredTime(result) && <span>{acquiredTime(result)}</span>}
        {result.dispatched === false &&
          !["acquisition", "real", "measured", "historical"].includes(result.source ?? result.dataKind ?? "") && (
            <span>仅计算 · 未下发仪器</span>
          )}
      </div>
      {resultPlots(result).length > 0 && (
        <Plot
          series={resultPlots(result)}
          label={
            ["acquisition", "real", "measured", "historical"].includes(result.source ?? result.dataKind ?? "")
              ? "采集曲线"
              : "计算结果"
          }
        />
      )}
      <ScienceFluxComparison result={result} />
      <ScienceShelveResult result={result} />
      {result.metrics && (
        <div className="science-metrics">
          {Object.entries(result.metrics)
            .filter(([, v]) => typeof v !== "object" && typeof v !== "boolean")
            .map(([key, value]) => (
              <div key={key}>
                <small>{metricLabel(key)}</small>
                <strong>{fmt(value)}</strong>
              </div>
            ))}
        </div>
      )}
      <Details value={result} />
    </>
  );
}
function metricLabel(key: string) {
  return (
    (
      {
        amplitude_oscillation_frequency: "幅度轴振荡频率 / (a.u.)⁻¹",
        contrast_snr: "对比度信噪比",
        cycles: "扫描窗内振荡周期数",
        relative_stderr: "相对标准误差",
        rabi_frequency_hz: "时间 Rabi 振荡频率 / Hz",
        fidelity: "判别保真度",
        alphaNs: "DRAG 导数系数 / ns",
        peakIQ: "基带 I/Q 峰值",
        gate_fidelity: "门保真度（见方法与范围）",
        clifford_fidelity: "参考 Clifford 保真度",
        r_squared: "拟合 R²",
        reference_drift_fraction: "参考漂移比例",
        reference_drift_upper_diagnostic: "参考漂移诊断上界",
        independent_sequences_per_length: "每种长度独立序列数",
        rb_captures: "重复采集轮数",
        f12Hz: "估算 f₁₂ / Hz",
        anharmonicityHz: "非谐性 α / Hz",
        improvementPercentagePoints: "改善 / 百分点",
        comparedPoints: "参与比较点数",
        missingPoints: "缺点数",
        rmse: "均方根误差",
        maxAppliedGain: "最大补偿增益",
        latencyNs: "补偿延迟 / ns",
        latencySamples: "补偿延迟 / 样点",
        regularization: "正则项",
        peakPredistorted: "补偿波形峰值 / a.u.",
        p1: "激发态概率",
        e0: "逻辑 0 误判比例",
        e1: "逻辑 1 误判比例",
      } as Record<string, string>
    )[key] ?? key
  );
}
interface PanelProps {
  gateway: WorkspaceGateway;
  records: ScienceRecord[];
  workflow?: Workflow;
  refresh: () => Promise<void>;
  loadRecord: (id: string, retry?: boolean) => void;
  onManual?: ScienceWorkbenchProps["onManual"];
  notify: (text: string) => void;
  initialComparisonRecordId?: string;
}
function useCalculation({ gateway, workflow, refresh, notify }: PanelProps, kind: string) {
  const [result, setResult] = useState<ScienceResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const api = createScienceGateway(gateway);
  const generation = useRef(0);
  useEffect(
    () => () => {
      generation.current++;
    },
    [],
  );
  const run = async (input: ScienceInput, save = false, extra: ScienceInput = {}) => {
    const version = ++generation.current;
    setBusy(true);
    setError("");
    try {
      const scope = {
        workflowId: workflow?.id,
        resourceId: input.resourceId ?? workflow?.resourceIds?.[0] ?? workflow?.target,
      };
      const value = save ? await api.save(kind, input, scope, extra) : await api.preview(kind, input);
      if (version !== generation.current) return;
      setResult(save ? (value as ScienceRecord).result : (value as ScienceResult));
      if (save) {
        await refresh();
        notify(`已保存${sourceLabel((value as ScienceRecord).result?.source)}记录`);
      }
      return value;
    } catch (e) {
      if (version === generation.current) setError(errorText(e));
    } finally {
      if (version === generation.current) setBusy(false);
    }
  };
  const invalidate = () => {
    generation.current++;
    setResult(undefined);
    setBusy(false);
    setError("");
  };
  return { result, setResult, busy, error, run, invalidate };
}
function Actions({ busy, onPreview, onSave }: { busy: boolean; onPreview: () => void; onSave?: () => void }) {
  return (
    <div className="science-actions">
      <button className="science-primary" disabled={busy} onClick={onPreview}>
        {busy ? "正在计算…" : "更新预览"}
      </button>
      {onSave && (
        <button disabled={busy} onClick={onSave}>
          保存计算记录
        </button>
      )}
      <small>修改参数不下发仪器</small>
    </div>
  );
}
function PanelError({ value }: { value: string }) {
  return value ? (
    <div role="alert" className="science-error">
      {value}
    </div>
  ) : null;
}

export default function ScienceWorkbench(props: ScienceWorkbenchProps) {
  return (
    <ScienceWorkspace
      key={JSON.stringify([
        props.workflow?.id ?? "workspace",
        props.comparisonSource?.workflowId,
        props.comparisonSource?.nodeId,
        props.comparisonSource?.attemptId,
        props.comparisonSource?.panel,
        props.comparisonSource?.operationId,
      ])}
      {...props}
    />
  );
}
function ScienceWorkspace(props: ScienceWorkbenchProps) {
  const reportId = useRef(new URLSearchParams(globalThis.location?.search).get(JOB_QUERY) ?? "").current;
  const routedToQutip = props.comparisonSource?.engine === "qutip";
  const [engine, setEngine] = useState(routedToQutip || reportId ? "qutip" : "bloch");
  const [tab, setTab] = useState<string>(
    props.comparisonSource ? (props.comparisonSource.panel ?? "compare") : reportId ? "compare" : "pulse",
  );
  const [records, setRecords] = useState<ScienceRecord[]>([]);
  const [overview, setOverview] = useState<ScienceOverview>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recordId, setRecordId] = useState("");
  const [attemptId, setAttemptId] = useState("");
  const [binding, setBinding] = useState(false);
  const mounted = useRef(true);
  const [linked, setLinked] = useState<{
    status: "idle" | "loading" | "ready" | "error";
    record?: ScienceRecord;
    message?: string;
  }>({ status: props.comparisonSource && !routedToQutip ? "loading" : "idle" });
  const [linkRetry, setLinkRetry] = useState(0);
  const comparisonKey = JSON.stringify([
    props.comparisonSource?.workflowId,
    props.comparisonSource?.nodeId,
    props.comparisonSource?.attemptId,
    props.comparisonSource?.panel,
    props.comparisonSource?.operationId,
  ]);
  useEffect(() => {
    let active = true;
    const source = props.comparisonSource;
    if (!source || source.engine === "qutip") return;
    setTab(source.panel ?? "compare");
    setLinked({ status: "loading" });
    if (!props.workflow)
      return () => {
        active = false;
      };
    if (props.workflow.id !== source.workflowId) {
      setLinked({ status: "error", message: "节点来源与当前任务不一致，请从该任务的测量结果重新打开" });
      return () => {
        active = false;
      };
    }
    void loadComparisonSource(props.gateway, source, () => active)
      .then(record => {
        if (active) setLinked({ status: "ready", record });
      })
      .catch(e => {
        if (active) setLinked({ status: "error", message: errorText(e) });
      });
    return () => {
      active = false;
    };
  }, [props.gateway, props.workflow?.id, comparisonKey, linkRetry]);
  const [page, setPage] = useState<{ nextCursor?: string | null; hasMore: boolean }>({ hasMore: false });
  const [loadingPage, setLoadingPage] = useState(false);
  const [listGeneration, setListGeneration] = useState(0);
  const refreshGeneration = useRef(0);
  const recordsRef = useRef(records);
  recordsRef.current = records;
  const summaries = useRef(new Map<string, ScienceRecord>());
  const details = useRef(new Map<string, { record: ScienceRecord; bytes: number }>());
  const loader = useMemo(
    () =>
      createScienceRecordLoader(
        id => createScienceGateway(props.gateway).record(id),
        record => {
          if (!mounted.current || !summaries.current.has(record.id)) return;
          details.current.delete(record.id);
          details.current.set(record.id, {
            record,
            bytes: new TextEncoder().encode(JSON.stringify(record)).byteLength,
          });
          while (
            details.current.size > 12 ||
            ([...details.current.values()].reduce((sum, item) => sum + item.bytes, 0) > 64 * 1024 * 1024 &&
              details.current.size > 1)
          ) {
            const oldest = details.current.keys().next().value!;
            details.current.delete(oldest);
            loader.forget(oldest);
          }
          setRecords(rows =>
            rows.map(row => details.current.get(row.id)?.record ?? summaries.current.get(row.id) ?? row),
          );
        },
        failure => {
          if (mounted.current) setError(errorText(failure));
        },
      ),
    [props.gateway],
  );
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      loader.reset();
    };
  }, [loader]);
  const loadRecord = useCallback(
    (id: string, retry = false) => {
      if (recordsRef.current.find(record => record.id === id)?.summary !== true) return;
      if (retry) loader.forget(id);
      loader.load(id);
    },
    [loader, listGeneration],
  );
  const refresh = async () => {
    const generation = ++refreshGeneration.current;
    loader.reset();
    setLoadingPage(true);
    try {
      const [list, summary] = await Promise.all([
        createScienceGateway(props.gateway).recordsPage(props.workflow?.id),
        createScienceGateway(props.gateway).overview(),
      ]);
      if (mounted.current && generation === refreshGeneration.current) {
        summaries.current = new Map((list.records ?? []).map(record => [record.id, record]));
        details.current.clear();
        setRecords(list.records ?? []);
        setPage({ nextCursor: list.nextCursor, hasMore: list.hasMore });
        setOverview(summary);
        setError("");
        setListGeneration(value => value + 1);
      }
    } catch (e) {
      if (mounted.current && generation === refreshGeneration.current) setError(errorText(e));
    } finally {
      if (mounted.current && generation === refreshGeneration.current) setLoadingPage(false);
    }
  };
  const more = async () => {
    if (!page.nextCursor || loadingPage) return;
    const generation = refreshGeneration.current;
    setLoadingPage(true);
    try {
      const list = await createScienceGateway(props.gateway).recordsPage(props.workflow?.id, page.nextCursor);
      if (mounted.current && generation === refreshGeneration.current) {
        for (const record of list.records) summaries.current.set(record.id, record);
        setRecords([...summaries.current.values()].map(record => details.current.get(record.id)?.record ?? record));
        setPage({ nextCursor: list.nextCursor, hasMore: list.hasMore });
      }
    } catch (e) {
      if (mounted.current) setError(errorText(e));
    } finally {
      if (mounted.current && generation === refreshGeneration.current) setLoadingPage(false);
    }
  };
  useEffect(() => {
    void refresh();
  }, [props.gateway, props.workflow?.id]);
  const panel: PanelProps = {
    ...props,
    records:
      linked.record && !linked.record.readOnlyAttempt
        ? [linked.record, ...records.filter(r => r.id !== linked.record!.id)]
        : records,
    refresh,
    loadRecord,
    notify: setNotice,
    initialComparisonRecordId: props.comparisonSource?.panel === "signals" ? undefined : linked.record?.id,
  };
  const bind = async () => {
    if (!props.workflow || !attemptId) return;
    setBinding(true);
    try {
      const r = await createScienceGateway(props.gateway).save(
        "measurement",
        {},
        measurementScope(props.workflow, attemptId),
        { reference: { workflowId: props.workflow.id, attemptId } },
      );
      setRecordId(r.id);
      setNotice("已关联采集记录");
      await refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBinding(false);
    }
  };
  const selectedRecord = records.find(r => r.id === recordId && r.summary !== true);
  return (
    <section className="science-workbench">
      <header className="science-heading">
        <div>
          <p>QUANTUM SCIENCE</p>
          <h2>科学工作台</h2>
          <span>
            {props.workflow ? `${props.workflow.name} · ${props.workflow.target}` : "选择工作流后可关联真实运行记录"}
          </span>
        </div>
        <button onClick={() => void refresh()}>刷新记录</button>
      </header>
      <nav className="science-tabs" aria-label="科学工具">
        {tabs.map(([id, label]) => (
          <button
            key={id}
            className={tab === id ? "active" : ""}
            aria-pressed={tab === id}
            onClick={() => {
              setTab(id);
              setNotice("");
            }}
          >
            {label}
          </button>
        ))}
      </nav>
      <PanelError value={error} />
      {notice && (
        <div className="science-notice" role="status">
          {notice}
        </div>
      )}
      <div className="science-content">
        {props.comparisonSource && !routedToQutip && (tab === "signals" || engine === "bloch") && tab === (props.comparisonSource.panel ?? "compare") && (
          <div aria-live="polite">
            {linked.status === "loading" && <p role="status">正在载入该节点的指定采集记录…</p>}
            {linked.status === "error" && (
              <>
                <PanelError value={linked.message ?? "指定采集载入失败"} />
                <button onClick={() => setLinkRetry(value => value + 1)}>重试载入该次采集</button>
              </>
            )}
            {linked.status === "ready" && <p className="science-note">已载入所选采集</p>}
          </div>
        )}
        {tab === "pulse" && <PulsePanel {...panel} />}
        {tab === "signals" &&
          (props.comparisonSource?.panel === "signals" ? (
            linked.status === "ready" &&
            linked.record && (
              <article className="science-card">
                <h3>本次测量的信号与反馈</h3>
                <SignalRecordEvidence key={linked.record.id} record={linked.record} gateway={props.gateway} />
              </article>
            )
          ) : (
            <SignalPanel {...panel} />
          ))}
        {tab === "bloch" && <BlochPanel {...panel} />}
        {tab === "compare" && <>
          <div className="qutip-engine" role="group" aria-label="仿真引擎">
            <button aria-pressed={engine === "bloch"} onClick={() => {
              const url = new URL(location.href);
              url.searchParams.delete(JOB_QUERY);
              history.replaceState(null, "", url);
              setEngine("bloch");
            }}>Bloch</button>
            <button aria-pressed={engine === "qutip"} onClick={() => setEngine("qutip")}>QuTiP</button>
          </div>
          {engine === "qutip" ? <QutipComparison gateway={props.gateway} records={panel.records} source={props.comparisonSource?.panel ? undefined : props.comparisonSource}
            reportId={new URLSearchParams(globalThis.location?.search).get(JOB_QUERY) ?? undefined} Plot={Plot}/> :
            (!props.comparisonSource || props.comparisonSource.panel === "signals" || routedToQutip || linked.status === "ready") && <ComparePanel {...panel}/>}
        </>}
        {tab === "stability" && <StabilityPanel {...panel} />}
        {tab === "drag" && <DragPanel {...panel} />}
        {tab === "shelve" && <ShelvePanel {...panel} />}
        {tab === "flux" && <FluxPanel {...panel} />}
        {["pulse", "drag", "shelve"].includes(tab) && (
          <NativePulseCompiler
            key={tab}
            workflow={props.workflow}
            gateway={props.gateway}
            kind={tab as "pulse" | "drag" | "shelve"}
            renderResult={result => <Result result={result} />}
          />
        )}
        {tab === "temperature" && (
          <article className="science-card">
            <h3>稀释制冷机</h3>
            <div className="science-temperature">
              {overview?.temperature?.value == null ? "—" : fmt(overview.temperature.value)}
              <small>{overview?.temperature?.unit ?? "K"}</small>
            </div>
            <span className="science-pill">{overview?.temperature?.value == null ? "待接线" : "已连接"}</span>
            <p>温度由已接入的传感器记录提供。当前无温度时不显示估算值。</p>
            {overview?.temperature?.updatedAt && <p>更新时间：{overview.temperature.updatedAt}</p>}
            <Details value={overview?.temperature ?? { status: "not_connected", value: null }} title="温度接口状态" />
          </article>
        )}
      </div>
      <details className="science-records">
        <summary>来源记录库 · 已载入 {records.length} 条</summary>
        {page.hasMore && (
          <button type="button" disabled={loadingPage} onClick={() => void more()}>
            {loadingPage ? "正在读取…" : "读取更早记录"}
          </button>
        )}
        <p>选择已有采集，供分析和后续校准使用。</p>
        <div className="science-form">
          <label className="science-field">
            <span>当前工作流的采集记录</span>
            <select value={attemptId} onChange={e => setAttemptId(e.target.value)}>
              <option value="">选择已返回结果的节点</option>
              {props.workflow?.nodes
                .filter(n => n.latestAttemptId && n.result)
                .map(n => (
                  <option key={n.id} value={n.latestAttemptId}>
                    {n.label} · 第 {n.attempt} 次采集
                  </option>
                ))}
            </select>
          </label>
          <button disabled={!attemptId || binding} onClick={() => void bind()}>
            {binding ? "正在关联…" : "关联运行证据"}
          </button>
          <RecordSelect
            onLoad={loadRecord}
            records={records}
            value={recordId}
            onChange={setRecordId}
            label="查看保存记录"
          />
        </div>
        {selectedRecord && (
          <>
            <Result result={selectedRecord.result} />
            {["sq_drag_half_scan", "sq_drag_irb"].includes(selectedRecord.result?.procedureId ?? "") && (
              <ScienceAcquisitionEvidence
                key={selectedRecord.id}
                record={selectedRecord}
                gateway={props.gateway}
                renderResult={result => <Result result={result} />}
                Plot={Plot}
              />
            )}
            <Details value={selectedRecord} title="冻结输入与完整来源" />
          </>
        )}
      </details>
    </section>
  );
}
function PulsePanel(props: PanelProps) {
  const node =
    props.workflow?.nodes.find(n => n.id === props.workflow?.currentNodeId) ??
    props.workflow?.nodes.find(n => n.resourceId === props.workflow?.target) ??
    props.workflow?.nodes[0];
  const [input, setInput] = useState<ScienceInput>({
    amplitude: props.workflow ? null : 0.5,
    frequencyHz: props.workflow ? null : 5e9,
    durationNs: props.workflow ? null : 20,
    phaseDeg: props.workflow ? null : 0,
    shape: "gaussian",
    points: 201,
    xyCount: 2,
    xyGapNs: 2,
    zAmplitude: 0,
    delayNs: 0,
    readoutFrequencyHz: props.workflow ? null : 6e9,
    readoutAmplitude: props.workflow ? null : 0.2,
    readoutPhaseDeg: props.workflow ? null : 0,
    readoutDurationNs: props.workflow ? null : 2000,
    acquisitionDelayNs: 50,
    acquisitionDurationNs: 2000,
  });
  const [selected, setSelected] = useState("XY1");
  const [zoom, setZoom] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState("");
  const edits = useRef(0);
  const generation = useRef(0);
  const calc = useCalculation(props, "pulse");
  const update = (key: string, value: any) => {
    edits.current++;
    setInput({
      ...input,
      [key]: value,
      parameterSource: input.parameterSource ? { ...input.parameterSource, modifiedLocally: true } : undefined,
    });
    calc.invalidate();
  };
  const loadCurrent = async () => {
    if (!props.workflow || !node) return;
    const version = ++generation.current,
      edit = edits.current;
    setLoading(true);
    setLoadError("");
    try {
      const detail = await props.gateway.get<NodeDetail>(
        `/workflows/${encodeURIComponent(props.workflow.id)}/nodes/${encodeURIComponent(node.id)}`,
      );
      if (version !== generation.current) return;
      if (edit !== edits.current) {
        setLoadError("读取期间草稿已修改，未覆盖。需要时请重新点击载入。");
        return;
      }
      const current = pulseFromCurrentParameters(detail, props.workflow.id);
      setInput(previous => ({ ...previous, ...current }));
      edits.current = 0;
      calc.invalidate();
    } catch (error) {
      if (version === generation.current) setLoadError(errorText(error));
    } finally {
      if (version === generation.current) setLoading(false);
    }
  };
  useEffect(() => {
    void loadCurrent();
    return () => {
      generation.current++;
    };
  }, [props.workflow?.id]);

  const edges = (() => {
    try {
      return pulseEdges({
        xyWidthNs: input.durationNs,
        gapNs: input.xyGapNs,
        readoutStartNs: 2 * input.durationNs + input.xyGapNs + input.delayNs,
        readoutWidthNs: input.readoutDurationNs,
        captureDelayNs: input.acquisitionDelayNs,
      });
    } catch {
      return undefined;
    }
  })();
  if (edges) {
    edges.xy = edges.xy.map(([a, b]) => [a + input.delayNs, b + input.delayNs]);
    edges.readOut[1] = edges.readOut[0] + input.acquisitionDurationNs;
  }
  const end = edges ? Math.max(edges.readOut[1], edges.readIn[1]) : 2200;
  const xmax = zoom ? Math.max(60, 2 * input.durationNs + input.xyGapNs + 10) : end;
  const xp = (n: number) => 96 + (n / xmax) * 720;
  const rows = edges
    ? [
        { id: "XY1", channel: "XY", y: 70, start: edges.xy[0][0], end: edges.xy[0][1] },
        { id: "XY2", channel: "XY", y: 70, start: edges.xy[1][0], end: edges.xy[1][1] },
        { id: "Read in", channel: "Read in", y: 174, start: edges.readIn[0], end: edges.readIn[1] },
        { id: "Read out", channel: "Read out", y: 226, start: edges.readOut[0], end: edges.readOut[1] },
      ]
    : [];
  const read = selected.startsWith("Read"),
    isCapture = selected === "Read out";
  return (
    <article className="science-card">
      <div className="science-card-title">
        <div>
          <h3>按边沿核对脉冲</h3>
          <p>
            {input.parameterSource
              ? `已载入控制器当前参数 · 任务版本 ${input.parameterSource.workflowRevision ?? "未记录"}${input.parameterSource.modifiedLocally ? " · 草稿已编辑" : ""}`
              : props.workflow
                ? "尚未载入当前参数；未知字段留空"
                : "当前为可编辑模型示例"}
            。CLK = 100 MHz，Z 在序列内恒定。
          </p>
        </div>
        <button onClick={() => setZoom(!zoom)}>{zoom ? "查看全部时序" : "放大 XY 间隔"}</button>
      </div>
      <div className="science-actions">
        {props.workflow && (
          <button disabled={loading || !node} onClick={() => void loadCurrent()}>
            {loading
              ? "正在读取当前参数…"
              : input.parameterSource?.modifiedLocally
                ? "用当前参数替换草稿"
                : "载入当前参数"}
          </button>
        )}
        <small>时序间隔、采集窗口与 Z 值为模型输入；不代表硬件已确认值。页面状态更新不会覆盖本地草稿。</small>
      </div>
      <PanelError value={loadError} />
      <svg className="science-timing" viewBox="0 0 850 294" role="img" aria-label="脉冲时序，点选脉冲编辑">
        <defs>
          <clipPath id="science-timing-clip">
            <rect x="94" y="35" width="725" height="230" />
          </clipPath>
        </defs>
        {["CLK", "XY", "Z", "Read in", "Read out"].map((c, i) => (
          <g key={c}>
            <text x="10" y={25 + i * 52}>
              {c}
            </text>
            <line x1="96" x2="816" y1={30 + i * 52} y2={30 + i * 52} className="science-grid" />
          </g>
        ))}
        <text x="108" y="24">
          100 MHz · 10 ns / 周期
        </text>
        <g clipPath="url(#science-timing-clip)">
          <line x1="96" x2="816" y1="122" y2="122" stroke={colors[2]} strokeWidth="3" />
          {rows.map((r, i) => (
            <g
              key={r.id}
              tabIndex={0}
              role="button"
              aria-label={`选择 ${r.id}`}
              onClick={() => setSelected(r.id)}
              onKeyDown={e => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelected(r.id);
                }
              }}
            >
              <rect
                x={xp(r.start)}
                y={r.y - 19}
                width={Math.max(2, xp(r.end) - xp(r.start))}
                height="30"
                rx="3"
                fill={colors[i % colors.length]}
                opacity={selected === r.id ? 1 : 0.6}
                stroke={selected === r.id ? "currentColor" : "none"}
                strokeWidth="2"
              />
              <title>
                {r.id}：{fmt(r.start)}–{fmt(r.end)} ns
              </title>
            </g>
          ))}
        </g>
        {[0, 0.25, 0.5, 0.75, 1].map(t => (
          <text key={t} x={96 + t * 720} y="286" textAnchor="middle">
            {fmt(t * xmax)} ns
          </text>
        ))}
      </svg>
      <div className="science-segment-picks">
        {rows.map(r => (
          <button className={selected === r.id ? "active" : ""} key={r.id} onClick={() => setSelected(r.id)}>
            {r.id}
            <small>
              {fmt(r.start)}–{fmt(r.end)} ns
            </small>
          </button>
        ))}
      </div>
      <h4>
        {selected} · {read ? "读出配置" : "XY 共用驱动配置"}
      </h4>
      <div className="science-form">
        <NumberField
          label="幅度"
          unit="a.u."
          value={read ? input.readoutAmplitude : input.amplitude}
          onChange={v => update(read ? "readoutAmplitude" : "amplitude", v)}
        />
        <NumberField
          label="频率"
          unit="Hz"
          min={0}
          value={read ? input.readoutFrequencyHz : input.frequencyHz}
          onChange={v => update(read ? "readoutFrequencyHz" : "frequencyHz", v)}
        />
        <NumberField
          label="脉宽"
          unit="ns"
          min={0}
          value={read ? (isCapture ? input.acquisitionDurationNs : input.readoutDurationNs) : input.durationNs}
          onChange={v => update(read ? (isCapture ? "acquisitionDurationNs" : "readoutDurationNs") : "durationNs", v)}
        />
        <NumberField
          label={`初相${(read ? input.readoutPhaseDeg : input.phaseDeg) == null ? " · 未提供" : ""}`}
          unit="°，相对本振"
          value={(read ? input.readoutPhaseDeg : input.phaseDeg) ?? NaN}
          onChange={v => update(read ? "readoutPhaseDeg" : "phaseDeg", v)}
        />
      </div>
      <div className="science-form">
        <NumberField
          label="XY 相邻脉冲间隔"
          unit="ns"
          min={0}
          value={input.xyGapNs}
          onChange={v => update("xyGapNs", v)}
        />
        <NumberField label="XY 起始延时" unit="ns" min={0} value={input.delayNs} onChange={v => update("delayNs", v)} />
        <NumberField
          label="Read out 相对 Read in 延时"
          unit="ns"
          min={0}
          value={input.acquisitionDelayNs}
          onChange={v => update("acquisitionDelayNs", v)}
        />
        <NumberField label="Z 恒定偏置" unit="a.u." value={input.zAmplitude} onChange={v => update("zAmplitude", v)} />
      </div>
      <p className="science-note">
        幅度来自当前参数副本或人工输入；能量比例不能直接视为峰值幅度比例。上方为目标时序，编译下发样点请在信号页核对。
      </p>
      <Actions busy={calc.busy} onPreview={() => void calc.run(input)} onSave={() => void calc.run(input, true)} />
      <PanelError value={calc.error} />
      <Result result={calc.result} />
    </article>
  );
}
function SignalRecordEvidence({ record, gateway }: { record: ScienceRecord; gateway: WorkspaceGateway }) {
  const acquired =
    record.kind === "measurement" &&
    record.source === "acquisition" &&
    record.result?.dataKind === "real" &&
    !!record.reference;
  if (!acquired)
    return (
      <>
        <p className="science-note">此来源未绑定本机采集，按原记录的模型、输入数据或外部测量标注显示。</p>
        <Result result={record.result} />
        <Details value={record.provenance} title="任务、通道、测点与时间" />
      </>
    );
  return (
    <>
      {record.readOnlyAttempt && (
        <p className="science-note">
          第 {record.readOnlyAttempt.attemptNumber} 轮 ·{" "}
          {record.readOnlyAttempt.stage === "verification" ? "独立复测" : "首测，未独立复测"}
          {record.result?.quality?.status === "failed" ? " · 质量未通过" : ""}
        </p>
      )}
      <h4>目标主包络</h4>
      <p>该次采集未单独归档目标主包络样点。冻结参数保留如下，不从实现 I/Q 或 ADC 读回反推目标波形。</p>
      <Details
        value={{
          reference: record.reference,
          procedureId: record.result?.procedureId,
          parameters: record.result?.parameters,
          targetPulseIdentity: record.result?.targetPulseIdentity,
        }}
        title="本次采集的冻结配置"
      />
      <h4>实现脉冲、编译样点与上传回执</h4>
      <ScienceAcquisitionEvidence
        key={record.id}
        record={record}
        gateway={gateway}
        allowAnyMeasurement
        showRelatedSources={false}
        renderResult={result => <Result result={result} />}
        Plot={Plot}
      />
      <h4>ADC 读回与派生结果 · 归档主结果</h4>
      <p className="science-note">
        保留本记录的观测量、单位和采集时间。脉冲查看器切换首测、复测或分段时，下列归档主结果不随之切换；投影和拟合不是驱动包络。
      </p>
      <Result result={record.result} />
      {record.readOnlyAttempt && <AttemptAdcEvidence record={record} gateway={gateway} Plot={Plot} />}
      <Details
        value={{
          reference: record.reference,
          provenance: record.provenance,
          measurementContext: record.result?.measurementContext,
        }}
        title="读回的任务、通道、测点与时间"
      />
      <h4>独立实测的片端响应</h4>
      <p>
        当前记录未提供独立片端响应，ADC
        读回不代表片端波形。同测点的独立数据可在下方“外部频响与补偿验证”中导入；重建和模型结果仍单独标注。
      </p>
    </>
  );
}
function SignalPanel(props: PanelProps) {
  const [id, setId] = useState("");
  const [transferId, setTransferId] = useState("");
  const [measurementPoint, setMeasurementPoint] = useState("");
  const [target, setTarget] = useState("0, 0.15, 0.5, 1, 0.5, 0.15, 0");
  const [impulse, setImpulse] = useState("0.7, 0.2, 0.1");
  const [gain, setGain] = useState(5);
  const [regularization, setRegularization] = useState(0.01);
  const [latency, setLatency] = useState(0);
  const [dt, setDt] = useState(1);
  const calc = useCalculation(props, "predistortion");
  const record = props.records.find(r => r.id === id && r.summary !== true);
  const input = () => ({
    target: target
      .split(/[,\s]+/)
      .filter(Boolean)
      .map(Number),
    impulseResponse: impulse
      .split(/[,\s]+/)
      .filter(Boolean)
      .map(Number),
    sampleIntervalNs: dt,
    maxGain: gain,
    regularization,
    latencySamples: latency,
    transferCalibrationRecordId: transferId || undefined,
    measurementPoint: measurementPoint || undefined,
  });
  return (
    <>
      <article className="science-card">
        <h3>从目标到反馈</h3>
        <p>选择一条来源记录，分别核对冻结配置、编译样点、上传回执与读回结果。</p>
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records}
          value={id}
          onChange={setId}
          label="信号来源记录"
        />
        {record ? (
          <SignalRecordEvidence key={record.id} record={record} gateway={props.gateway} />
        ) : (
          <Empty>选择已有记录查看信号来源</Empty>
        )}
      </article>
      <article className="science-card">
        <h3>受限增益的预失真计算</h3>
        <p>H(f) 由通道脉冲响应的离散傅里叶变换得到。带正则项的逆滤波限制近零响应处的增益；本页初值是计算示例。</p>
        <div className="science-form">
          <RecordSelect
            onLoad={props.loadRecord}
            records={props.records}
            value={transferId}
            onChange={v => {
              setTransferId(v);
              calc.invalidate();
            }}
            label="H(f) 标定来源版本（未选则为人工示例）"
          />
          <label className="science-field">
            <span>通道 / 物理测点</span>
            <input
              value={measurementPoint}
              onChange={e => {
                setMeasurementPoint(e.target.value);
                calc.invalidate();
              }}
              placeholder="例如 XY / 室温采样口"
            />
          </label>
        </div>
        <div className="science-form">
          <label className="science-field">
            <span>目标时域样点 · a.u.</span>
            <textarea
              rows={3}
              value={target}
              onChange={e => {
                setTarget(e.target.value);
                calc.invalidate();
              }}
            />
          </label>
          <label className="science-field">
            <span>通道脉冲响应 h(t) · a.u.</span>
            <textarea
              rows={3}
              value={impulse}
              onChange={e => {
                setImpulse(e.target.value);
                calc.invalidate();
              }}
            />
          </label>
        </div>
        <div className="science-form">
          <NumberField
            label="采样间隔"
            unit="ns"
            min={0}
            value={dt}
            onChange={v => {
              setDt(v);
              calc.invalidate();
            }}
          />
          <NumberField
            label="补偿延迟"
            unit="样点"
            min={0}
            step={1}
            value={latency}
            onChange={v => {
              setLatency(v);
              calc.invalidate();
            }}
          />
          <NumberField
            label="最大补偿增益"
            min={1}
            value={gain}
            onChange={v => {
              setGain(v);
              calc.invalidate();
            }}
          />
          <NumberField
            label="正则项"
            min={1e-12}
            value={regularization}
            onChange={v => {
              setRegularization(v);
              calc.invalidate();
            }}
          />
        </div>
        <Actions
          busy={calc.busy}
          onPreview={() => void calc.run(input())}
          onSave={() => void calc.run(input(), true)}
        />
        <PanelError value={calc.error} />
        <Result result={calc.result} />
        {calc.result?.transfer && (
          <div className="science-two-columns">
            <Plot
              label="链路频率响应 |H(f)|"
              series={[
                {
                  name: "幅度",
                  x: calc.result.transfer.frequencyHz,
                  y: calc.result.transfer.real.map((v: number, i: number) =>
                    Math.hypot(v, calc.result!.transfer.imag[i]),
                  ),
                  xUnit: "Hz",
                  yUnit: "ratio",
                  source: "model",
                },
              ]}
            />
            <Plot
              label="链路频率响应 arg H(f)"
              series={[
                {
                  name: "相位",
                  x: calc.result.transfer.frequencyHz,
                  y: calc.result.transfer.real.map(
                    (v: number, i: number) => (Math.atan2(calc.result!.transfer.imag[i], v) * 180) / Math.PI,
                  ),
                  xUnit: "Hz",
                  yUnit: "°",
                  source: "model",
                },
              ]}
            />
          </div>
        )}
        <p className="science-note">
          模型重建响应不等于片端实测。实际改善需保存未补偿基线，再在同通道、测点、窗口和单位下独立复测。
        </p>
      </article>
      <ExternalPredistortionPanel
        gateway={props.gateway}
        records={props.records}
        scope={props.workflow ? { workflowId: props.workflow.id } : {}}
        resourceIds={props.workflow?.resourceIds}
        refresh={props.refresh}
        loadRecord={props.loadRecord}
        Plot={Plot}
      />
    </>
  );
}
function BlochPanel(props: PanelProps) {
  const scope = {
    ...(props.workflow ? { workflowId: props.workflow.id } : {}),
    resourceIds: props.workflow?.resourceIds ?? [],
  };
  return (
    <BlochLabWorkspace
      key={JSON.stringify(scope)}
      scope={scope}
      records={props.records}
      loadRecord={props.loadRecord}
      legacy={<PlatformBlochPanel {...props} />}
    />
  );
}
function PlatformBlochPanel(props: PanelProps) {
  const [scanIndex, setScanIndex] = useState(0);
  const [input, setInput] = useState<ScienceInput>(blochDefaults);
  const [cursor, setCursor] = useState(0);
  const [angle, setAngle] = useState(0.5);
  const [id, setId] = useState("");
  const [replay, setReplay] = useState<BlochReplay>();
  const [manual, setManual] = useState<string[]>([]);
  const applied = useRef("");
  const calc = useCalculation(props, "bloch");
  const record = props.records.find(r => r.id === id && r.summary !== true);
  const selectRecord = (value: string) => {
    setId(value);
    applied.current = "";
    setReplay(undefined);
    setInput(blochDefaults());
    setManual([]);
    calc.invalidate();
    setCursor(0);
  };
  useEffect(() => {
    if (!record || applied.current === record.id) return;
    if (record.kind === "bloch") {
      applied.current = record.id;
      setReplay(undefined);
      setInput({ ...blochDefaults(), ...record.input });
      setScanIndex(Math.max(0, record.input.timesNs?.indexOf(record.input.selectedDelayNs) ?? 0));
      setManual([]);
      calc.invalidate();
      calc.setResult(record.result);
      setCursor(Math.max(0, (record.result?.trajectory?.length ?? 1) - 1));
      return;
    }
    const next = deriveBlochReplay(record);
    applied.current = record.id;
    setReplay(next);
    setInput({ ...blochDefaults(), ...next.input });
    setScanIndex(Math.max(0, (next.input.timesNs?.length ?? 1) - 1));
    setManual([]);
    calc.invalidate();
    setCursor(200);
  }, [record?.id, record?.summary]);
  const update = (k: string, v: any) => {
    const next = { ...input, [k]: v };
    if (k === "durationNs") delete next.timesNs;
    setInput(next);
    setManual(keys => [...new Set([...keys, k, ...(k === "durationNs" ? ["timesNs"] : [])])]);
    calc.invalidate();
    setCursor(0);
  };
  const changeSequence = (sequence: string) => {
    setInput({
      ...input,
      sequence,
      initialState: sequence === "x" ? "0" : sequence === "t1" ? "1" : "+x",
      durationNs: sequence === "x" ? 50 : 50000,
      timesNs: undefined,
      analysisPhaseHz: 0,
      analysisPhaseDeg: 0,
      readoutSign: 1,
      refocusAxis: "x",
    });
    setManual(keys => [
      ...new Set([
        ...keys,
        "sequence",
        "initialState",
        "durationNs",
        "timesNs",
        "analysisPhaseHz",
        "analysisPhaseDeg",
        "readoutSign",
        "refocusAxis",
      ]),
    ]);
    calc.invalidate();
    setCursor(0);
  };
  const origin = (key: string) =>
    record?.kind === "bloch" && !manual.includes(key)
      ? "已保存模型输入"
      : replay?.sourceFields[key] && !manual.includes(key)
        ? replay.sourceFields[key]
        : "人工设定";
  const scanMode = Boolean(
    record &&
    Array.isArray(input.timesNs) &&
    (replay?.input.timesNs || (record.kind === "bloch" && input.replayScan === true)),
  );
  const payload = (index = scanIndex) => ({
    ...input,
    replayScan: scanMode,
    selectedDelayNs: scanMode ? input.timesNs[index] : undefined,
    resourceId: record?.scope.resourceId,
    replaySource: replay
      ? {
          ...replay.source,
          sourceFields: replay.sourceFields,
          manualOverrides: manual,
          missingFields: replay.missingFields,
          warnings: replay.warnings,
        }
      : record?.kind === "bloch"
        ? input.replaySource
        : undefined,
  });
  const selectScan = (index: number) => {
    setScanIndex(index);
    setCursor(200);
    void calc.run(payload(index));
  };
  const trajectory = calc.result?.trajectory ?? [];
  const point = trajectory[Math.min(cursor, trajectory.length - 1)];
  const projection = (v: [number, number, number]) => {
    const p = projectBloch(v, angle);
    return [180 + p[0] * 115, 160 + p[1] * 115];
  };
  const current = point ? projection([point.x, point.y, point.z]) : [180, 160];
  const p1 = resultPlots(calc.result).filter(
    s => /p1|probability|布居/i.test(s.name) || s.quantity === "excited_probability",
  );
  const measuredPlots = resultPlots(record?.kind === "measurement" ? record.result : undefined);
  const measuredUnit = measuredPlots[0]?.xUnit;
  const measuredScale =
    measuredUnit === "s" ? 1e9 : ["us", "μs", "µs"].includes(measuredUnit) ? 1000 : measuredUnit === "ns" ? 1 : null;
  const measuredCursor =
    scanMode && measuredScale && finite(calc.result?.selectedDelayNs)
      ? measuredPlots[0]?.x.findIndex(t => t * measuredScale === calc.result!.selectedDelayNs)
      : undefined;
  return (
    <article className="science-card">
      <h3>时序、模型与读出投影</h3>
      <RecordSelect
        onLoad={props.loadRecord}
        records={props.records.filter(r => r.kind === "measurement" && (r.dataKind ?? r.result?.dataKind) === "real")}
        value={record?.kind === "bloch" ? "" : id}
        onChange={selectRecord}
        label="关联同一比特的已有测量记录"
      />
      <RecordSelect
        onLoad={props.loadRecord}
        records={props.records.filter(r => r.kind === "bloch")}
        value={record?.kind === "bloch" ? id : ""}
        onChange={selectRecord}
        label="恢复已保存布洛赫模型"
      />
      {record?.kind === "bloch" && (
        <p className="science-note">
          已恢复原模型输入与保存结果 · {record.result?.modelVersion ?? "版本未记录"}。修改后可重新预览。
        </p>
      )}
      {id && !record && <p role="status">正在载入所选记录；完整来源到达后才带入参数。</p>}
      {replay && (
        <div role="status" className="science-note">
          <p>{scienceRecordLabel(record!)}。带入值来自该记录，球图始终是模型。</p>
          {replay.warnings.map((warning, i) => (
            <p key={i}>{warning}</p>
          ))}
          {replay.missingFields.length > 0 && (
            <p>未带入：{replay.missingFields.join("、")}。对应字段保留人工设定，不能视作实测值。</p>
          )}
          {manual.length > 0 && <p>已手动修改模型参数；不再声称与原采集配置完全相同。</p>}
        </div>
      )}
      {scanMode && (
        <p className="science-note">
          原扫描等待时长：{fmt(input.timesNs[0] / 1000)}–{fmt(input.timesNs[input.timesNs.length - 1] / 1000)}{" "}
          μs。模型瞬时 π 的中心随所选等待缩放；原生有限宽度脉冲以归档执行时序为准。
        </p>
      )}
      <div className="science-form">
        <label className="science-field">
          <span>
            实验<small>{origin("sequence")}</small>
          </span>
          <select value={input.sequence} onChange={e => changeSequence(e.target.value)}>
            {[
              ["x", "X 门旋转"],
              ["t1", "T₁ 弛豫"],
              ["ramsey", "Ramsey · T₂*"],
              ["echo", "Hahn echo · T₂"],
              ["cpmg", "CPMG · T₂(N)"],
            ].map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="science-field">
          <span>
            初态<small>{origin("initialState")}</small>
          </span>
          <select value={input.initialState} onChange={e => update("initialState", e.target.value)}>
            {["0", "1", "+x", "+y"].map(s => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <NumberField
          label={scanMode ? "原扫描等待上限" : "总演化时间"}
          unit={`ns · ${origin("durationNs")}`}
          min={0}
          value={input.durationNs}
          onChange={v => update("durationNs", v)}
        />
        <NumberField
          label="驱动 Rabi 频率"
          unit={`Hz · ${origin("rabiHz")}`}
          value={input.rabiHz}
          onChange={v => update("rabiHz", v)}
        />
        <NumberField
          label="失谐"
          unit={`Hz · ${origin("detuningHz")}`}
          value={input.detuningHz}
          onChange={v => update("detuningHz", v)}
        />
        <NumberField
          label="T₁"
          unit={`ns · ${origin("t1Ns")}`}
          min={0}
          value={input.t1Ns}
          onChange={v => update("t1Ns", v)}
        />
        <NumberField
          label={input.sequence === "ramsey" ? "T₂*" : input.sequence === "cpmg" ? "T₂(N)" : "T₂"}
          unit={`ns · ${origin("t2Ns")}`}
          min={0}
          value={input.t2Ns}
          onChange={v => update("t2Ns", v)}
        />
        {input.sequence === "cpmg" && (
          <NumberField
            label="π 脉冲数 N"
            unit={origin("piPulses")}
            min={1}
            max={64}
            step={1}
            value={input.piPulses}
            onChange={v => update("piPulses", v)}
          />
        )}
      </div>
      <details className="science-details">
        <summary>制备与末端分析相位</summary>
        <p>
          已核对的原生横向序列以模型 +x
          表示制备态；手动修改后以所选初态为准。末端分析相位与自由演化失谐分开。重聚焦脉冲采用瞬时理想模型。
        </p>
        <div className="science-form">
          <NumberField
            label="末端分析相位扫描"
            unit={`Hz · ${origin("analysisPhaseHz")}`}
            value={input.analysisPhaseHz}
            onChange={v => update("analysisPhaseHz", v)}
          />
          <NumberField
            label="末端分析初相"
            unit={`° · ${origin("analysisPhaseDeg")}`}
            value={input.analysisPhaseDeg}
            onChange={v => update("analysisPhaseDeg", v)}
          />
          <label className="science-field">
            <span>读出投影符号</span>
            <select
              aria-label="读出投影符号"
              value={input.readoutSign}
              onChange={e => update("readoutSign", Number(e.target.value))}
            >
              <option value={1}>+1</option>
              <option value={-1}>−1</option>
            </select>
          </label>
          <label className="science-field">
            <span>重聚焦旋转轴（模型坐标）</span>
            <select
              aria-label="重聚焦旋转轴"
              value={input.refocusAxis}
              onChange={e => update("refocusAxis", e.target.value)}
            >
              <option value="x">X</option>
              <option value="y">Y</option>
            </select>
          </label>
        </div>
      </details>
      <Actions
        busy={calc.busy || Boolean(id && (!record || applied.current !== id))}
        onPreview={() => void calc.run(payload())}
        onSave={() => void calc.run(payload(), true)}
      />
      <button
        onClick={() => {
          selectRecord("");
          setInput({ ...blochDefaults(), t1Ns: 1e16, t2Ns: 1e16 });
        }}
      >
        设置理想 X 门参数
      </button>
      <PanelError value={calc.error} />
      <div className="science-bloch-layout">
        <div>
          <svg className="science-bloch" viewBox="0 0 360 330" role="img" aria-label="模型布洛赫球">
            <circle cx="180" cy="160" r="115" className="science-sphere" />
            <ellipse cx="180" cy="160" rx="115" ry="35" className="science-sphere" />
            <ellipse cx="180" cy="160" rx="35" ry="115" className="science-sphere" />
            <line x1="50" x2="310" y1="160" y2="160" className="science-grid" />
            <line x1="180" x2="180" y1="28" y2="292" className="science-grid" />
            <text x="188" y="32">
              |0⟩
            </text>
            <text x="188" y="302">
              |1⟩
            </text>
            <path
              d={trajectory.map((p, i) => `${i ? "L" : "M"}${projection([p.x, p.y, p.z]).join(",")}`).join(" ")}
              stroke={colors[1]}
              fill="none"
              strokeWidth="2"
            />
            {point && (
              <>
                <line x1="180" y1="160" x2={current[0]} y2={current[1]} stroke={colors[0]} strokeWidth="3" />
                <circle cx={current[0]} cy={current[1]} r="6" fill={colors[0]} />
              </>
            )}
            <text x="180" y="326" textAnchor="middle">
              {input.sequence === "x" ? "X 门模型轨迹" : "开放系统模型轨迹"} · 非完整态实测
            </text>
          </svg>
          <label className="science-slider">
            旋转视角
            <input
              aria-label="球面视角"
              type="range"
              min="0"
              max="6.28"
              step=".02"
              value={angle}
              onChange={e => setAngle(Number(e.target.value))}
            />
          </label>
        </div>
        <div>
          {p1.length ? (
            <Plot
              series={p1}
              label={scanMode ? "各扫描等待的模型末端读出" : "模型激发态概率"}
              cursor={scanMode ? calc.result?.selectedScanIndex : cursor}
              onPoint={scanMode ? selectScan : setCursor}
            />
          ) : (
            <Empty>点击更新预览生成模型轨迹</Empty>
          )}
          {point && (
            <div className="science-point">
              t = {fmt(point.t)} ns · x = {fmt(point.x)} · y = {fmt(point.y)} · z = {fmt(point.z)} · 球面 z 投影 P₁ ={" "}
              {fmt(point.p1)}
            </div>
          )}
        </div>
      </div>
      {scanMode && calc.result && (
        <label className="science-field">
          <span>所选扫描等待（末端读出点）</span>
          <select
            aria-label="所选扫描等待"
            value={calc.result.selectedScanIndex ?? scanIndex}
            onChange={e => selectScan(Number(e.target.value))}
          >
            {input.timesNs.map((t: number, i: number) => (
              <option key={i} value={i}>
                {fmt(t)} ns
              </option>
            ))}
          </select>
          <small>球图与下方脉冲段仅属于所选等待实验；实测点对应其末端，不对应中途轨迹。</small>
          {finite(calc.result.metrics?.selectedReadoutP1) && (
            <small>所选等待的模型末端读出 P₁ = {fmt(calc.result.metrics.selectedReadoutP1)}</small>
          )}
        </label>
      )}
      {trajectory.length > 0 && (
        <>
          <label className="science-slider">
            {scanMode ? "所选实验内部模型时间" : "同步时间游标"}
            <input
              type="range"
              aria-label={scanMode ? "所选实验内部模型时间" : "同步时间游标"}
              min={0}
              max={trajectory.length - 1}
              value={Math.min(cursor, trajectory.length - 1)}
              step={1}
              onChange={e => setCursor(Number(e.target.value))}
            />
          </label>
          {calc.result && <BlochProtocolTimeline result={calc.result} cursorNs={point?.t} />}
        </>
      )}
      {record && (
        <>
          <p>
            单轴读出仅是实测投影。
            {scanMode
              ? "每个扫描等待点分别生成对应时长的序列和末态；球图仍是模型，不是完整态实测。"
              : "当前为人工模型序列；原采集仅供并列查看，不按中途轨迹配对。"}
          </p>
          <Plot
            series={measuredPlots}
            label="已有采集投影"
            cursor={measuredCursor}
            onPoint={i => {
              const x = resultPlots(record.result)[0]?.x[i];
              if (finite(x) && scanMode && measuredScale) {
                const index = input.timesNs.findIndex((t: number) => t === x * measuredScale);
                if (index >= 0) selectScan(index);
              }
            }}
          />
        </>
      )}
      <Details
        value={{ input, modelVersion: calc.result?.modelVersion, replaySource: replay, manualOverrides: manual }}
        title="模型参数来源：人工设定 / 引用记录"
      />
    </article>
  );
}
function ComparePanel(props: PanelProps) {
  const [left, setLeft] = useState(props.initialComparisonRecordId ?? "");
  const [calibrationId, setCalibrationId] = useState("");
  const [excluded, setExcluded] = useState<number[]>([]);
  const [right, setRight] = useState("");
  const [ls, setLs] = useState("");
  const [rs, setRs] = useState("");
  const [sequence, setSequence] = useState("x");
  const [rabi, setRabi] = useState(1e7);
  const [t1, setT1] = useState(50000);
  const [t2, setT2] = useState(30000);
  const [comparison, setComparison] = useState<ScienceResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const calc = useCalculation(props, "simulation");
  const comparisonVersion = useRef(0);
  useEffect(
    () => () => {
      comparisonVersion.current++;
    },
    [],
  );
  const clearComparison = () => {
    setExcluded([]);
    comparisonVersion.current++;
    setComparison(undefined);
    setError("");
  };
  const l = props.records.find(r => r.id === left && r.summary !== true),
    r = props.records.find(r => r.id === right && r.summary !== true);
  const input = () =>
    l
      ? {
          ...modelInputFromRecord(l, {}),
          readoutCalibrationRecordId: calibrationId || undefined,
          sourceSeriesId: ls || (l.result?.sourceSeries ?? l.result?.series)?.[0]?.id,
          modelParameters: comparisonModelParameters(l, {
            sequence,
            rabiHz: rabi,
            t1Ns: t1,
            t2Ns: t2,
            detuningHz: 0,
            initialState: sequence === "t1" ? "1" : sequence === "x" ? "0" : "+x",
          }),
        }
      : {};
  const compare = async (mask: number[] = excluded) => {
    if (!l || !r) return;
    const current = ++comparisonVersion.current;
    setBusy(true);
    setError("");
    try {
      const answer = await createScienceGateway(props.gateway).compare(
        l.id,
        r.id,
        ls || (l.result?.sourceSeries ?? l.result?.series)?.[0]?.id || "",
        rs || (r.result?.sourceSeries ?? r.result?.series)?.[0]?.id || "",
        mask,
      );
      if (current === comparisonVersion.current) {
        setComparison(answer);
        setExcluded(mask);
      }
    } catch (e) {
      if (current === comparisonVersion.current) {
        setComparison(undefined);
        setError(errorText(e));
      }
    } finally {
      setBusy(false);
    }
  };
  return (
    <article className="science-card">
      <h3>复用实验配置，逐点核对</h3>
      <p>仿真从保存记录冻结目标、扫描点和输入。补充模型参数独立记录，重新计算不会覆盖原对照。</p>
      <div className="science-form">
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records.filter(r => r.kind === "measurement")}
          value={left}
          onChange={v => {
            setLeft(v);
            setLs("");
            setCalibrationId("");
            clearComparison();
            calc.invalidate();
          }}
          label="原始采集记录"
        />
        <label className="science-field">
          <span>使用的原始曲线</span>
          <select
            value={ls}
            onChange={e => {
              setLs(e.target.value);
              setCalibrationId("");
              clearComparison();
              calc.invalidate();
            }}
          >
            <option value="">首条曲线</option>
            {(l?.result?.sourceSeries ?? l?.result?.series)?.map(s => (
              <option key={s.id} value={s.id}>
                {s.label} · {s.quantity} / {s.unit}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="science-form">
        <label className="science-field">
          <span>模型实验</span>
          <select
            disabled={l?.dataKind === "real"}
            value={measuredModelSequence(l) ?? sequence}
            onChange={e => {
              setSequence(e.target.value);
              calc.invalidate();
            }}
          >
            {[
              ["x", "Rabi / X 旋转"],
              ["t1", "T₁"],
              ["ramsey", "Ramsey"],
              ["echo", "Hahn echo"],
              ["cpmg", "CPMG"],
            ].map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <NumberField
          label="Rabi 频率"
          unit="Hz · 人工设定"
          value={rabi}
          onChange={v => {
            setRabi(v);
            calc.invalidate();
          }}
        />
        <NumberField
          label="T₁"
          unit="ns · 人工设定"
          min={0}
          value={t1}
          onChange={v => {
            setT1(v);
            calc.invalidate();
          }}
        />
        <NumberField
          label="T₂"
          unit="ns · 人工设定"
          min={0}
          value={t2}
          onChange={v => {
            setT2(v);
            calc.invalidate();
          }}
        />
      </div>
      <ReadoutCalibrationImport
        onLoad={props.loadRecord}
        gateway={props.gateway}
        source={l}
        seriesId={ls || (l?.result?.sourceSeries ?? l?.result?.series)?.[0]?.id || ""}
        records={props.records}
        value={calibrationId}
        onChange={id => {
          setCalibrationId(id);
          calc.invalidate();
        }}
        refresh={props.refresh}
      />
      <div className="science-actions">
        <button disabled={!l || calc.busy} onClick={() => void calc.run(input())}>
          按原扫描点仿真
        </button>
        <button disabled={!l || calc.busy} onClick={() => void calc.run(input(), true)}>
          保存同配置仿真
        </button>
      </div>
      <PanelError value={calc.error} />
      <div className="science-two-columns">
        <div>
          {l && (
            <Plot
              series={resultPlots(l.result).filter(
                (_, i) => !ls || (l.result?.sourceSeries ?? l.result?.series)?.[i]?.id === ls,
              )}
              label="原始观测量"
            />
          )}
        </div>
        <div>
          <Result result={calc.result} />
        </div>
      </div>
      <h4>已有记录之间的逐点对照</h4>
      <div className="science-form">
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records.filter(r => r.id !== left && ["measurement", "simulation"].includes(r.kind))}
          value={right}
          onChange={v => {
            setRight(v);
            setRs("");
            clearComparison();
          }}
          label="第二条保存记录（模型或复测）"
        />
        <label className="science-field">
          <span>对照曲线</span>
          <select
            value={rs}
            onChange={e => {
              setRs(e.target.value);
              clearComparison();
            }}
          >
            <option value="">首条曲线</option>
            {(r?.result?.sourceSeries ?? r?.result?.series)?.map(s => (
              <option key={s.id} value={s.id}>
                {s.label} · {s.quantity} / {s.unit}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="science-actions">
        <button disabled={!l || !r || busy} onClick={() => void compare()}>
          {busy ? "正在核对…" : "检查条件并比较"}
        </button>
      </div>
      <PanelError value={error} />
      {comparison && (
        <>
          {comparison.observationCalibration && (
            <p className="science-note">以外部标定有效为条件的读出响应差值；未经本平台独立验收。</p>
          )}
          <Result result={comparison} />
          {comparison.axes?.x && (
            <div className="science-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>扫描点</th>
                    <th>左记录</th>
                    <th>右记录</th>
                    <th>左 − 右</th>
                    <th>比较范围</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.axes.x.values.map((x: number, i: number) => (
                    <tr key={i}>
                      <td>{fmt(x)}</td>
                      <td>
                        {excluded.includes(x)
                          ? `${fmt(comparison.view?.originalLeftValues?.[i])}（暂不比较）`
                          : fmt(comparison.series?.[0]?.values[i])}
                      </td>
                      <td>{fmt(comparison.series?.[1]?.values[i])}</td>
                      <td>
                        {comparison.series?.[2]?.values[i] == null ? "缺点" : fmt(comparison.series?.[2]?.values[i])}
                      </td>
                      <td>
                        {(l?.result?.sourceSeries ?? l?.result?.series)?.some(s =>
                          (s.x ?? l?.result?.axes?.x?.values ?? []).includes(x),
                        ) && (
                          <button
                            disabled={busy}
                            onClick={() =>
                              void compare(excluded.includes(x) ? excluded.filter(v => v !== x) : [...excluded, x])
                            }
                          >
                            {excluded.includes(x) ? "恢复此点" : "暂不比较此点"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      <Details value={l} title="实测记录及原始来源" />
      <Details value={r} title="模型或复测记录及原始来源" />
      <p className="science-note">
        概率与 I/Q 或 ADC 响应不可直接相减。缺失点保留空缺；横轴、物理量、单位或配置不匹配时显示原因。
      </p>
    </article>
  );
}
interface StabilityRound {
  intervalAnchor?: { acquiredAt?: string } | null;
  number: number;
  state: string;
  workflowId: string;
  startedAt: string;
  finishedAt?: string;
  frequencyHz: number | null;
  referenceFrequencyHz?: number;
  driftHz: number | null;
  t1Seconds: number | null;
  frequencyAttemptId?: string;
  t1AttemptId?: string;
  error?: string;
}
interface StabilitySchedule {
  clockPolicy?: string;
  id: string;
  revision: number;
  name?: string;
  sourceWorkflowId: string;
  resourceId: string;
  chipVersionId?: string;
  deploymentVersionId?: string;
  state: string;
  intervalSeconds: number;
  maxRounds: number;
  spanHz: number;
  points: number;
  nextDueAt?: string;
  createdAt: string;
  rounds: StabilityRound[];
}
function StabilityPanel(props: PanelProps) {
  const [schedules, setSchedules] = useState<StabilitySchedule[]>([]);
  const [selected, setSelected] = useState("");
  const [version, setVersion] = useState("");
  const [hours, setHours] = useState(3);
  const [rounds, setRounds] = useState(3);
  const [span, setSpan] = useState(2e6);
  const [points, setPoints] = useState(101);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const requestLock = useRef(false);
  let parameterError = "";
  try {
    stabilityScheduleParameters({ hours, rounds, span, points });
  } catch (cause) {
    parameterError = errorText(cause);
  }
  useEffect(() => {
    let active = true;
    let pending = false;
    const refresh = async () => {
      if (pending) return;
      pending = true;
      try {
        const result = await props.gateway.get<{ schedules: StabilitySchedule[] }>("/stability");
        if (active) {
          setSchedules(result.schedules ?? []);
          setError("");
        }
      } catch (e) {
        if (active) setError(errorText(e));
      } finally {
        pending = false;
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [props.gateway]);
  const act = async (action?: string) => {
    if (requestLock.current) return;
    requestLock.current = true;
    setBusy(true);
    setError("");
    try {
      const current = schedules.find(s => s.id === selected);
      if (action && !current) throw new Error("请先选择周期计划");
      if (!action && !props.workflow) throw new Error("请先选择来源标定任务");
      const value =
        action && current
          ? await props.gateway.write<StabilitySchedule>(
              `/stability/schedules/${encodeURIComponent(current.id)}/actions`,
              { operationId: crypto.randomUUID(), expectedRevision: current.revision, action },
            )
          : await props.gateway.write<StabilitySchedule>("/stability/schedules", {
              operationId: crypto.randomUUID(),
              sourceWorkflowId: props.workflow!.id,
              resourceId: props.workflow!.resourceIds?.[0] ?? props.workflow!.target,
              ...stabilityScheduleParameters({ hours, rounds, span, points }),
            });
      setSchedules(old => [...old.filter(s => s.id !== value.id), value]);
      setSelected(value.id);
      props.notify(action ? "周期计划状态已更新" : "周期计划已保存，尚未启动");
    } catch (e) {
      setError(errorText(e));
    } finally {
      requestLock.current = false;
      setBusy(false);
    }
  };
  const filtered = schedules.filter(
    s =>
      (!props.workflow || s.resourceId === (props.workflow.resourceIds?.[0] ?? props.workflow.target)) &&
      (!version || s.chipVersionId === version),
  );
  const schedule = filtered.find(s => s.id === selected);
  const data = schedule?.rounds ?? [];
  const times = data.map(r => {
    const at = stabilityRoundClock(schedule!, r).at;
    return at ? new Date(at).getTime() / 3600000 : NaN;
  });
  const origin = Math.min(...times.filter(Number.isFinite));
  const x = times.map(t => (Number.isFinite(t) && Number.isFinite(origin) ? t - origin : NaN));
  const status = (s: string) =>
    (
      ({
        draft: "未启动",
        running: "运行中",
        paused: "已暂停",
        completed: "已完成",
        aborted: "已终止",
        queued: "等待执行",
        failed: "失败",
        interrupted: "采集中断",
      }) as Record<string, string>
    )[s] ?? s;
  return (
    <article className="science-card">
      <h3>周期定频 → 同轮 T₁</h3>
      <StabilityReportPanel
        key={props.workflow?.id ?? "all"}
        gateway={props.gateway}
        resourceId={props.workflow?.resourceIds?.[0] ?? props.workflow?.target}
      />
      <p>本轮可信频率传给本轮 T₁；定频失败时保留缺测。{stabilityClockNote(schedule)}重启后计划暂停，需明确恢复。</p>
      <div className="science-form">
        <NumberField
          label="轮次间隔"
          unit="小时"
          min={stabilityScheduleBounds.hours.min}
          max={stabilityScheduleBounds.hours.max}
          step={1 / 60}
          value={hours}
          onChange={setHours}
        />
        <NumberField label="最大轮次" min={1} max={1000} step={1} value={rounds} onChange={setRounds} />
        <NumberField label="精扫频宽" unit="Hz" min={1000} max={1e8} value={span} onChange={setSpan} />
        <NumberField label="频率点数" min={3} max={161} step={1} value={points} onChange={setPoints} />
      </div>
      <div className="science-actions">
        <button disabled={!props.workflow || busy || Boolean(parameterError)} onClick={() => void act()}>
          保存周期计划
        </button>
        <small>源任务：{props.workflow?.name ?? "尚未选择"}</small>
      </div>
      {parameterError && (
        <p role="status" className="science-note">
          {parameterError}
        </p>
      )}
      <PanelError value={error} />
      <div className="science-form">
        <label className="science-field">
          <span>芯片版本</span>
          <select
            aria-label="计划芯片版本"
            value={version}
            onChange={e => {
              setVersion(e.target.value);
              setSelected("");
            }}
          >
            <option value="">全部版本</option>
            {[...new Set(schedules.map(s => s.chipVersionId).filter(Boolean))].map(v => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="science-field">
          <span>已有周期计划</span>
          <select aria-label="已有周期计划" value={selected} onChange={e => setSelected(e.target.value)}>
            <option value="">选择计划查看趋势</option>
            {filtered.map(s => (
              <option key={s.id} value={s.id}>
                {s.name ?? s.id} · {status(s.state)} · {s.resourceId}
              </option>
            ))}
          </select>
        </label>
      </div>
      {schedule ? (
        <>
          <div className="science-actions">
            {["draft", "paused"].includes(schedule.state) && (
              <button disabled={busy} className="science-primary" onClick={() => void act("start")}>
                启动周期测量
              </button>
            )}
            {schedule.state === "running" && (
              <button disabled={busy} onClick={() => void act("pause")}>
                暂停后续轮次
              </button>
            )}
            {["draft", "running", "paused"].includes(schedule.state) && (
              <button disabled={busy} onClick={() => void act("abort")}>
                终止周期计划
              </button>
            )}
            <span>
              {status(schedule.state)} · 下轮{" "}
              {schedule.nextDueAt
                ? new Date(schedule.nextDueAt).toLocaleString()
                : schedule.state === "running"
                  ? "待首测采集完成"
                  : "未安排"}
            </span>
          </div>
          <div className="science-two-columns">
            <Plot
              label="频率漂移"
              series={[
                {
                  name: "相对本轮参考频率",
                  x,
                  y: data.map(r => r.driftHz),
                  xUnit: "距首轮 / h",
                  yUnit: "Hz",
                  source: "measured",
                },
              ]}
            />
            <Plot
              label="本轮 T₁ 趋势"
              series={[
                {
                  name: "T₁",
                  x,
                  y: data.map(r => (finite(r.t1Seconds) ? r.t1Seconds * 1e6 : null)),
                  xUnit: "距首轮 / h",
                  yUnit: "μs",
                  source: "measured",
                },
              ]}
            />
          </div>
          <div className="science-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>轮次 / 时间基准</th>
                  <th>状态</th>
                  <th>频率 / Hz</th>
                  <th>漂移 / Hz</th>
                  <th>T₁ / μs</th>
                  <th>来源 / 原因</th>
                </tr>
              </thead>
              <tbody>
                {data.map(r => (
                  <tr key={r.number}>
                    <td>
                      {r.number}
                      <small>
                        {stabilityRoundClock(schedule, r).label}：
                        {stabilityRoundClock(schedule, r).at
                          ? new Date(stabilityRoundClock(schedule, r).at!).toLocaleString()
                          : "尚无采集时间"}
                      </small>
                    </td>
                    <td>{status(r.state)}</td>
                    <td>{r.frequencyHz == null ? "未获得有效频率" : fmt(r.frequencyHz)}</td>
                    <td>{fmt(r.driftHz)}</td>
                    <td>{r.t1Seconds == null ? "本轮未测" : fmt(r.t1Seconds * 1e6)}</td>
                    <td>
                      {r.error ?? r.workflowId}
                      <Details
                        value={{
                          frequencyAttemptId: r.frequencyAttemptId,
                          t1AttemptId: r.t1AttemptId,
                          referenceFrequencyHz: r.referenceFrequencyHz,
                          queuedAt: r.startedAt,
                          intervalAnchor: r.intervalAnchor,
                          finishedAt: r.finishedAt,
                        }}
                        title="关联证据"
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Details value={schedule} title="完整计划与轮次记录" />
        </>
      ) : (
        <Empty>选择已有计划查看频率与 T₁；没有记录的时段保持空缺。</Empty>
      )}
    </article>
  );
}
function IndependentHalfGate({ scan, record }: { scan?: ScienceRecord; record: ScienceRecord }) {
  const evidence = sameHalfGateEvidence(scan, record);
  if (!evidence.ready)
    return (
      <>
        <Empty>门保真度待确认：{evidence.reason}</Empty>
        <Details value={record} title="该记录的原始诊断与方法" />
      </>
    );
  const gate = evidence.gate,
    irb = gate.irb,
    pulse = evidence.pulse.identity,
    interval = irb?.bootstrap?.intervals_unclipped?.F_X_half_conditional;
  return (
    <>
      <p className="science-pill">{evidence.reason}</p>
      <Result result={record.result} />
      <div className="science-metrics">
        <div>
          <small>同一 X/2 门条件保真度</small>
          <strong>{fmt(irb?.F_X_half_conditional)}</strong>
          <small>95% 配对 bootstrap 条件区间：{interval?.map(fmt).join(" – ") ?? "未记录"}</small>
        </div>
        <div>
          <small>实际目标脉冲</small>
          <strong>
            {pulse?.shape} · {fmt(pulse?.durationS * 1e9)} ns
          </strong>
          <small>
            半门幅度 {fmt(pulse?.amplitude)} · {scienceGateCoefficientLabel(pulse)}
          </small>
        </div>
        <div>
          <small>独立参考</small>
          <strong>PRE 留出 {gate.reference?.pre?.projection?.validation_captures?.length ?? "—"} 轮</strong>
          <small>POST 漂移诊断上界 {fmt(gate.reference?.post?.reference_drift_upper_diagnostic)}</small>
        </div>
      </div>
      <p className="science-note">
        区间以本次独立 IQ 投影、采集、脉冲实现及单指数模型为条件，不包含系统模型误差，也不是泄漏估计。
      </p>
      {(!gate.rabiLineage?.amplitude || !gate.rabiLineage?.time) && (
        <p className="science-note">幅度 / 时间 Rabi 来源尚未全部闭合，R11 整体验收仍待补齐；本次同门表征单独保留。</p>
      )}
      {gate.rabiLineage?.timeWindow && (
        <p className="science-note">
          时间窗来源：DC 时间 Rabi 连续拟合 {fmt(gate.rabiLineage.timeWindow.sourceContinuousDurationS * 1e9)} ns → 0.25
          ns 网格 {fmt(gate.rabiLineage.timeWindow.targetDurationS * 1e9)} ns，量化偏差{" "}
          {fmt(gate.rabiLineage.timeWindow.quantizationErrorS * 1e12)} ps。它只支持工作点/时间窗；形状 π
          与半门采集分别证明实际旋转。
        </p>
      )}
      <Details
        value={{
          pulse: evidence.pulse,
          rabiLineage: gate.rabiLineage,
          sourceReferences: gate.sourceReferences,
          bootstrap: irb?.bootstrap,
          reference: gate.reference,
        }}
        title="脉冲、扫描与门表征的独立来源"
      />
    </>
  );
}
function DragPanel(props: PanelProps) {
  const [input, setInput] = useState<ScienceInput>({
    amplitude: 0.5,
    durationNs: 20,
    frequencyHz: 5e9,
    phaseDeg: 0,
    shape: "gaussian",
    sigmaNs: 20 / 6,
    points: 201,
    alphaNs: 0,
  });
  const [rabiId, setRabiId] = useState("");
  const [scanId, setScanId] = useState("");
  const [rbId, setRbId] = useState("");
  const calc = useCalculation(props, "drag");
  const update = (k: string, v: any) => {
    setInput({ ...input, [k]: v });
    calc.invalidate();
  };
  const rabi = props.records.find(r => r.id === rabiId && r.summary !== true),
    scan = props.records.find(r => r.id === scanId && r.summary !== true),
    rb = props.records.find(r => r.id === rbId && r.summary !== true);
  const payload = () => ({
    ...input,
    rabiSourceRecordId: rabiId || undefined,
    coefficientScanRecordId: scanId || undefined,
    independentRBRecordId: rbId || undefined,
  });
  const importRabi = () => {
    if (!rabi) return;
    const p = { ...rabi.result?.parameters, ...rabi.input };
    setInput({
      ...input,
      amplitude: Number(p.drive_amp ?? p.amplitude ?? input.amplitude),
      durationNs: Number(p.drive_length_s != null ? p.drive_length_s * 1e9 : (p.durationNs ?? input.durationNs)),
      frequencyHz: Number(p.drive_hz ?? p.frequencyHz ?? input.frequencyHz),
    });
    calc.invalidate();
  };
  return (
    <article className="science-card">
      <h3>XY 驱动 DRAG 与独立门验证</h3>
      <p>零参考相位下 I 为主包络，Q = −α · dI/dt。这里的 I/Q 是驱动基带样点，读出 I/Q 另列在来源记录。</p>
      <div className="science-form">
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records}
          value={rabiId}
          onChange={v => {
            setRabiId(v);
            calc.invalidate();
          }}
          label="Rabi 标定来源"
        />
        <button disabled={!rabi} onClick={importRabi}>
          带入幅度与脉宽
        </button>
        <NumberField label="驱动幅度" unit="a.u." value={input.amplitude} onChange={v => update("amplitude", v)} />
        <NumberField label="脉宽" unit="ns" min={0} value={input.durationNs} onChange={v => update("durationNs", v)} />
        <NumberField label="高斯 σ" unit="ns" min={0} value={input.sigmaNs} onChange={v => update("sigmaNs", v)} />
        <NumberField label="DRAG α" unit="ns" value={input.alphaNs} onChange={v => update("alphaNs", v)} />
        <NumberField label="初相" unit="°" value={input.phaseDeg} onChange={v => update("phaseDeg", v)} />
      </div>
      <Actions
        busy={calc.busy}
        onPreview={() => void calc.run(payload())}
        onSave={() => void calc.run(payload(), true)}
      />
      <PanelError value={calc.error} />
      <Result result={calc.result} />
      <div className="science-two-columns">
        <div>
          <RecordSelect
            onLoad={props.loadRecord}
            records={props.records}
            value={scanId}
            onChange={v => {
              setScanId(v);
              calc.invalidate();
            }}
            label="系数扫描 / 候选复测记录"
          />
          {scan ? (
            <>
              <Result result={scan.result} />
              <ScienceAcquisitionEvidence
                key={scan.id}
                record={scan}
                gateway={props.gateway}
                renderResult={result => <Result result={result} />}
                Plot={Plot}
              />
            </>
          ) : (
            <Empty>尚未关联 DRAG 系数扫描和候选复测</Empty>
          )}
        </div>
        <div>
          <RecordSelect
            onLoad={props.loadRecord}
            records={props.records.filter(
              r => r.result?.procedureId === "sq_drag_irb" || r.provenance?.procedureId === "sq_drag_irb",
            )}
            value={rbId}
            onChange={v => {
              setRbId(v);
              calc.invalidate();
            }}
            label="独立门表征记录（参考与交错 RB）"
          />
          {rb ? (
            <>
              <IndependentHalfGate scan={scan} record={rb} />
              <ScienceAcquisitionEvidence
                key={rb.id}
                record={rb}
                gateway={props.gateway}
                renderResult={result => <Result result={result} />}
                Plot={Plot}
              />
            </>
          ) : (
            <Empty>门保真度待测。DRAG 波形或系数扫描不能作为门保真度。</Empty>
          )}
        </div>
      </div>
      <p className="science-note">泄漏改善需有可分辨 |2⟩ 布居的测量；本页不从模型波形推断实测保真度。</p>
    </article>
  );
}
function ShelvePanel(props: PanelProps) {
  const [actualId, setActualId] = useState("");
  const actualRecords = props.records.filter(
    r =>
      r.kind === "measurement" && (r.result?.procedureId ?? r.provenance?.procedureId) === "sq_shelve_readout_compare",
  );
  const actual = actualRecords.find(r => r.id === actualId && r.summary !== true);
  const [f01, setF01] = useState(5e9);
  const [nu, setNu] = useState(4.875e9);
  const [drive, setDrive] = useState(4.75e9);
  const [off, setOff] = useState([
    [0, 0],
    [0, 0],
  ]);
  const [on, setOn] = useState([
    [0, 0],
    [0, 0],
  ]);
  const [specId, setSpecId] = useState("");
  const [piId, setPiId] = useState("");
  const calc = useCalculation(props, "shelve");
  const f12 = 2 * nu - f01;
  const input = () => ({
    f01Hz: f01,
    twoPhotonFrequencyHz: nu,
    anharmonicityHz: f12 - f01,
    driveFrequencyHz: drive,
    counts: off,
    shelvedCounts: on,
    spectroscopyRecordId: specId || undefined,
    pi12CalibrationRecordId: piId || undefined,
  });
  const countsEditor = (name: string, counts: number[][], set: (v: number[][]) => void) => (
    <div>
      <h4>{name}</h4>
      <div className="science-counts">
        {counts.flatMap((row, i) =>
          row.map((v, j) => (
            <NumberField
              key={`${i}${j}`}
              label={`制备 |${i}⟩ → 判为 ${j}`}
              unit="次"
              value={v}
              min={0}
              step={1}
              onChange={n => {
                set(counts.map((r, a) => r.map((cell, b) => (a === i && b === j ? n : cell))));
                calc.invalidate();
              }}
            />
          )),
        )}
      </div>
    </div>
  );
  return (
    <article className="science-card">
      <h3>SHELVE 辅助读出</h3>
      <RecordSelect
        onLoad={props.loadRecord}
        records={actualRecords}
        value={actualId}
        onChange={setActualId}
        label="真实 SHELVE 留出读出记录"
      />
      {actual ? (
        <>
          <Result result={actual.result} />
          <Details value={actual} title="该次真实采集的冻结输入与来源" />
        </>
      ) : (
        <p>关联运行证据后，可在此查看首测与独立复测的实际分类计数；手工计数不会成为真实采集记录。</p>
      )}
      <h4>候选估算与手工计数</h4>
      <p>先确认副峰是 0→2 双光子激发，再用制备 |1⟩ 的独立谱核准 f₁₂，最后标定 π₁₂。</p>
      <div className="science-form">
        <NumberField
          label="0→1 主峰 f₀₁"
          unit="Hz"
          min={0}
          value={f01}
          onChange={v => {
            setF01(v);
            calc.invalidate();
          }}
        />
        <NumberField
          label="双光子候选驱动 ν"
          unit="Hz"
          min={0}
          value={nu}
          onChange={v => {
            setNu(v);
            calc.invalidate();
          }}
        />
        <NumberField
          label="拟用 1→2 驱动频率"
          unit="Hz"
          min={0}
          value={drive}
          onChange={v => {
            setDrive(v);
            calc.invalidate();
          }}
        />
      </div>
      <div className="science-metrics">
        <div>
          <small>f₁₂ ≈ 2ν − f₀₁ / Hz</small>
          <strong>{fmt(f12)}</strong>
        </div>
        <div>
          <small>非谐性 α = f₁₂ − f₀₁ / Hz</small>
          <strong>{fmt(f12 - f01)}</strong>
        </div>
        <div>
          <small>驱动失谐 δ / Hz</small>
          <strong>{fmt(drive - f12)}</strong>
        </div>
      </div>
      <span className="science-pill">候选估算 · 待独立标定</span>
      <div className="science-form">
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records}
          value={specId}
          onChange={v => {
            setSpecId(v);
            calc.invalidate();
          }}
          label="独立 1→2 共振记录"
        />
        <RecordSelect
          onLoad={props.loadRecord}
          records={props.records}
          value={piId}
          onChange={v => {
            setPiId(v);
            calc.invalidate();
          }}
          label="π₁₂ 标定记录"
        />
      </div>
      <h4>验证样本按搁置前逻辑态计数</h4>
      <p>输入已有验证样本计数。手工填入的数字标为输入数据计算；真实验证结论需关联原始采集记录。</p>
      <div className="science-two-columns">
        {countsEditor("关闭 SHELVE", off, setOff)}
        {countsEditor("启用 SHELVE", on, setOn)}
      </div>
      <p>e₀ = n₀₁ / (n₀₀+n₀₁)，e₁ = n₁₀ / (n₁₀+n₁₁)，F = 1 − (e₀+e₁)/2。两种初态等权；改善用百分点报告。</p>
      <Actions busy={calc.busy} onPreview={() => void calc.run(input())} onSave={() => void calc.run(input(), true)} />
      <PanelError value={calc.error} />
      {calc.result?.metrics && (
        <div className="science-metrics">
          {[
            ["withoutShelve", "关闭 SHELVE"],
            ["withShelve", "启用 SHELVE"],
          ].map(([key, label]) => {
            const m = calc.result!.metrics![key] as ScienceInput | undefined;
            return (
              m && (
                <div key={key}>
                  <small>{label} · 输入计数计算</small>
                  <strong>F = {fmt(m.fidelity * 100)}%</strong>
                  <span>
                    e₀ = {fmt(m.error0 * 100)}% · e₁ = {fmt(m.error1 * 100)}%
                  </span>
                  <small>
                    样本 |0⟩ / |1⟩：{m.samples?.join(" / ")}；标准误 {fmt(m.standardError * 100)} 个百分点
                  </small>
                </div>
              )
            );
          })}
          <div>
            <small>启用 − 关闭</small>
            <strong>
              {finite(calc.result.metrics.fidelityGain) ? fmt(calc.result.metrics.fidelityGain * 100) : "未计算"}{" "}
              个百分点
            </strong>
            <small>是否改善仍需独立实测验证</small>
          </div>
        </div>
      )}
      <Result result={calc.result} />
      {[specId, piId].filter(Boolean).map(id => (
        <Details
          key={id}
          value={props.records.find(r => r.id === id && r.summary !== true)}
          title={id === specId ? "查看共振核准来源" : "查看 π₁₂ 标定来源"}
        />
      ))}
    </article>
  );
}
function FluxPanel(props: PanelProps) {
  const [id, setId] = useState("");
  const [biasIndex, setBiasIndex] = useState(0);
  const [freqIndex, setFreqIndex] = useState(0);
  const [purpose, setPurpose] = useState("work");
  const [channel, setChannel] = useState("");
  const [wp, setWp] = useState("");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const calc = useCalculation(props, "flux");
  const record = props.records.find(r => r.id === id && r.summary !== true);
  const nativeFlux = record?.result?.procedureId === "ro_flux_scan" ? record.result.scienceFlux : undefined;
  const input = record?.input ?? {};
  const source = (record?.result?.grid ?? record?.result?.heatmap ?? input) as ScienceInput;
  const rawBias = source.biasValues ?? source.y ?? input.biasValues;
  const rawFreq = source.frequencyHz ?? source.x ?? input.frequencyHz;
  const rawMatrix = source.amplitude ?? source.values ?? input.amplitude;
  const biases: number[] = Array.isArray(rawBias) && rawBias.every(finite) ? rawBias : [];
  const frequencies: number[] = Array.isArray(rawFreq) && rawFreq.every(finite) ? rawFreq : [];
  const matrix: (number | null)[][] =
    Array.isArray(rawMatrix) && rawMatrix.every(row => Array.isArray(row) && row.every(v => v === null || finite(v)))
      ? rawMatrix
      : [];
  const validGrid =
    biases.length > 0 &&
    frequencies.length > 0 &&
    matrix.length === biases.length &&
    matrix.every(row => row.length === frequencies.length) &&
    biases.length * frequencies.length <= 100000;
  const bi = Math.min(biasIndex, Math.max(0, biases.length - 1)),
    fi = Math.min(freqIndex, Math.max(0, frequencies.length - 1));
  const values = matrix.flat().filter(finite);
  const lo = values.reduce((a, v) => Math.min(a, v), Infinity),
    hi = values.reduce((a, v) => Math.max(a, v), -Infinity);
  const biasUnit = source.biasUnit ?? source.yUnit ?? input.biasUnit ?? "未记录";
  const signalUnit = source.signalUnit ?? source.unit ?? input.signalUnit ?? "未记录";
  const point = props.records.find(r => r.id === wp && r.summary !== true);
  const savePoint = async () => {
    if (!record || !validGrid) return;
    setBusy(true);
    setError("");
    try {
      const selectedCut = nativeFlux?.points?.filter((p: any) => p.phase === "cavity")[bi];
      if (nativeFlux && selectedCut?.analysis?.accepted !== true)
        throw new Error("所选原生截线未通过诊断，不能保存为可执行点位");
      if (!nativeFlux && !channel.trim()) throw new Error("请填写原扫描使用的磁通控制通道");
      const result = await createScienceGateway(props.gateway).save(
        "working_point",
        {
          sourceRecordId: record.id,
          purpose,
          fluxChannel: nativeFlux ? nativeFlux.route.lineId : channel.trim(),
          bias: biases[bi],
          biasUnit,
          readoutFrequencyHz: nativeFlux ? selectedCut.readoutFrequencyHz : frequencies[fi],
          selectedBiasIndex: bi,
          selectedFrequencyIndex: fi,
        },
        record.scope,
        record.reference && !nativeFlux ? { reference: record.reference } : {},
      );
      await props.refresh();
      setWp(result.id);
      props.notify("点位已保存");
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const loadData = async (save = false) => {
    setError("");
    try {
      const data = JSON.parse(draft);
      const result = await calc.run({ ...data, selectedBiasIndex: bi, purpose }, save);
      if (save && result && "id" in result) {
        setId(result.id);
        setBiasIndex(0);
        setFreqIndex(0);
      }
    } catch (e) {
      setError(`输入数据格式错误：${errorText(e)}`);
    }
  };
  return (
    <article className="science-card">
      <h3>磁通扫描与可复查的工作点</h3>
      <p>
        原生扫描显示读取腔原始 IQ 响应，未经归一化时不称为 S₂₁；点击色块查看对应偏置的原始截线。腔共振与比特 0→1
        频率分别保存。
      </p>
      <RecordSelect
        onLoad={props.loadRecord}
        records={props.records.filter(r => r.kind === "flux" || r.kind === "measurement")}
        value={id}
        onChange={v => {
          setId(v);
          setBiasIndex(0);
          setFreqIndex(0);
          setWp("");
          setError("");
        }}
        label="原始磁通扫描记录"
      />
      {validGrid ? (
        <>
          <div className="science-two-columns">
            <figure className="science-plot">
              <figcaption>
                {nativeFlux ? "原始读取腔 IQ 幅值" : "输入响应"} / {signalUnit} ·{" "}
                {sourceLabel(record?.result?.source ?? record?.result?.dataKind)}
              </figcaption>
              <svg viewBox="0 0 650 390" role="img" aria-label="S21磁通二维谱">
                <text x="14" y="22">
                  探测频率 / {plotAxis(frequencies[0], frequencies[frequencies.length - 1], "Hz").unit}
                </text>
                {biases.flatMap((bias, b) =>
                  frequencies.map((frequency, f) => {
                    const value = matrix[b]?.[f];
                    return (
                      <rect
                        key={`${b}-${f}`}
                        x={78 + (b / biases.length) * 540}
                        y={38 + ((frequencies.length - f - 1) / frequencies.length) * 290}
                        width={540 / biases.length + 0.25}
                        height={290 / frequencies.length + 0.25}
                        fill={
                          finite(value) ? `hsl(${245 - (205 * (value - lo)) / (hi - lo || 1)} 68% 52%)` : "transparent"
                        }
                        stroke={b === bi && f === fi ? "currentColor" : "none"}
                        strokeWidth={2}
                        onClick={() => {
                          setBiasIndex(b);
                          setFreqIndex(f);
                        }}
                      >
                        <title>
                          {bias} {biasUnit} · {frequency} Hz · {fmt(value)} {signalUnit}
                        </title>
                      </rect>
                    );
                  }),
                )}
                {discreteAxisIndices(frequencies.length).map(i => (
                  <text
                    key={"f" + i}
                    x="69"
                    y={42 + ((frequencies.length - i - 0.5) / frequencies.length) * 290}
                    textAnchor="end"
                  >
                    {plotAxis(frequencies[0], frequencies[frequencies.length - 1], "Hz").format(frequencies[i])}
                  </text>
                ))}
                {discreteAxisIndices(biases.length).map(i => (
                  <text key={"b" + i} x={78 + ((i + 0.5) / biases.length) * 540} y="352" textAnchor="middle">
                    {fmt(biases[i])}
                  </text>
                ))}
                <text x="350" y="380" textAnchor="middle">
                  {nativeFlux ? "偏置设定电压" : "输入偏置"} / {biasUnit}
                </text>
              </svg>
              <div className="science-legend">
                <span>
                  色阶 {fmt(lo)} → {fmt(hi)} {signalUnit}
                </span>
                <span>空白：缺测</span>
              </div>
            </figure>
            <Plot
              label={`原始截线 · 偏置 ${fmt(biases[bi])} ${biasUnit}`}
              series={[
                {
                  name: nativeFlux ? "原始读取腔 IQ 样点" : "输入响应样点",
                  x: frequencies,
                  y: matrix[bi] ?? [],
                  xUnit: "Hz",
                  yUnit: signalUnit,
                  source: record?.result?.source,
                },
              ]}
              cursor={fi}
              onPoint={setFreqIndex}
            />
          </div>
          <label className="science-slider">
            选择偏置截线
            <input
              type="range"
              aria-label="磁通截线"
              min={0}
              max={biases.length - 1}
              value={bi}
              step={1}
              onChange={e => setBiasIndex(Number(e.target.value))}
            />
          </label>
          <div className="science-metrics">
            <div>
              <small>偏置 / {biasUnit}</small>
              <strong>{fmt(biases[bi])}</strong>
            </div>
            <div>
              <small>选中探测频率 / Hz</small>
              <strong>{fmt(frequencies[fi])}</strong>
            </div>
            <div>
              <small>
                {nativeFlux ? "原始读取腔 IQ" : "输入响应"} / {signalUnit}
              </small>
              <strong>{fmt(matrix[bi]?.[fi])}</strong>
            </div>
            <div>
              <small>独立比特频率</small>
              <strong>待同偏置定频</strong>
            </div>
          </div>
          <p className="science-note">
            原生点位保存独立复测得到的腔频候选，并保留偏置设定值及其证据。设定电压策略未独立测压；离线输入点只用于查看。复杂谱线仍需复测，不从腔谱推导比特跃迁。新建采集请进入“手动测量
            → 新建实验 → 偏置扫描 / 工作点核查”。
          </p>
          <div className="science-form">
            <label className="science-field">
              <span>点位用途</span>
              <select value={purpose} onChange={e => setPurpose(e.target.value)}>
                <option value="work">工作点</option>
                <option value="idle">闲置点</option>
              </select>
            </label>
            <label className="science-field">
              <span>原扫描磁通通道</span>
              <input
                placeholder="例如 Z_Q11"
                value={nativeFlux ? nativeFlux.route.lineId : channel}
                readOnly={!!nativeFlux}
                onChange={e => setChannel(e.target.value)}
              />
            </label>
            <button
              onClick={() => {
                const row = matrix[bi];
                const valid = row.map((v, i) => ({ v, i })).filter((p): p is { v: number; i: number } => finite(p.v));
                if (valid.length) setFreqIndex(valid.reduce((a, b) => (b.v < a.v ? b : a)).i);
              }}
            >
              选择本截线最低响应
            </button>
            <button disabled={busy || !finite(matrix[bi]?.[fi])} onClick={() => void savePoint()}>
              保存选中点位
            </button>
          </div>
        </>
      ) : (
        <Empty>
          {record
            ? "该记录没有可绘制的二维样点。原始谱线保留在来源详情中。"
            : "先选择已有扫描记录；没有采集数据时不生成示例热图。"}
        </Empty>
      )}
      <PanelError value={error || calc.error} />
      <h4>闲置点 / 工作点调用</h4>
      <RecordSelect
        onLoad={props.loadRecord}
        records={props.records}
        kind="working_point"
        value={wp}
        onChange={setWp}
        label="已保存点位"
      />
      {point && (
        <>
          <div className="science-metrics">
            <div>
              <small>用途</small>
              <strong>{(point.result?.point ?? point.input).purpose === "idle" ? "闲置点" : "工作点"}</strong>
            </div>
            <div>
              <small>
                {(point.result?.point ?? point.input).fluxChannel} / {(point.result?.point ?? point.input).biasUnit}
              </small>
              <strong>{fmt((point.result?.point ?? point.input).bias)}</strong>
            </div>
            <div>
              <small>读出频率 / Hz</small>
              <strong>{fmt((point.result?.point ?? point.input).readoutFrequencyHz)}</strong>
            </div>
            <div>
              <small>比特频率 / Hz</small>
              <strong>{fmt((point.result?.point ?? point.input).driveFrequencyHz)}</strong>
            </div>
          </div>
          <div className="science-actions">
            <button
              disabled={!props.onManual}
              className="science-primary"
              onClick={() => {
                try {
                  props.onManual?.(readWorkingPoint(point, props.workflow?.resourceIds?.[0] ?? props.workflow?.target));
                } catch (e) {
                  setError(errorText(e));
                }
              }}
            >
              在手动测量中打开
            </button>
            <button
              onClick={() => {
                setId((point.result?.point ?? point.input).sourceRecordId);
                setBiasIndex(point.result?.point?.selectedBiasIndex ?? point.input.selectedBiasIndex ?? 0);
                setFreqIndex(point.result?.point?.selectedFrequencyIndex ?? point.input.selectedFrequencyIndex ?? 0);
              }}
            >
              回看原始谱线
            </button>
          </div>
          {point.result?.fluxPointEvidence?.schema === "qcal-flux-point-evidence/2" && (
            <p className="science-note">
              偏置为设定电压，未独立测压。调用时重新施加，结束后返回声明设置；不表示器件当前保持此偏置。
            </p>
          )}
          <Details value={point} title="点位与版本来源" />
        </>
      )}
      <details className="science-details">
        <summary>导入离线扫描数据进行计算</summary>
        <p>
          对象字段：biasValues、biasUnit、frequencyHz、amplitude（偏置×频率矩阵）、signalUnit。导入数据仅标为输入数据，不成为真实采集证据。
        </p>
        <textarea
          className="science-json-input"
          rows={7}
          value={draft}
          onChange={e => {
            setDraft(e.target.value);
            calc.invalidate();
          }}
          placeholder={'{"biasValues":[],"biasUnit":"V","frequencyHz":[],"amplitude":[],"signalUnit":"dB"}'}
        />
        <Actions busy={calc.busy} onPreview={() => void loadData()} onSave={() => void loadData(true)} />
        <Result result={calc.result} />
      </details>
      {record && <Details value={record} title="原始扫描与完整来源" />}
    </article>
  );
}
