import { useEffect, useMemo, useRef, useState } from "react";
import type { Attempt, ExperimentNode, Workflow } from "../types";
import { deriveBlueprintBlochEvidence } from "../lib/blueprintBlochEvidence";
import { deriveBlueprintBlochModelForAttempt, type BlueprintModelFrame } from "../lib/blueprintBlochModel";
import type { BlueprintLiveContext } from "../lib/blueprintLiveFeed";
import "./live-bloch-panel.css";

type Vector = { x: number; y: number; z: number };
interface Sphere {
  setState(patch: Record<string, unknown>): void;
  draw(): void;
  dispose(): void;
}
type Renderer = { create(canvas: HTMLCanvasElement): Sphere };
let pendingRenderer: Promise<Renderer> | undefined;
function loadRenderer(): Promise<Renderer> {
  const host = window as Window & { BlochView?: Renderer };
  if (host.BlochView) return Promise.resolve(host.BlochView);
  if (!pendingRenderer)
    pendingRenderer = new Promise<Renderer>((resolve, reject) => {
      const script = document.createElement("script");
      // The workbench iframe and the blueprint share the same local renderer.
      script.src = "/bloch-lab/ui/bloch.js?view=equator-1";
      const failed = () => {
        script.remove();
        pendingRenderer = undefined;
        reject(new Error("球面渲染器加载失败"));
      };
      script.onload = () => (host.BlochView ? resolve(host.BlochView) : failed());
      script.onerror = failed;
      document.head.appendChild(script);
    });
  return pendingRenderer;
}
function SphereCanvas({
  phase,
  trail,
  vector,
  frames,
}: {
  phase: number | null;
  trail: number[];
  vector?: Vector;
  frames?: BlueprintModelFrame[];
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const view = useRef<Sphere | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const x = vector?.x,
    y = vector?.y,
    z = vector?.z;
  const patch = useMemo(
    () => ({
      readoutOnEquator: true,
      readoutPhaseRad: phase,
      readoutHistory: trail,
      showVector: x !== undefined,
      current: x === undefined ? null : { x, y, z },
      measuredZ: null,
      tomog: null,
      trajectory: frames?.map(f => ({ x: f.x, y: f.y, z: f.z, t: f.timeNs })) ?? [],
      t: frames?.at(-1)?.timeNs ?? 0,
      sampleTrajectory: [],
      start: null,
      idealEnd: null,
    }),
    [phase, trail, x, y, z, frames],
  );
  const latest = useRef(patch);
  useEffect(() => {
    latest.current = patch;
    view.current?.setState(patch);
    view.current?.draw();
  }, [patch]);
  useEffect(() => {
    let disposed = false,
      observer: ResizeObserver | undefined;
    const resize = () => view.current?.draw();
    loadRenderer()
      .then(api => {
        if (disposed || !canvas.current) return;
        view.current = api.create(canvas.current);
        view.current.setState(latest.current);
        view.current.draw();
        if (typeof ResizeObserver === "function") {
          observer = new ResizeObserver(resize);
          observer.observe(canvas.current);
        } else window.addEventListener("resize", resize);
      })
      .catch(() => {
        if (!disposed) setFailed(true);
      });
    return () => {
      disposed = true;
      observer?.disconnect();
      window.removeEventListener("resize", resize);
      view.current?.dispose();
      view.current = null;
    };
  }, [retry]);
  return (
    <div className="bp-bloch-field">
      <canvas
        ref={canvas}
        role="img"
        aria-label={
          phase === null
            ? "布洛赫球，当前点无有效读出相位。"
            : "金点标出 I/Q 读出相位在球面赤道的位置。拖动可旋转视角。"
        }
      />
      {failed && (
        <button
          type="button"
          onClick={() => {
            setFailed(false);
            setRetry(v => v + 1);
          }}
        >
          重新加载球面
        </button>
      )}
    </div>
  );
}
const fmt = (value: number) =>
  value === 0 ? "0" : Math.abs(value) < 0.0001 ? value.toExponential(2) : Number(value.toPrecision(4)).toString();
interface Props {
  workflow: Workflow;
  node: ExperimentNode;
  live: BlueprintLiveContext;
  attempt?: Attempt;
  adapterId?: string;
  adapterProfileHash?: string;
}
export default function LiveBlochPanel({ workflow, node, live, attempt, adapterId, adapterProfileHash }: Props) {
  const evidence = useMemo(() => deriveBlueprintBlochEvidence(workflow, node, live), [workflow, node, live]);
  const { source, iq, axis, progress } = evidence;
  const trail = useMemo(() => {
    if (!source?.cursor || !source.pointSha256) return [];
    return live.buffer.points
      .filter(
        point =>
          point.operationId === source.operationId &&
          point.jobId === source.jobId &&
          point.capture === source.capture &&
          point.cursor < source.cursor! &&
          /^[0-9a-f]{64}$/i.test(point.pointSha256) &&
          Number.isFinite(point.meanI) &&
          Number.isFinite(point.meanQ) &&
          (point.meanI !== 0 || point.meanQ !== 0),
      )
      .sort((a, b) => b.cursor - a.cursor)
      .slice(0, 8)
      .reverse()
      .map(point => Math.atan2(point.meanQ, point.meanI));
  }, [live.buffer.points, source?.operationId, source?.cursor, source?.jobId, source?.capture, source?.pointSha256]);
  const model = useMemo(
    () =>
      iq && source && adapterId && adapterProfileHash
        ? deriveBlueprintBlochModelForAttempt(source, live, attempt, adapterId, adapterProfileHash)
        : undefined,
    [iq, source, live.buffer, attempt, adapterId, adapterProfileHash],
  );
  const ideal = model?.available ? model : undefined;
  const vector = ideal?.vector;
  const status = live.pinned
    ? "已锁定"
    : live.status === "terminal"
      ? "已归档"
      : live.status === "reconnecting"
        ? "重连中"
        : live.page?.terminal
          ? "载入归档"
          : iq
            ? "跟随采集"
            : "等待采集";
  const hasPhase = iq?.phaseRad != null;
  const readings = iq
    ? [
        ["I", fmt(iq.i)],
        ["Q", fmt(iq.q)],
        ["相位", iq.phaseDeg === null ? "未定义" : iq.phaseDeg.toFixed(1) + "°"],
      ]
    : [];
  return (
    <section
      className="bp-bloch-card"
      aria-label="工作流布洛赫球"
      data-testid="blueprint-live-bloch"
      data-kind={evidence.kind}
      data-live-status={live.status}
      data-operation={source?.operationId}
      data-surface-kind={hasPhase ? "iq-phase" : "none"}
      data-point-cursor={source?.cursor}
      data-point-sha={source?.pointSha256}
      data-phase={iq?.phaseRad ?? undefined}
      data-model={vector ? "ideal" : "none"}
      data-model-x={vector?.x}
      data-model-y={vector?.y}
      data-model-z={vector?.z}
    >
      <header className="bp-bloch-head">
        <h3>布洛赫球</h3>
        <span className="bp-bloch-status">{status}</span>
      </header>
      <p className="bp-bloch-node">
        {node.qubits} · {node.label || node.name}
      </p>
      <SphereCanvas phase={iq?.phaseRad ?? null} trail={trail} vector={vector} frames={ideal?.trajectory} />
      <div className="bp-bloch-key">
        {hasPhase && (
          <>
            <span className="bp-bloch-dot" />
            I/Q 读出相位（赤道映射）
          </>
        )}
        {vector && (
          <>
            <span className="bp-bloch-dot model" />
            理想脉冲态
          </>
        )}
      </div>
      {iq ? (
        <>
          <dl className="bp-bloch-readings">
            {readings.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <p className="bp-bloch-point">
            {evidence.title} · {live.scope.phase === "verify" ? "复测" : "首测"} · 点号 {source!.pointIndex}
            {axis && (
              <>
                <br />
                {axis.label} {Number(axis.value.toPrecision(9))} {axis.unit}
              </>
            )}
          </p>
        </>
      ) : (
        <p className="bp-bloch-point">
          {progress ? "已采 " + progress.completed + " / " + progress.total + " 行" : evidence.detail}
        </p>
      )}
      {iq && (
        <details className="bp-bloch-source">
          <summary>读数来源</summary>
          <p>金点按 atan2(Q, I) 定位。赤道只表示相位刻度；推算三维量子态需要独立标定和测量。</p>
          {ideal && <p>青色轨迹按该点的原生脉冲顺序计算，假设从 |0⟩ 制备、理想旋转、零失谐且无耗散。</p>}
          <p>I、Q 单位 a.u. · {source?.shots} shots</p>
          <code>
            {source?.jobId}
            <br />
            {source?.pointSha256}
          </code>
        </details>
      )}
    </section>
  );
}
