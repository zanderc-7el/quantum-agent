import { useEffect, useMemo, useRef, useState } from "react";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import PublicationChart, { numeric, type PublishedTrace } from "./PublicationChart";
import PublicationGrid from "./PublicationGrid";

export const PUBLICATIONS_QUERY = "qutipPublications";
const endpoint = "/science/qutip/publications";
const pageSize = 80;
const experiments: Record<string, string> = {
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
};
interface Curve {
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
}
interface Paper {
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
interface Catalog {
  sources: Paper[];
  counts: { sources: number; curves: number; points: number; numericSources: number };
}
interface Detail extends Curve, PublishedTrace {}
function route(value: string) {
  const url = new URL(location.href);
  url.searchParams.set(PUBLICATIONS_QUERY, value);
  history.replaceState(null, "", url);
}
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
function TraceView({ curve }: { curve: Detail }) {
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
      {curve.description && <p>{curve.description}</p>}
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
      <PublicationChart trace={curve} />
      {curve.error_definition && <p>误差棒 · {curve.error_definition}</p>}
      <section className="pub-method">
        <h5>
          {c.available ? (holdout ? "同一曲线留点验证" : repeat ? "跨次采集预测" : "论文实验与模型对照") : "仅实测"}
        </h5>
        {c.calibration_curve_id && (
          <a href={`?qutipPublications=${encodeURIComponent(c.calibration_curve_id)}#science`}>查看校准采集</a>
        )}
        {c.model && <p>{c.model}</p>}
        {c.method && <p>{c.method}</p>}
        {c.reason && <p>{c.reason}</p>}
      </section>
      <FieldDetails curve={curve} />
    </section>
  );
}
export default function PublicationComparison({ gateway }: { gateway: WorkspaceGateway }) {
  const initial = useRef(new URLSearchParams(globalThis.location?.search).get(PUBLICATIONS_QUERY) ?? "1").current;
  const [catalog, setCatalog] = useState<Catalog>();
  const [catalogError, setCatalogError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [retry, setRetry] = useState(0);
  const [readAgain, setReadAgain] = useState(0);
  const [search, setSearch] = useState("");
  const [experiment, setExperiment] = useState("");
  const [evidenceType, setEvidenceType] = useState("");
  const [paperId, setPaperId] = useState("");
  const [curveId, setCurveId] = useState(initial);
  const [detail, setDetail] = useState<Detail>();
  const [missingLink, setMissingLink] = useState(false);
  useEffect(() => {
    let live = true;
    setCatalogError("");
    gateway
      .get<Catalog>(endpoint)
      .then(v => {
        if (!live) return;
        setCatalog(v);
        const source = v.sources.find(s => s.curves.some(k => k.id === initial) || "source-" + s.id === initial);
        if (source) setPaperId(source.id);
        else if (initial !== "1") setMissingLink(true);
      })
      .catch(err => {
        if (live) setCatalogError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      live = false;
    };
  }, [gateway, retry, initial]);
  const q = search.trim().toLocaleLowerCase();
  const papers = useMemo(
    () =>
      (catalog?.sources ?? []).flatMap(s => {
        const paperMatches =
          !q || [s.title, nameOf(s), s.year, s.description].join(" ").toLocaleLowerCase().includes(q);
        const curves = s.curves.filter(
          k =>
            (!evidenceType || evidenceType === k.comparisonType) &&
            (!experiment || k.experiment === experiment) &&
            (paperMatches ||
              [k.label, k.id, k.experiment, experiments[k.experiment]].join(" ").toLocaleLowerCase().includes(q)),
        );
        const reference =
          !s.curves.length && !experiment && (!evidenceType || evidenceType === "reference") && paperMatches;
        return curves.length || reference ? [{ ...s, curves }] : [];
      }),
    [catalog, evidenceType, experiment, q],
  );
  const paper = papers.find(s => s.id === paperId) ?? papers.find(s => s.curves.length > 0) ?? papers[0];
  const curves = paper?.curves ?? [];
  const index = Math.max(
    0,
    curves.findIndex(k => k.id === curveId),
  );
  const curve = curves[index];
  const activePage = Math.floor(index / pageSize);
  const pages = Math.ceil(curves.length / pageSize);
  const id = curve?.id;
  const types = Array.from(new Set(catalog?.sources.flatMap(s => s.curves.map(k => k.experiment)) ?? [])).sort();
  useEffect(() => {
    if (catalog && !missingLink) route(id ?? (paper ? "source-" + paper.id : "1"));
  }, [catalog, id, paper?.id, missingLink, experiment, evidenceType, search]);
  useEffect(() => {
    let live = true;
    setDetail(undefined);
    setDetailError("");
    if (id)
      gateway
        .get<Detail>(endpoint + "/curves/" + encodeURIComponent(id))
        .then(v => {
          if (live) setDetail(v);
        })
        .catch(err => {
          if (live) setDetailError(err instanceof Error ? err.message : String(err));
        });
    return () => {
      live = false;
    };
  }, [id, gateway, readAgain]);
  const choosePaper = (id: string) => {
    setPaperId(id);
    const s = papers.find(p => p.id === id);
    const k = s?.curves[0];
    setCurveId(k?.id ?? "");
    route(k?.id ?? "source-" + id);
    setMissingLink(false);
  };
  const chooseCurve = (id: string) => {
    if (!paper || !id) return;
    setCurveId(id);
    setPaperId(paper.id);
    route(id);
    setMissingLink(false);
  };
  const clearLink = () => {
    setMissingLink(false);
    route("1");
  };
  return (
    <article className="science-card qutip-comparison pub-workbench">
      <header className="science-card-title">
        <h3>论文实验与仿真对照</h3>
        {catalog && (
          <span>
            {catalog.counts.sources} 项来源 · {catalog.counts.curves.toLocaleString()} 条实测曲线 ·{" "}
            {catalog.counts.points.toLocaleString()} 个实测点
          </span>
        )}
      </header>
      {catalogError && (
        <p className="science-error" role="alert">
          {catalogError} <button onClick={() => setRetry(r => r + 1)}>重新加载目录</button>
        </p>
      )}
      {!catalog && !catalogError && <p role="status">正在读取论文目录…</p>}
      {catalog && (
        <>
          <div className="pub-filters">
            <label className="science-field">
              <span>检索</span>
              <input
                type="search"
                placeholder="论文、作者或曲线"
                value={search}
                onChange={e => {
                  setSearch(e.target.value);
                  clearLink();
                }}
              />
            </label>
            <label className="science-field">
              <span>实验类型</span>
              <select
                value={experiment}
                onChange={e => {
                  setExperiment(e.target.value);
                  clearLink();
                }}
              >
                <option value="">全部实验</option>
                {types.map(t => (
                  <option key={t} value={t}>
                    {experiments[t] ?? t}
                  </option>
                ))}
              </select>
            </label>
            <label className="science-field">
              <span>对照来源</span>
              <select
                value={evidenceType}
                onChange={e => {
                  setEvidenceType(e.target.value);
                  clearLink();
                }}
              >
                <option value="">全部来源</option>
                <option value="published">作者实测与模拟</option>
                <option value="repeat">跨次采集预测</option>
                <option value="model">可尝试模型重建</option>
                <option value="measurement">仅实测数据</option>
                <option value="reference">仅文献索引</option>
              </select>
            </label>
          </div>
          {missingLink && <p role="status">链接中的论文曲线未收录。可从下方目录重新选择。</p>}
          {!paper ? (
            <p role="status">没有符合条件的论文或曲线。</p>
          ) : (
            <>
              <div className={pages > 1 ? "pub-picks pub-paginated" : "pub-picks"}>
                <label className="science-field">
                  <span>论文来源</span>
                  <select value={paper.id} onChange={e => choosePaper(e.target.value)}>
                    {papers.map(s => (
                      <option key={s.id} value={s.id}>
                        {s.year} · {s.title} ({s.curves.length})
                      </option>
                    ))}
                  </select>
                </label>
                {pages > 1 && (
                  <label className="science-field">
                    <span>曲线范围</span>
                    <select
                      value={activePage}
                      onChange={e => chooseCurve(curves[Number(e.target.value) * pageSize].id)}
                    >
                      {Array.from({ length: pages }, (_, i) => (
                        <option key={i} value={i}>
                          {i * pageSize + 1}–{Math.min((i + 1) * pageSize, curves.length)} / {curves.length}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {!!curve && (
                  <label className="science-field">
                    <span>实验曲线</span>
                    <select value={curve.id} onChange={e => chooseCurve(e.target.value)}>
                      {curves.slice(activePage * pageSize, (activePage + 1) * pageSize).map(k => (
                        <option key={k.id} value={k.id}>
                          {k.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
              <header className="pub-paper">
                <h4>{paper.title}</h4>
                <p>
                  {nameOf(paper)} · {paper.year}
                </p>
                <div className="pub-links">
                  <SourceLink href={paper.paper_url}>论文</SourceLink>
                  <SourceLink href={paper.data_url}>原始数据</SourceLink>
                  <small>
                    {paper.license_url ? (
                      <SourceLink href={paper.license_url}>{paper.license}</SourceLink>
                    ) : (
                      paper.license
                    )}
                  </small>
                </div>
                {paper.description && <p>{paper.description}</p>}
              </header>
              {!curve && <p>仅收录来源，暂无可绘制的实测曲线。</p>}
              <PublicationGrid
                gateway={gateway}
                gridId={detail?.id === id ? detail?.grid_id : undefined}
                curveId={id}
                onSelect={next => {
                  if (!curves.some(k => k.id === next)) {
                    setSearch("");
                    setExperiment("");
                    setEvidenceType("");
                  }
                  chooseCurve(next);
                }}
              />
              {id && !detailError && detail?.id !== id && <p role="status">正在读取实测曲线…</p>}
              {detailError && (
                <p className="science-error" role="alert">
                  {detailError} <button onClick={() => setReadAgain(r => r + 1)}>重新加载曲线</button>
                </p>
              )}
              {detail && detail.id === id && <TraceView key={detail.id} curve={detail} />}
            </>
          )}
        </>
      )}
    </article>
  );
}
