import { useEffect, useRef, useState } from "react";
import type { ComponentType, ReactNode } from "react";
import type { ScienceRecord } from "../lib/scienceGateway";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import type { PlotSeries } from "../lib/scienceModels";
import type { PulsePreviewSegment } from "../lib/manualPulsePreview";
import PlanPulseTiming, { parametersFromPlan, pulseFromPlan } from "./PlanPulseTiming";
import PulseWaveform from "./PulseWaveform";
import type { PulseFigureParameters } from "./AnnotatedPulseChart";
import { finitePulseValue, pulseNumber } from "../lib/pulseWaveform";

interface PulseSamples {
  schema: string;
  recordId: string;
  workflowId?: string;
  attemptId?: string;
  stage: string;
  status?: string;
  reason?: string;
  currentEvidence: boolean;
  stages: { id: string; label: string }[];
  rows: {
    rowId: number;
    condition?: string;
    stage?: string;
    capture?: number;
    axisValue?: number;
    logicalState?: number;
  }[];
  segments: { id: string; label?: string; channel?: string }[];
  selected: { rowId: number; segmentId: string } | null;
  segment?: Record<string, any>;
  samples: null | {
    timeNs: number[];
    i: number[];
    q: number[];
    envelope?: number[];
    rfTimeNs: number[];
    rf: number[];
    basebandSampleCount: number;
    rfSampleCount: number;
    decimation: string;
    maxDisplaySamples: number;
  };
  planPreview?: { segments: PulsePreviewSegment[]; readoutStartS?: number; source: string };
  upload?: { status: string; receipts: unknown[]; deviceWaveformReadback: boolean };
  artifacts: { id: string; name: string; sha256: string; url?: string }[];
}
interface Props {
  record: ScienceRecord;
  gateway: WorkspaceGateway;
  allowAnyMeasurement?: boolean;
  showRelatedSources?: boolean;
  renderResult: (result: ScienceRecord["result"]) => ReactNode;
  Plot: ComponentType<{ series: PlotSeries[]; label: string; parameters?: PulseFigureParameters }>;
}
const methodLabel = (record: ScienceRecord) =>
  record.result?.procedureId === "sq_drag_irb"
    ? "门表征记录"
    : record.result?.procedureId === "sq_drag_half_scan"
      ? "系数扫描记录"
      : "来源记录";
const roleLabel: Record<string, string> = {
  drag: "系数扫描与复测",
  pi01: "π 脉冲标定",
  half01: "半门验证",
  readout: "独立读出标定",
  rabi_amplitude: "幅度 Rabi",
  rabi_time: "时间 Rabi",
  anharmonicity: "已测非谐性",
};
const conditionLabel: Record<string, string> = {
  diagnostic: "系数扫描",
  verification_candidate: "候选复测",
  reference: "参考",
  reference_pre: "前置参考",
  reference_post: "后置参考",
  interleaved: "交错序列",
};

