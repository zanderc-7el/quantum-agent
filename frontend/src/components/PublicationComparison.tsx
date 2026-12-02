import { useEffect, useMemo, useState } from "react";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import PublicationChart, { numeric, supportsOverlay, type OverlayTrace, type PublishedTrace } from "./PublicationChart";
import PublicationGrid from "./PublicationGrid";
import PublicationCalculation from "./PublicationCalculation";

export const PUBLICATIONS_QUERY = "qutipPublications";
const endpoint = "/science/qutip/publications";
export const experiments: Record<string, string> = {
  t1: "能量弛豫 T₁",
  ramsey: "Ramsey",
  echo: "自旋回波",
  rabi_time: "时间域 Rabi",
  rabi_amplitude: "幅度 Rabi",
  rb: "随机基准测试",
  exchange: "交换振荡",
  spectroscopy: "能谱",
  readout: "读出",
  cz: "CZ 门",
  other: "其他实验",
  bell_fidelity: "Bell 态保真度",
  population: "量子态布居",
  allxy: "AllXY",
  conditional_phase: "条件相位",
  logical_error: "逻辑错误率",
  conditional_ramsey: "条件 Ramsey",
  resonator_spectroscopy: "腔谱",
};
export interface Curve {
  id: string;
  label: string;
  experiment: string;
  x_unit: string;
  y_unit: string;
  x_label?: string;
  y_label?: string;
  figure?: string;
  description?: string;
  file?: string;
  source_file?: string;
  source_path?: string;
  provenance?: string | Record<string, unknown>;
  raw_url?: string;
  comparisonType?: "published" | "repeat" | "model" | "measurement";
  error_definition?: string;
  grid_id?: string;
  observableKey?: string | null;
  hasLocalModel?: boolean;
  hasAuthorModel?: boolean;
}
export interface Paper {
  id: string;
  title: string;
  authors: string | string[];
  year: number | string;
  license: string;
  paper_url: string;
  data_url: string;
  description: string;
  curves: Curve[];
  license_url?: string;
}
export interface PublicationCatalog {
  sources: Paper[];
  counts: { sources: number; curves: number; points: number; numericSources: number };
}
export interface PublicationDetail extends Curve, PublishedTrace {
  localModelIssue?: string;
  calculation?: {
    available: boolean;
    reason?: string;
    exampleId?: string;
    device?: {
      label?: string;
      note?: string;
      scope?: "same_method" | "reference_only" | "archive_missing";
      procedureId?: string | null;
      sources?: { id: string; stage: string; procedureId: string }[];
    };
  };
  calculationSummary?: {
    evolution?: {
      x: number[];
      xLabel: string;
      xUnit: string;
      series: { label: string; y: number[] }[];
      fullPointCount: number;
      sampled: boolean;
    };
  };
}
type Detail = PublicationDetail;
const nameOf = (p: Paper) => (Array.isArray(p.authors) ? p.authors.join(", ") : p.authors);
function SourceLink({ href, children }: { href?: string; children: string }) {
  return href && /^https?:\/\//i.test(href) ? (
    <a href={href} target="_blank" rel="noreferrer">
      {children} ↗
    </a>
  ) : null;
}
const knownProvenance: Record<string, string> = {
  file: "原始文件",
  source_file: "原始文件",
  source_path: "归档路径",
  raw_file: "原始文件",
  sheet: "工作表",
  figure: "论文图号",
  trace: "数据序列",
  columns: "数据列",
  selection: "取样范围",
  reduction: "数据处理",
  observable: "观测量",
  conditions: "实验条件",
  acquisition: "采集",
  sha256: "文件 SHA-256",
  file_md5: "文件 MD5",
  raw_sha256: "原始文件 SHA-256",
  note: "说明",
};
const describe = (value: unknown): string =>
  ["number", "string", "boolean"].includes(typeof value)
    ? String(value)
    : Array.isArray(value) && value.every(item => ["string", "number"].includes(typeof item))
      ? value.join("、")
      : "";
