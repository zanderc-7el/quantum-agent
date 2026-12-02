import { useCallback, useEffect, useRef, useState } from "react";
import { operationId, type WorkspaceGateway } from "../lib/workspaceGateway";
import type { NativeSimulation, PublicationCatalog, PublicationDetail } from "./PublicationComparison";
import { plotAxis } from "../lib/sciencePlotAxis";
import "./publication-calculation.css";

type RunState = "queued" | "running" | "completed" | "failed";
interface Stage {
  key: string;
  label: string;
  status: Exclude<RunState, "queued">;
  startedAt: string;
  finishedAt?: string;
  elapsedMs?: number;
  evidence: Record<string, string | number | (string | number)[]>;
}
interface Run {
  id: string;
  curveId: string;
  status: RunState;
  createdAt: string;
  startedAt?: string;
  finishedAt?: string;
  elapsedMs?: number;
  steps: Stage[];
  result?: PublicationDetail;
  error?: string;
}
const labels = { queued: "排队中", running: "运算中", completed: "已完成", failed: "失败" };
const endpoint = "/science/qutip/publications";
const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
function duration(ms?: number) {
  if (ms == null || !Number.isFinite(ms)) return "";
  if (ms < 1 && ms > 0) return "<1 ms";
  return ms < 1000 ? Math.round(ms) + " ms" : Number((ms / 1000).toFixed(2)) + " s";
}
function stamp(raw?: string, date = false) {
  if (!raw) return "";
  const t = new Date(raw);
  if (!Number.isFinite(+t)) return "";
  return t.toLocaleTimeString("zh-CN", {
    ...(date ? ({ month: "2-digit", day: "2-digit" } as const) : {}),
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
    ...(!date ? ({ fractionalSecondDigits: 3 } as const) : {}),
  });
}