type Readings = {
  amplitude?: number | null;
  frequencyHz?: number | null;
  widthNs?: number | null;
  phaseRad?: number | null;
  phaseReference?: string;
};
function ArchivedReadings({ values }: { values: Readings }) {
  const format = (v: unknown, unit: string, factor = 1) =>
    finitePulseValue(v) ? `${pulseNumber(v * factor)} ${unit}` : "未提供";
  return (
    <dl className="pw-readings">
      <div>
        <dt>幅度</dt>
        <dd>{format(values.amplitude, "a.u.")}</dd>
      </div>
      <div>
        <dt>频率</dt>
        <dd>{format(values.frequencyHz, "GHz", 1e-9)}</dd>
      </div>
      <div>
        <dt>脉宽 / 窗口</dt>
        <dd>{format(values.widthNs, "ns")}</dd>
      </div>
      <div>
        <dt>初相</dt>
        <dd>{format(values.phaseRad, "rad")}</dd>
        {values.phaseRad != null && (
          <small>
            {values.phaseReference === "native_baseband_rotation"
              ? "原生基带旋转相位"
              : (values.phaseReference ?? "参考基准未记录")}
          </small>
        )}
      </div>
    </dl>
  );
}
function ArchivedPlan({ plan }: { plan: NonNullable<PulseSamples["planPreview"]> }) {
  const [id, select] = useState("");
  const seg = plan.segments.find(s => s.id === id) ?? plan.segments[0];
  if (!seg) return null;
  const readStart = plan.readoutStartS ?? plan.segments.find(s => s.channel === "Read in")?.startS;
  return (
    <div className="mpulse">
      <h4>归档执行计划</h4>
      {readStart != null && (
        <PlanPulseTiming segments={plan.segments} origin={readStart} selected={seg} onSelect={s => select(s.id)} />
      )}
      <label>
        所选分段{" "}
        <select aria-label="归档计划分段" value={seg.id} onChange={e => select(e.target.value)}>
          {plan.segments.map(s => (
            <option key={s.id} value={s.id}>
              {s.label} · {s.id}
            </option>
          ))}
        </select>
      </label>
      <ArchivedReadings values={{ ...seg, widthNs: (seg.envelopeDurationS ?? seg.durationS) * 1e9 }} />
      {(seg.channel === "XY" || seg.channel === "Read in") && (
        <>
          <PulseWaveform
            pulse={pulseFromPlan(seg)}
            parameters={parametersFromPlan(seg, plan.segments)}
            source="按归档计划重建"
          />
          {seg.carrier && (
            <p>
              数值载波 {pulseNumber(seg.carrier.frequencyHz * 1e-6)} MHz · 包络起点相位{" "}
              {pulseNumber(seg.carrier.phaseAtEnvelopeStartRad)} rad。{seg.carrier.phaseReference}
            </p>
          )}
        </>
      )}
    </div>
  );
}