function FieldDetails({ curve }: { curve: Detail }) {
  const entries = Object.entries(curve).filter(([k]) => k in knownProvenance);
  if (typeof curve.provenance === "object" && curve.provenance) entries.push(...Object.entries(curve.provenance));
  const unique = new Map(
    entries.flatMap(([k, v]) => (describe(v) ? [[knownProvenance[k] ?? k, describe(v)] as const] : [])),
  );
  const note = typeof curve.provenance === "string" ? curve.provenance : "";
  if (!note && !unique.size && !curve.raw_url) return null;
  return (
    <details className="pub-provenance">
      <summary>采集与数据处理</summary>
      {note && <p>{note}</p>}
      <SourceLink href={curve.raw_url}>本曲线的数据文件</SourceLink>
      <dl>
        {Array.from(unique, ([key, v]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
function TraceView({
  curve,
  overlays,
  process,
}: {
  curve: Detail;
  overlays: OverlayTrace[];
  process: React.ReactNode;
}) {
  const c = curve.comparison;
  const holdout = c.role?.filter(r => r === "holdout").length ?? 0;
  const repeat = c.role?.includes("repeat");
  const comparable = c.residual?.filter(v => Number.isFinite(v)).length ?? 0;
  const metrics = c.metrics ?? {};
  const metricValues: Array<[string, unknown, string]> = [
    [holdout ? "留出 RMSE" : repeat ? "复测 RMSE" : "RMSE", metrics.rmse, curve.y_unit],
    [holdout ? "留出平均偏差" : repeat ? "复测平均偏差" : "平均偏差", metrics.meanBias, curve.y_unit],
  ];
  return (
    <section className="pub-evidence" aria-label="曲线证据">
      <h4>{curve.label}</h4>
      <div className="pub-comparison-body">
        <PublicationChart trace={curve} overlays={overlays} />
        {process}
      </div>
      <dl className="pub-metrics">
        <div>
          <dt>实测样点</dt>
          <dd>{curve.x.length.toLocaleString()}</dd>
        </div>
        {c.available && (
          <div>
            <dt>可对照样点</dt>
            <dd>{comparable.toLocaleString()}</dd>
          </div>
        )}
        {holdout > 0 && (
          <div>
            <dt>留出样点</dt>
            <dd>{holdout.toLocaleString()}</dd>
          </div>
        )}
        {metricValues.map(
          ([label, val, unit]) =>
            typeof val === "number" &&
            Number.isFinite(val) && (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {numeric(val)} {unit !== "1" && <small>{unit}</small>}
                </dd>
              </div>
            ),
        )}
      </dl>
      {curve.description && <p>{curve.description}</p>}
      {curve.error_definition && <p>误差棒 · {curve.error_definition}</p>}
      {c.available && (
        <section className="pub-method">
          <h5>{c.available ? (holdout ? "留出点验证" : repeat ? "跨次采集预测" : "模型对照") : "仅实测"}</h5>
          {c.calibration_curve_id && (
            <a href={`?qutipPublications=${encodeURIComponent(c.calibration_curve_id)}#science`}>查看校准采集</a>
          )}
          {c.model && <p>{c.model}</p>}
          {c.method && <p>{c.method}</p>}
          {c.reason && <p>{c.reason}</p>}
          {curve.localModelIssue && <p>{curve.localModelIssue}</p>}
        </section>
      )}
      <FieldDetails curve={curve} />
    </section>
  );
}
interface ComparisonProps {
  gateway: WorkspaceGateway;
  catalog: PublicationCatalog;
  paper: Paper;
  curve?: Curve;
  onSelect: (id: string) => void;
  nativeSimulation?: NativeSimulation;
}
export interface NativeSimulation {
  procedureId: string;
  target: string;
  run: () => void;
  busy: boolean;
  error: string;
}

export default function PublicationComparison({
  gateway,
  catalog,
  paper,
  curve,
  onSelect,
  nativeSimulation,
}: ComparisonProps) {
  const [detail, setDetail] = useState<Detail>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const id = curve?.id;
  useEffect(() => {
    let live = true;
    setError("");
    setDetail(undefined);
    if (id)
      gateway
        .get<Detail>(endpoint + "/curves/" + encodeURIComponent(id))
        .then(result => {
          if (live) setDetail(result);
        })
        .catch(err => {
          if (live) setError(err instanceof Error ? err.message : String(err));
        });
    return () => {
      live = false;
    };
  }, [id, gateway, attempt]);

  const selected = detail?.id === id ? detail : undefined;
  return (
    <>
      {id && !selected && !error && <p role="status">正在读取实测曲线…</p>}
      {error && (
        <p className="science-error" role="alert">
          {error} <button onClick={() => setAttempt(v => v + 1)}>重新加载曲线</button>
        </p>
      )}
      {selected && (
        <MeasuredComparison
          key={selected.id}
          gateway={gateway}
          catalog={catalog}
          paper={paper}
          curve={selected}
          onSelect={onSelect}
          nativeSimulation={nativeSimulation}
        />
      )}
      {!curve && <p>此来源暂无可绘制的实测曲线。</p>}
      <PublicationGrid gateway={gateway} gridId={selected?.grid_id} curveId={id} onSelect={onSelect} />
      <details className="pub-paper">
        <summary>
          数据来源 · {nameOf(paper)} · {paper.year}
        </summary>
        <h4>{paper.title}</h4>
        {paper.description && <p>{paper.description}</p>}
        <div className="pub-links">
          <SourceLink href={paper.paper_url}>论文</SourceLink>
          <SourceLink href={paper.data_url}>原始数据</SourceLink>
          <small>
            {paper.license_url ? <SourceLink href={paper.license_url}>{paper.license}</SourceLink> : paper.license}
          </small>
        </div>
      </details>
    </>
  );
}

function MeasuredComparison({
  gateway,
  catalog,
  paper,
  curve,
  onSelect,
  nativeSimulation,
}: Omit<ComparisonProps, "curve"> & { curve: Detail }) {
  const [computed, setComputed] = useState<Detail>();
  // Only a receipt for an explicit simulation in this view can supply model data.
  const measurements = useMemo<Detail>(
    () => ({
      ...curve,
      comparison: { available: false, simulation: [], residual: [], role: [] },
      authorComparison: undefined,
    }),
    [curve],
  );
  const [archives, setArchives] = useState<Curve[]>([]);
  const [archiveError, setArchiveError] = useState("");
  const [archiveAttempt, setArchiveAttempt] = useState(0);
  const [overlayId, setOverlayId] = useState("");
  const [overlayPage, setOverlayPage] = useState(0);
  const [overlay, setOverlay] = useState<OverlayTrace>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  // A shared observable key identifies a calibrated quantity across datasets.
  useEffect(() => {
    if (!curve.observableKey) return;
    let live = true;
    setArchiveError("");
    gateway
      .get<{ items: Curve[] }>("/science/qutip/overlays")
      .then(result => {
        if (live) setArchives(result.items);
      })
      .catch(err => {
        if (live) setArchiveError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      live = false;
    };
  }, [gateway, curve.observableKey, archiveAttempt]);
  const candidates = useMemo(() => {
    const data = catalog.sources.flatMap(s =>
      s.curves
        .filter(
          k =>
            k.id !== curve.id &&
            supportsOverlay(curve, k) &&
            (s.id === paper.id || (!!curve.observableKey && curve.observableKey === k.observableKey)),
        )
        .map(k => ({
          id: k.id,
          label: s.id === paper.id ? k.label : k.label + " · " + s.year + " " + nameOf(s),
          archive: false,
        })),
    );
    return [
      ...data,
      ...archives
        .filter(k => !!curve.observableKey && curve.observableKey === k.observableKey && supportsOverlay(curve, k))
        .map(k => ({ id: k.id, label: k.label, archive: true })),
    ];
  }, [archives, catalog, curve, paper.id]);
  const candidate = candidates.find(k => k.id === overlayId);
  useEffect(() => {
    let live = true;
    setOverlay(undefined);
    setError("");
    if (candidate) {
      const prefix = candidate.archive ? "/science/qutip/overlays/" : endpoint + "/curves/";
      gateway
        .get<OverlayTrace>(prefix + encodeURIComponent(candidate.id))
        .then(result => {
          if (live) setOverlay(result);
        })
        .catch(err => {
          if (live) setError(err instanceof Error ? err.message : String(err));
        });
    }
    return () => {
      live = false;
    };
  }, [gateway, candidate?.id, candidate?.archive, attempt]);
  const size = 80;
  return (
    <>
      {candidates.length > 0 && (
        <div className="comparison-overlay-picks">
          {candidates.length > size && (
            <label className="science-field">
              <span>叠加范围</span>
              <select
                aria-label="叠加范围"
                value={overlayPage}
                onChange={e => {
                  setOverlayPage(Number(e.target.value));
                  setOverlayId("");
                }}
              >
                {Array.from({ length: Math.ceil(candidates.length / size) }, (_, i) => (
                  <option key={i} value={i}>
                    {i * size + 1}–{Math.min((i + 1) * size, candidates.length)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="science-field">
            <span>叠加实测</span>
            <select aria-label="叠加实测" value={overlayId} onChange={e => setOverlayId(e.target.value)}>
              <option value="">无</option>
              {candidates.slice(overlayPage * size, (overlayPage + 1) * size).map(k => (
                <option key={k.id} value={k.id}>
                  {k.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {archiveError && (
        <details>
          <summary>归档叠加数据未载入</summary>
          {archiveError} <button onClick={() => setArchiveAttempt(v => v + 1)}>重试</button>
        </details>
      )}
      {error && (
        <p role="alert" className="science-error">
          {error} <button onClick={() => setAttempt(v => v + 1)}>重试叠加</button>
        </p>
      )}
      {overlayId && !error && overlay?.id !== overlayId && <p role="status">正在载入叠加曲线…</p>}
      <TraceView
        curve={computed ?? measurements}
        overlays={overlay && overlay.id === overlayId ? [overlay] : []}
        process={
          <PublicationCalculation
            curve={curve}
            catalog={catalog}
            gateway={gateway}
            onResult={setComputed}
            onSelect={onSelect}
            nativeSimulation={nativeSimulation}
          />
        }
      />
    </>
  );
}
