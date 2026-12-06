export type Method = string;
export type Mode = "bench" | "data" | "schematic";
export type Stage = "input" | "output" | "record";
export type IQ = { i: number; q: number };
export type Wave = { i: number[]; q: number[] };
export type Controls = Record<string, number | string>;
export type Scan = { start: number; stop: number; points: number };
export type Recipe = {
  experiment: Method;
  chip: string;
  qubit: string;
  controls: Controls;
  classifier?: { centers: number[][]; sourceRun: string };
  partner?: string;
  scan?: Scan;
};
type Station = {
  id: string;
  label: string;
  sampleRateMSps: number;
  ports: Record<string, number[]>;
  profileId: string;
};
export type BlueprintMethod = {
  id: string;
  method: string;
  label: string;
  source: string;
  primary: boolean;
  kind: "compile" | "acquire";
  purpose: string;
  sequence: string[];
  observables: string[];
  axis: null | (Scan & { label: string; unit: string; low: number; high: number; kind: string });
};
export type BlueprintGroup = {
  id: string;
  label: string;
  domain: string;
  dependsOn: string[];
  methods: BlueprintMethod[];
};
export type PulseEvent = {
  channel: string;
  startNs: number;
  durationNs: number;
  label: string;
  levelMHz?: number;
  biasAU?: number;
  carrierMHz?: number;
  wave?: Wave;
};
export type Program = {
  kind: "program";
  events: PulseEvent[];
  durationNs: number;
  branch: string;
  couplingMHz: number;
  anharmonicityMHz: number;
};
export type Receiver = {
  target: string;
  unit: string;
  readMHz: number;
  i: number;
  q: number;
  readIn: Wave;
  readOut: Wave;
};
export type Catalog = {
  blueprint: BlueprintGroup[];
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
  value?: number;
  slice?: number;
};
export type VnaPoint = Sample & { incident: IQ; returned: IQ; magnitudeDb: number; phaseDeg: number };
export type PulsePoint = Sample & {
  p1: number;
  xy: Wave;
  xyStartNs?: number;
  events?: PulseEvent[];
  partnerReadout?: Receiver;
  counts?: Record<string, number>;
  assignedCounts?: Record<string, number>;
  shotIQ?: Wave;
  protocol?: Record<string, unknown>;
  populations?: Record<string, number>;
  shots?: number;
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
export type LocalState = [number, number, number, number]; // <X>, <Y>, <Z>, weight in |0>,|1>
export type BlochTrack = {
  id: string;
  index: number;
  targets: string[];
  kind: "samples" | "boundaries" | "snapshot" | "ground" | "program";
  frames: [number, LocalState[]][];
};
export type Run = Header & {
  schema: number;
  modelId: string;
  recipe: Recipe;
  engine: { name: string; version: string; commit: string | null };
  station: Station;
  unit: string;
  axis: string;
  axisLabel?: string;
  axisUnit?: string;
  modelNote?: string;
  kind?: "program";
  program?: Program;
  metric?: { id: string; label: string; unit: string };
  slices?: {
    label: string;
    metric?: { id: string; label: string; unit: string };
    parameters: Record<string, unknown>;
    start: number;
    count: number;
  }[];
  analysis?: {
    readings?: { label: string; value: number; unit: string }[];
    classification?: { condition: string; heldoutCounts: number[][]; meanAssignment: number }[];
    candidate?: Record<string, unknown>;
    tomography?: {
      condition: string;
      trace: number;
      moments: Record<string, number>;
      eigenvalues: number[];
    }[];
    process?: { inputs: number; bases: number; circuits: number; designRank: number; trace: number };
  };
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
export async function loadBloch(id: string, index: number, signal: AbortSignal) {
  const session = await json<{ token: string }>("/api/session", { signal });
  return json<BlochTrack>(base + "/runs/" + encodeURIComponent(id) + "/points/" + index + "/bloch", {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json", "X-Qcal-Token": session.token },
    body: "{}",
  });
}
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
export function compareReadout(p: PulsePoint, receiver: Pick<Receiver, "readIn" | "i" | "q"> = p) {
  const lo = Math.round((p.gateNs[0] - p.readStartNs) / p.dtNs);
  const hi = Math.round((p.gateNs[1] - p.readStartNs) / p.dtNs);
  const mean = (samples: number[]) => samples.slice(lo, hi).reduce((sum, n) => sum + n, 0) / (hi - lo);
  const a = mean(receiver.readIn.i),
    b = mean(receiver.readIn.q);
  const inc = Math.hypot(a, b),
    out = Math.hypot(receiver.i, receiver.q);
  const phase =
    inc && out
      ? ((((Math.atan2(receiver.q, receiver.i) - Math.atan2(b, a)) * 180) / Math.PI + 540) % 360) - 180
      : undefined;
  return { inc, out, phase };
}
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
  piAmplitude: "标定 π 幅度 (a.u.)",
  t1Us: "能量弛豫 T₁ (μs)",
  t2Us: "横向相干 T₂ (μs)",
  shots: "每条线路 shots",
  seed: "随机种子",
  echoCount: "重聚焦脉冲数",
  czWidthNs: "耦合窗宽 (ns)",
  couplingMHz: "交换耦合 g (MHz)",
  ramseyMHz: "分析帧转频 (MHz)",
  dragNs: "DRAG 导数系数 (ns)",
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
  if (run.metric) {
    const rows = [
      [run.axis, "condition", "observable", "value", "unit", "I_" + run.unit, "Q_" + run.unit, "model_P1"],
      ...run.points.map((p) => [
        p.x,
        run.slices?.[p.slice ?? 0]?.label,
        (run.slices?.[p.slice ?? 0]?.metric ?? run.metric)?.label,
        p.value,
        (run.slices?.[p.slice ?? 0]?.metric ?? run.metric)?.unit,
        p.i,
        p.q,
        p.p1,
      ]),
    ];
    download(
      run.id + ".csv",
      rows
        .map((r) => r.map((v) => '"' + String(v ?? "").replaceAll('"', '""') + '"').join(","))
        .join("\r\n") + "\r\n",
      "text/csv;charset=utf-8",
    );
    return;
  }
  const hasReference = run.points.some((p) => p.observedI != null);
  const axes = (
    { rabi: "drive_setting_au", resonator: "nominal_probe_MHz", vna: "frequency_MHz" } as Record<
      string,
      string
    >
  )[run.experiment];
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

export type FlowPlan = { owner: string; label: string; procedure: string; method: string };
export type FlowQuantity = { label: string; value: number | number[][]; unit: string };
export type FlowStep = FlowPlan & {
  runId: string;
  point: number;
  inputs: (FlowQuantity & { fromStep: number; setting: string })[];
  readings: FlowQuantity[];
  rule: string;
  handoff: string;
};
export type FlowHeader = {
  id: string;
  chip: string;
  qubit: string;
  createdAt: string;
  sourceRun: string | null;
};
export type Journey = FlowHeader & { plan: FlowPlan[]; steps: FlowStep[]; seed: number };
export type JourneyRequest = {
  chip: string;
  qubit: string;
  seed: number;
  sourceRun?: string;
  operationId: string;
};
export const journeys = () => json<(FlowHeader & { count: number })[]>(base + "/journeys");
export const getJourney = (id: string) => json<Journey>(base + "/journeys/" + encodeURIComponent(id));
async function postJourney(path: string, data: unknown) {
  const session = await json<{ token: string }>("/api/session");
  return json<Journey>(base + "/journeys" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Qcal-Token": session.token },
    body: JSON.stringify(data),
  });
}
export const createJourney = (request: JourneyRequest) => postJourney("", request);
export const advanceJourney = (id: string, index: number) =>
  postJourney("/" + encodeURIComponent(id) + "/steps", { index });