function StageRow({ step, index }: { step: Stage; index: number }) {
  return (
    <li data-step={step.key} data-status={step.status}>
      <details>
        <summary>
          <span className="calc-step-index">{index + 1}</span>
          <span>{step.label}</span>
          <small>
            {step.status === "completed" ? duration(step.elapsedMs) || labels.completed : labels[step.status]}
          </small>
        </summary>
        <div className="calc-step-details">
          <p>
            <time dateTime={step.startedAt}>{stamp(step.startedAt)}</time>
            {step.finishedAt && (
              <>
                {" "}
                – <time dateTime={step.finishedAt}>{stamp(step.finishedAt)}</time>
              </>
            )}
          </p>
          <dl>
            {Object.entries(step.evidence ?? {}).map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{Array.isArray(value) ? value.join("、") : value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </details>
    </li>
  );
}

function Evolution({
  value,
}: {
  value: NonNullable<NonNullable<PublicationDetail["calculationSummary"]>["evolution"]>;
}) {
  const traces = value.series.filter(s => s.y.length === value.x.length && s.y.some(Number.isFinite));
  const points = value.x.filter(Number.isFinite);
  if (points.length < 2 || !traces.length) return null;
  const xmin = Math.min(...points),
    xmax = Math.max(...points);
  const values = traces.flatMap(s => s.y.filter(Number.isFinite));
  const ymin = Math.min(...values),
    ymax = Math.max(...values);
  const space = ymax === ymin ? Math.max(0.02, Math.abs(ymin) * 0.02) : (ymax - ymin) * 0.08;
  const low = ymin - space,
    high = ymax + space;
  const xAxis = plotAxis(xmin, xmax, value.xUnit);
  const px = (v: number) => 55 + (220 * (v - xmin)) / (xmax - xmin || 1);
  const py = (v: number) => 107 - (82 * (v - low)) / (high - low);
  const colors = ["var(--pub-model)", "var(--pub-ink)", "var(--pub-hold)"];
  return (
    <details className="calc-evolution">
      <summary>求解器输出 · 量子态期望值</summary>
      <figure>
        <svg viewBox="0 0 300 156" role="img" aria-label="QuTiP 求解器的期望值演化">
          {[0, 0.5, 1].map(t => (
            <g key={t}>
              <line x1={55} x2={275} y1={107 - 82 * t} y2={107 - 82 * t} className="science-grid" />
              <text x={49} y={110 - 82 * t} textAnchor="end">
                {Number((low + (high - low) * t).toPrecision(3))}
              </text>
              <text x={55 + 220 * t} y={123} textAnchor="middle">
                {xAxis.format(xmin + (xmax - xmin) * t)}
              </text>
            </g>
          ))}
          <text x={165} y={147} textAnchor="middle">
            {value.xLabel}
            {xAxis.unit && " / " + xAxis.unit}
          </text>
          {traces.map((trace, i) => {
            let pen = false;
            const path = trace.y
              .map((y, j) => {
                if (!Number.isFinite(y) || !Number.isFinite(value.x[j])) {
                  pen = false;
                  return "";
                }
                const command = pen ? "L" : "M";
                pen = true;
                return command + px(value.x[j]) + "," + py(y);
              })
              .join(" ");
            return (
              <path key={trace.label} d={path} fill="none" stroke={colors[i % colors.length]} strokeWidth={2}>
                <title>{trace.label}</title>
              </path>
            );
          })}
        </svg>
        <figcaption>
          {traces.map((s, i) => (
            <span key={s.label}>
              <i style={{ background: colors[i % colors.length] }} />
              {s.label}
            </span>
          ))}
          {value.sampled && (
            <small>
              显示 {value.x.length} / {value.fullPointCount} 个求解点
            </small>
          )}
        </figcaption>
      </figure>
    </details>
  );
}

export default function PublicationCalculation({
  curve,
  catalog,
  gateway,
  onSelect,
  onResult,
  nativeSimulation,
}: {
  curve: PublicationDetail;
  catalog: PublicationCatalog;
  gateway: WorkspaceGateway;
  onSelect: (id: string) => void;
  onResult: (detail: PublicationDetail | undefined) => void;
  nativeSimulation?: NativeSimulation;
}) {
  const [run, setRun] = useState<Run>();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [reconnect, setReconnect] = useState(0);
  const mounted = useRef(false);
  const sending = useRef(false);
  const requestId = useRef("");
  const capability = curve.calculation;
  const device = capability?.device;
  const canUseNative =
    nativeSimulation &&
    device?.procedureId === nativeSimulation.procedureId &&
    ["measure", "verify"].every(stage =>
      device.sources?.some(s => s.stage === stage && s.procedureId === device.procedureId),
    );
  const url = endpoint + "/curves/" + encodeURIComponent(curve.id) + "/calculations";
  const exampleId = capability?.exampleId;
  const example = exampleId && catalog.sources.flatMap(p => p.curves).find(c => c.id === exampleId);
  const accept = useCallback(
    (response: Run) => {
      if (response.curveId !== curve.id || (response.result && response.result.id !== curve.id)) {
        throw new Error("运算记录与当前曲线不匹配");
      }
      if (response.status === "completed" && !response.result) throw new Error("运算回执缺少结果曲线");
      setRun(response);
      if (response.status === "completed" && response.result) onResult(response.result);
    },
    [curve.id, onResult],
  );
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const active = run?.status === "queued" || run?.status === "running";
  const runId = run?.id;
  useEffect(() => {
    if (!active || !runId) return;
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const response = await gateway.get<Run>(endpoint + "/calculations/" + encodeURIComponent(runId));
        if (!current) return;
        if (response.id !== runId) throw new Error("收到其他运算的回执，请刷新本次进度");
        accept(response);
        if (response.status === "queued" || response.status === "running") timer = setTimeout(poll, 250);
      } catch (e) {
        if (current) setError(errorText(e));
      }
    };
    void poll();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [active, runId, reconnect, gateway, accept]);

  const start = async () => {
    if (sending.current || active || !capability?.available) return;
    sending.current = true;
    setSubmitting(true);
    setError("");
    setRun(undefined);
    onResult(undefined);
    requestId.current ||= operationId();
    try {
      const receipt = await gateway.write<Run>(url, { operationId: requestId.current });
      if (mounted.current) {
        accept(receipt);
        requestId.current = "";
      }
    } catch (e) {
      if (mounted.current) setError(errorText(e));
    } finally {
      sending.current = false;
      if (mounted.current) setSubmitting(false);
    }
  };
  const available = capability?.available === true;
  return (
    <section
      className="publication-calculation"
      aria-label="QuTiP 运算过程"
      data-run-id={runId ?? ""}
      data-run-status={run?.status ?? (submitting ? "submitting" : available ? "idle" : "unavailable")}
    >
      <header>
        <h4>QuTiP 运算过程</h4>
        {run && <span role="status">{labels[run.status]}</span>}
      </header>
      {device?.procedureId && <p className="calc-device">对应设备实验 · {device.label}</p>}
      {device?.note && device.note !== capability?.reason && <p className="calc-plan">{device.note}</p>}
      {available ? (
        <>
          <p className="calc-input">
            {curve.x.length} 个实测点 · {curve.x_label} {curve.x_unit === "1" ? "" : curve.x_unit}
            {" → "}
            {curve.y_label} {curve.y_unit === "1" ? "" : curve.y_unit}
          </p>
          <button type="button" className="calc-run-button" disabled={submitting || active || nativeSimulation?.busy} onClick={start}>
            {submitting ? "正在提交…" : active ? labels[run.status] : run ? "重新模拟" : "模拟"}
          </button>
        </>
      ) : (
        <>
          <p>{capability?.reason ?? "这组数据尚未登记可运行的 QuTiP 模型。"}</p>
          {!canUseNative && example && (
            <button type="button" onClick={() => onSelect(example.id)}>
              打开可运行示例 · {example.label}
            </button>
          )}
        </>
      )}
      {nativeSimulation && canUseNative && (
        <>
          <p className="calc-plan">设备对照使用{nativeSimulation.target}的首测和独立复测。</p>
          <button type="button" disabled={nativeSimulation.busy || submitting || active} onClick={nativeSimulation.run}>
            {nativeSimulation.busy ? "正在提交…" : "用" + nativeSimulation.target + " 模拟"}
          </button>
          {nativeSimulation.error && <p className="science-error" role="alert">{nativeSimulation.error}</p>}
        </>
      )}
      {run && (
        <>
          <p className="calc-timing">
            <time dateTime={run.startedAt ?? run.createdAt}>{stamp(run.startedAt ?? run.createdAt, true)}</time>
            {run.elapsedMs != null && <> · {duration(run.elapsedMs)}</>}
          </p>
          {!!run.steps.length && (
            <ol className="calc-steps" key={run.id}>
              {run.steps.map((step, i) => (
                <StageRow key={step.key} step={step} index={i} />
              ))}
            </ol>
          )}
          {run.status === "completed" && run.result?.calculationSummary?.evolution && (
            <Evolution value={run.result.calculationSummary.evolution} />
          )}
          {run.status === "failed" && (
            <p role="alert" className="science-error">
              {run.error || "本次运算失败"}
            </p>
          )}
        </>
      )}
      {error && (
        <p role="alert" className="science-error">
          {error}{" "}
          {active && (
            <button
              type="button"
              onClick={() => {
                setError("");
                setReconnect(n => n + 1);
              }}
            >
              刷新本次进度
            </button>
          )}
        </p>
      )}
    </section>
  );
}
