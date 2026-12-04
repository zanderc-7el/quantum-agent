export type Method = "vna" | "resonator" | "rabi";
export type Mode = "bench" | "data";
export type Stage = "input" | "output" | "record";
export type IQ = { i: number; q: number };
export type Wave = { i: number[]; q: number[] };
export type Controls = Record<string, number | string>;
export type Scan = { start: number; stop: number; points: number };
export type Recipe = { experiment: Method; chip: string; qubit: string; controls: Controls; scan?: Scan };
type Station = {
  id: string;
  label: string;
  sampleRateMSps: number;
  ports: Record<string, number[]>;
  profileId: string;
};
export type Catalog = {
  station: Station;
  chips: { id: string; label: string; qubits: string[] }[];
  experiments: Record<Method, string>;
  shapes: string[];
  limits: Record<string, [number, number]>;
  defaults: Record<Method, Controls>;
};
export type Header = {
  id: string;
  experiment: Method;
  chip: string;
  qubit: string;
  createdAt: string;
  completedAt: string;
  count: number;
};
export type Sample = IQ & {
  x: number;
  p1?: number;
  magnitudeDb?: number;
  phaseDeg?: number;
  observedI?: number;
  observedQ?: number;
  role?: string;
};
export type VnaPoint = Sample & { incident: IQ; returned: IQ; magnitudeDb: number; phaseDeg: number };
export type PulsePoint = Sample & {
  p1: number;
  xy: Wave;
  readIn: Wave;
  readOut: Wave;
  readStartNs: number;
  gateNs: [number, number];
  dtNs: number;
  driveAmplitude: number;
  driveMHz: number;
  readMHz: number;
  rho: { real: number[][]; imag: number[][] };
};
export type Detail = { id: string; index: number; point: VnaPoint | PulsePoint };
export type Run = Header & {
  schema: number;
  modelId: string;
  recipe: Recipe;
  engine: { name: string; version: string; commit: string | null };
  station: Station;
  unit: string;
  axis: string;
  points: Sample[];
  index: number;
  durationMs: number;
  record: null | { record: string; url: string; quantity: string; source: string; hash: string };
  score: null | { count: number; train: number; rmseI: number; rmseQ: number | null };
};

const base = "/api/science/console";
async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || `请求失败（${response.status}）`);
  return data as T;
}
export const getCatalog = () => json<Catalog>(base + "/catalog");
export const history = () => json<Header[]>(base + "/runs");
export const loadRun = (id: string, signal?: AbortSignal) =>
  json<Run>(base + "/runs/" + encodeURIComponent(id), { signal });
export const loadPoint = (id: string, index: number, signal: AbortSignal) =>
  json<Detail>(base + "/runs/" + encodeURIComponent(id) + "/points/" + index, { signal });
export async function acquire(recipe: Recipe, operationId: string) {
  const session = await json<{ token: string }>("/api/session");
  return json<Run>(base + "/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Qcal-Token": session.token },
    body: JSON.stringify({ ...recipe, operationId }),
  });
}

export const precision = (value: number, digits = 3) =>
  Math.abs(value) > 0 && Math.abs(value) < 10 ** -digits ? value.toExponential(2) : value.toFixed(digits);
export const pointLabel = (index: number, count: number) =>
  `${String(index + 1).padStart(3, "0")} / ${String(count).padStart(3, "0")}`;
export function dateLabel(iso: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(iso));
}
export const chipLabel = (id: string) => "芯片 " + id.toUpperCase();
export const fieldNames: Record<string, string> = {
  spanMHz: "扫频带宽 (MHz)",
  offsetMHz: "中心频偏 (MHz)",
  points: "扫描点数",
  probeAmp: "入射幅度 (a.u.)",
  phaseDeg: "入射相位 (°)",
  xyShape: "XY 包络",
  xyScale: "XY 幅度系数",
  xyWidthNs: "XY 脉宽 (ns)",
  xyPhaseDeg: "XY 相位 (°)",
  driveDetuningMHz: "驱动失谐 (MHz)",
  readShape: "读出包络",
  readAmp: "读出幅度 (a.u.)",
  readPhaseDeg: "读出相位 (°)",
  readWidthNs: "读出脉宽 (ns)",
  readDetuningMHz: "读出失谐 (MHz)",
  gateStartNs: "积分起点 (ns)",
  gateWidthNs: "积分窗宽 (ns)",
};

export const cyan = "var(--trace-i)";
export const gold = "var(--trace-q)";
export function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function downloadCsv(run: Run) {
  const hasReference = run.points.some((p) => p.observedI != null);
  const axes = { rabi: "drive_setting_au", resonator: "nominal_probe_MHz", vna: "frequency_MHz" }[
    run.experiment
  ];
  const columns =
    run.experiment === "vna"
      ? [axes, "Re_S21", "Im_S21", "S21_dB", "phase_deg"]
      : [
          axes,
          run.experiment === "resonator" ? "applied_probe_MHz" : "applied_drive_au",
          `I_${run.unit}`,
          `Q_${run.unit}`,
          "model_P1",
          ...(hasReference ? ["observed_I", "observed_Q", "reference_role"] : []),
        ];
  const rows = run.points.map((p) =>
    run.experiment === "vna"
      ? [p.x, p.i, p.q, p.magnitudeDb, p.phaseDeg]
      : [
          p.x,
          run.experiment === "resonator"
            ? p.x + Number(run.recipe.controls.readDetuningMHz)
            : p.x * Number(run.recipe.controls.xyScale),
          p.i,
          p.q,
          p.p1,
          ...(hasReference ? [p.observedI, p.observedQ, p.role] : []),
        ],
  );
  download(
    run.id + ".csv",
    [columns, ...rows].map((row) => row.join(",")).join("\r\n") + "\r\n",
    "text/csv;charset=utf-8",
  );
}
