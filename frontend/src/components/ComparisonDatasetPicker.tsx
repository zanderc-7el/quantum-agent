import { useMemo } from "react";
import { experiments, type Curve, type Paper, type PublicationCatalog } from "./PublicationComparison";

const aliases: Record<string, string> = {
  ro_s21: "resonator_spectroscopy",
  ro_resonator_survey: "resonator_spectroscopy",
};
export const experimentKey = (method: string) => aliases[method] ?? method.replace(/^(sq_|pair_)/, "");
export function initialPublication(data: PublicationCatalog) {
  const curves = data.sources.flatMap(p => p.curves);
  return (
    curves.find(c => c.id === "arnold-converted-ramsey-mean") ??
    curves.find(c => c.hasLocalModel && c.hasAuthorModel) ??
    curves.find(c => c.hasLocalModel) ??
    curves[0]
  );
}
export function selectPublication(data: PublicationCatalog | undefined, token: string) {
  if (!data || !token) return undefined;
  const id = token === "1" ? initialPublication(data)?.id : token;
  for (const paper of data.sources) {
    const curve = id === "source-" + paper.id ? paper.curves[0] : paper.curves.find(c => c.id === id);
    if (curve || id === "source-" + paper.id) return { paper, curve };
  }
  return undefined;
}

interface Option {
  id: string;
  label: string;
}
interface Props {
  methods: Option[];
  archivedExperiments: Set<string>;
  catalog?: PublicationCatalog;
  publication?: { paper: Paper; curve?: Curve };
  nativeMethod: string;
  nativeDatasets: Option[];
  datasetValue: string;
  disabled: boolean;
  onExperiment: (key: string, method: string | undefined) => void;
  onDataset: (id: string, method: string | undefined) => void;
  onCurve: (id: string) => void;
}
const pageSize = 80;
export default function ComparisonDatasetPicker({
  methods,
  archivedExperiments,
  catalog,
  publication,
  nativeMethod,
  nativeDatasets,
  datasetValue,
  disabled,
  onExperiment,
  onDataset,
  onCurve,
}: Props) {
  const experiment = publication ? (publication.curve?.experiment ?? "reference") : experimentKey(nativeMethod);
  const groups = useMemo(() => {
    const options = new Map<string, { value: string; label: string; method?: string }>();
    for (const method of methods) {
      const key = experimentKey(method.id);
      if (!options.has(key)) options.set(key, { value: method.id, label: method.label, method: method.id });
    }
    for (const paper of catalog?.sources ?? []) {
      for (const curve of paper.curves) {
        if (!options.has(curve.experiment))
          options.set(curve.experiment, {
            value: curve.experiment,
            label: experiments[curve.experiment] ?? curve.experiment,
          });
      }
    }
    if (experiment === "reference") options.set("reference", { value: "reference", label: "来源记录" });
    return options;
  }, [methods, catalog, experiment]);
  const datasets = useMemo(
    () =>
      (catalog?.sources ?? []).filter(p =>
        experiment === "reference" ? !p.curves.length : p.curves.some(c => c.experiment === experiment),
      ),
    [catalog, experiment],
  );
  const curves = useMemo(
    () => publication?.paper.curves.filter(c => c.experiment === experiment) ?? [],
    [publication, experiment],
  );
  const index = curves.findIndex(c => c.id === publication?.curve?.id);
  const page = Math.floor(Math.max(0, index) / pageSize);
  const group = groups.get(experiment);
  return (
    <div className="comparison-picks">
      <label className="science-field">
        <span>实验</span>
        <select
          aria-label="QuTiP 实验"
          value={group?.value ?? nativeMethod}
          disabled={disabled}
          onChange={e => {
            const key = experimentKey(e.target.value);
            onExperiment(key, groups.get(key)?.method);
          }}
        >
          {["八号机 · 有实测归档", "其他实验 · 仅仿真或文献参考"].map((label, groupIndex) => {
            const entries = [...groups].filter(([key]) => archivedExperiments.has(key) === (groupIndex === 0));
            return entries.length > 0 && (
              <optgroup label={label} key={label}>
                {entries.map(([key, v]) => <option key={key} value={v.value}>{v.label}</option>)}
              </optgroup>
            );
          })}
        </select>
      </label>
      <label className="science-field">
        <span>数据集</span>
        <select
          aria-label="数据集"
          value={publication ? "source-" + publication.paper.id : datasetValue}
          disabled={disabled}
          onChange={e => onDataset(e.target.value, group?.method)}
        >
          {nativeDatasets.map(entry => (
            <option key={entry.id} value={entry.id}>
              {entry.label}
            </option>
          ))}
          {datasets.map(p => (
            <option key={p.id} value={"source-" + p.id}>
              {p.title} · {p.year}
            </option>
          ))}
        </select>
      </label>
      {curves.length > pageSize && (
        <label className="science-field">
          <span>曲线范围</span>
          <select
            aria-label="曲线范围"
            value={page}
            disabled={disabled}
            onChange={e => onCurve(curves[Number(e.target.value) * pageSize].id)}
          >
            {Array.from({ length: Math.ceil(curves.length / pageSize) }, (_, i) => (
              <option key={i} value={i}>
                {i * pageSize + 1}–{Math.min((i + 1) * pageSize, curves.length)} / {curves.length}
              </option>
            ))}
          </select>
        </label>
      )}
      {!!curves.length && (
        <label className="science-field">
          <span>实验曲线</span>
          <select
            aria-label="实验曲线"
            value={publication?.curve?.id}
            disabled={disabled}
            onChange={e => onCurve(e.target.value)}
          >
            {curves.slice(page * pageSize, (page + 1) * pageSize).map(c => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