export default function ScienceAcquisitionEvidence({
  record,
  gateway,
  allowAnyMeasurement = false,
  showRelatedSources = true,
  renderResult,
  Plot,
}: Props) {
  const [related, setRelated] = useState<ScienceRecord>();
  const [samples, setSamples] = useState<PulseSamples>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  useEffect(
    () => () => {
      generation.current++;
    },
    [],
  );
  const current = related ?? record;
  const procedure = current.result?.procedureId;
  const generalMeasurement =
    allowAnyMeasurement &&
    current.kind === "measurement" &&
    current.source === "acquisition" &&
    current.result?.dataKind === "real" &&
    !!current.reference;
  const canViewPulse = generalMeasurement || ["sq_drag_half_scan", "sq_drag_irb"].includes(procedure ?? "");
  const refs = (current.result?.gateCharacterization?.sourceReferences ??
    current.dependencyProof?.rootReferences ??
    current.provenance?.scienceDependencies?.rootReferences ??
    []) as { role: string; recordId: string }[];
  const sources = showRelatedSources
    ? refs.filter(
        (ref, index) =>
          ref.recordId &&
          ref.recordId !== current.id &&
          refs.findIndex(other => other.recordId === ref.recordId) === index,
      )
    : [];
  const reset = () => {
    generation.current++;
    setSamples(undefined);
    setError("");
    setBusy(false);
  };
  const openSource = async (id: string) => {
    reset();
    const version = generation.current;
    setBusy(true);
    try {
      const next = await gateway.get<ScienceRecord>(`/science/records/${encodeURIComponent(id)}`);
      if (version === generation.current) setRelated(next);
    } catch (cause) {
      if (version === generation.current) setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      if (version === generation.current) setBusy(false);
    }
  };
  const loadSamples = async (selection: { stage?: string; rowId?: number; segmentId?: string } = {}) => {
    const version = ++generation.current;
    setBusy(true);
    setError("");
    setSamples(undefined);
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(selection)) if (value !== undefined) query.set(key, String(value));
    try {
      const bound = current.readOnlyAttempt;
      if (bound) for (const key of ["workflowId", "nodeId", "attemptId"]) query.set(key, bound[key]);
      const endpoint = bound
        ? "/science/attempt-signal-pulse"
        : `/science/records/${encodeURIComponent(current.id)}/pulse-samples`;
      const next = await gateway.get<PulseSamples>(endpoint + (query.size ? "?" + query : ""));
      if (version !== generation.current) return;
      if (next.schema !== "qcal-archived-pulse-samples/1" || next.recordId !== current.id)
        throw new Error("样点响应与所选采集记录不一致");
      if (
        generalMeasurement &&
        (next.workflowId !== current.reference?.workflowId || next.attemptId !== current.reference?.attemptId)
      )
        throw new Error("样点响应与所选任务或尝试不一致");
      setSamples(next);
    } catch (cause) {
      if (version === generation.current) setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      if (version === generation.current) setBusy(false);
    }
  };
  const data = samples?.samples;
  const segment = samples?.segment;
  const readings: Readings = segment?.parameterSummary ?? {
    frequencyHz: segment?.frequencyHz,
    phaseRad: segment?.phaseRad,
    widthNs: segment?.envelopeDurationNs,
    phaseReference: "native_baseband_rotation",
  };
  const plotParameters: PulseFigureParameters = {
    label: [samples?.selected?.segmentId, segment?.label].filter(Boolean).join(" · ") || "XY",
    channel: "XY",
    amplitude: readings.amplitude,
    frequencyHz: readings.frequencyHz,
    widthNs: readings.widthNs,
    phase: readings.phaseRad,
    phaseUnit: "rad",
  };
  const traces: PlotSeries[] = data
    ? [
        { name: "I", x: data.timeNs, y: data.i, xUnit: "ns", yUnit: "a.u.", source: "compiled" },
        { name: "Q", x: data.timeNs, y: data.q, xUnit: "ns", yUnit: "a.u.", source: "compiled" },
      ]
    : [];
  const rfSeries: PlotSeries[] = data
    ? [
        {
          name: "单路 RF",
          x: data.rfTimeNs,
          y: data.rf,
          xUnit: "ns",
          yUnit: "a.u.",
          source: "compiled",
          pointsOnly: data.rfSampleCount > data.rf.length,
        },
      ]
    : [];
  if (data) {
    const env = data.envelope ?? data.i.map((v, i) => Math.hypot(v, data.q[i]));
    if (env.length === data.timeNs.length && env.every(finitePulseValue)) {
      rfSeries.push(
        { name: "+|I+iQ|", x: data.timeNs, y: env, xUnit: "ns", yUnit: "a.u.", source: "compiled" },
        { name: "−|I+iQ|", x: data.timeNs, y: env.map(v => -v), xUnit: "ns", yUnit: "a.u.", source: "compiled" },
      );
    }
  }
  return (
    <section className="science-acquisition-evidence" aria-label="脉冲与关联采集记录">
      <h4>{related ? methodLabel(related) : "脉冲与关联记录"}</h4>
      <div className="science-actions">
        {related && (
          <button
            type="button"
            onClick={() => {
              reset();
              setRelated(undefined);
            }}
          >
            返回{methodLabel(record)}
          </button>
        )}
        {canViewPulse && (
          <button type="button" disabled={busy} onClick={() => loadSamples()}>
            查看脉冲样点
          </button>
        )}
        {sources.map(source => (
          <button key={source.recordId} type="button" disabled={busy} onClick={() => openSource(source.recordId)}>
            打开{roleLabel[source.role] ?? "来源记录"}
          </button>
        ))}
      </div>
      {related && renderResult(related.result)}
      {busy && <p role="status">正在读取归档…</p>}
      {error && (
        <p className="science-error" role="alert">
          {error}
        </p>
      )}
      {samples && (
        <>
          <div className="science-form">
            <label className="science-field">
              <span>采集阶段</span>
              <select
                aria-label="脉冲采集阶段"
                value={samples.stage}
                onChange={e => loadSamples({ stage: e.target.value })}
              >
                {samples.stages.map(stage => (
                  <option key={stage.id} value={stage.id}>
                    {stage.label}
                  </option>
                ))}
              </select>
            </label>
            {samples.rows.length > 0 && (
              <label className="science-field">
                <span>实际序列行</span>
                <select
                  aria-label="脉冲序列行"
                  value={samples.selected?.rowId}
                  onChange={e => loadSamples({ stage: samples.stage, rowId: Number(e.target.value) })}
                >
                  {samples.rows.map(row => (
                    <option key={row.rowId} value={row.rowId}>
                      行 {row.rowId} · {conditionLabel[row.condition ?? ""] ?? row.condition ?? row.stage ?? "序列"}
                      {row.axisValue === 0 && row.condition === "diagnostic" ? " · 零基线" : ""}
                      {row.capture != null ? ` · 采集 ${row.capture + 1}` : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {samples.selected && !samples.planPreview && samples.segments.some(s => s.channel === "xy") && (
              <label className="science-field">
                <span>XY 脉冲分段</span>
                <select
                  aria-label="脉冲分段"
                  value={samples.selected?.segmentId ?? ""}
                  onChange={e =>
                    loadSamples({ stage: samples.stage, rowId: samples.selected?.rowId, segmentId: e.target.value })
                  }
                >
                  {samples.segments
                    .filter(segment => segment.channel === "xy")
                    .map(segment => (
                      <option key={segment.id} value={segment.id}>
                        {segment.id} · {segment.label ?? "XY"}
                      </option>
                    ))}
                </select>
              </label>
            )}
          </div>
          {!samples.currentEvidence && <p className="science-note">历史归档 · 当前标定已变化。</p>}
          {data ? (
            <>
              <ArchivedReadings values={readings} />
              <Plot
                series={traces}
                parameters={plotParameters}
                label={`行 ${samples.selected?.rowId} / ${samples.selected?.segmentId} · 载频前 I/Q`}
              />
              <Plot series={rfSeries} parameters={plotParameters} label="单路 RF 编译样点与 I/Q 包络" />
              <p className="science-note">
                横轴从分段起点计时。包络取载频前 I/Q 模长，RF 取已编译的 DAC 样点。原档 I/Q {data.basebandSampleCount}{" "}
                点、RF {data.rfSampleCount} 点。
                {data.rfSampleCount > data.rf.length && `图中保留 ${data.rf.length} 个 RF 样点，跳点处用散点显示。`}
              </p>
            </>
          ) : (
            <p className="science-note">{samples.reason ?? "此归档未提供载频前 I/Q 样点。"}</p>
          )}
          {!data && samples.planPreview && (
            <ArchivedPlan
              key={`${samples.recordId}:${samples.stage}:${samples.selected?.rowId}`}
              plan={samples.planPreview}
            />
          )}
          <p className="science-note">
            {samples.upload?.status === "matched"
              ? "上传命令记录与该行波形哈希匹配。"
              : "未找到该行匹配的上传命令记录。"}
            未回读设备内部波形。
          </p>
          <details className="science-details">
            <summary>行、分段与 SHA 依据</summary>
            <pre>
              {JSON.stringify(
                {
                  stage: samples.stage,
                  rowId: samples.selected?.rowId,
                  segment: samples.segment,
                  upload: samples.upload,
                  artifacts: samples.artifacts.map(({ id, name, sha256 }) => ({ id, name, sha256 })),
                },
                null,
                2,
              )}
            </pre>
          </details>
          <div className="science-actions">
            {samples.artifacts.map(artifact => (
              <a key={artifact.id} href={`/api/artifacts/${encodeURIComponent(artifact.id)}`} download={artifact.name}>
                {artifact.name === "compiled_plan.json"
                  ? "编译行与分段清单"
                  : artifact.name === "uploads.jsonl"
                    ? "RF 上传命令依据"
                    : artifact.name.endsWith(".npz")
                      ? "本行 I/Q 与 RF 原档"
                      : artifact.name}
              </a>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
