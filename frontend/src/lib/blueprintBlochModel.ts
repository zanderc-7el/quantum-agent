import type { LivePoint } from "./liveSeries.ts";

export interface BlueprintModelSource {
  workflowId: string;
  nodeId: string;
  attemptId: string;
  operationId: string;
  resourceId?: string;
  pointIndex?: number;
  baseIndex?: number;
  capture?: number;
  jobId?: string;
  pointSha256?: string;
  cursor?: number;
  shots?: number;
}
export interface BlueprintModelInput {
  source: BlueprintModelSource;
  adapterId?: string;
  adapterProfileHash?: string;
  procedureId?: string;
  parameters: Record<string, unknown>;
  point: LivePoint;
}
export interface BlueprintModelFrame {
  timeNs: number;
  x: number;
  y: number;
  z: number;
  modelP1: number;
  step: string;
}
export interface BlueprintModelStep {
  kind: "pulse" | "wait";
  label: string;
  startNs: number;
  durationNs: number;
  angleRad?: number;
  phaseRad?: number;
  envelopeNs?: number;
  bufferNs?: number;
}
export type BlueprintBlochModel =
  | { available: false; reason: string }
  | {
      available: true;
      kind: "ideal_sequence_model";
      modelVersion: "native-dc-point-model/1";
      label: string;
      source: BlueprintModelSource;
      procedureId: string;
      referenceFrame: "drive_rotating_frame_native_phase";
      vector: { x: number; y: number; z: number };
      modelP1: number;
      trajectory: BlueprintModelFrame[];
      sequence: BlueprintModelStep[];
      waitS: number;
      logicalDurationNs: number;
      virtualPhaseRad?: number;
      terminalDrivePhaseRad?: number;
      assumptions: string[];
      measuredState: false;
      physicalAccepted: false;
    };

// These immutable fixed-station fingerprints bind the inspected platform_specs,
// native compiler and short-half implementation. Unknown/configurable versions
// remain IQ-only. This display allowlist grants no execution or calibration right.
export const AUDITED_BLUEPRINT_MODEL_PROFILES: Readonly<Record<string, string>> = Object.freeze({
  "arclight-private-f8-q11-v1": "b51f7ee6b6fccc311604671c9df4b344bf3c54a23a443a06eb9811bd1275e2ef",
  "arclight-private-f8-q11-v2": "dbe2590c7cb7dc401b0d12df7d70d75620a3b133ebfd21b7aa0182c56f950600",
  "arclight-private-f8-q11-v3": "856c796eb967131eaaa0d6659582774fdd5ebc73db663a53af1a5735328e7d7b",
});
const POLICY = "f8_validated_short_half_dc_buff2ns_v1";
const finite = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const text = (x: unknown): x is string => typeof x === "string" && x.length > 0;
const object = (x: unknown): Record<string, unknown> | undefined =>
  x !== null && typeof x === "object" && !Array.isArray(x) ? (x as Record<string, unknown>) : undefined;
const number = (x: unknown): number | undefined =>
  finite(x) ? x : Array.isArray(x) && x.length === 1 && finite(x[0]) ? x[0] : undefined;
const close = (a: number, b: number, abs = 1e-16) =>
  Math.abs(a - b) <= Math.max(abs, Math.max(Math.abs(a), Math.abs(b)) * 1e-11);
const no = (reason: string): BlueprintBlochModel => ({ available: false, reason });
const methods = new Set(["ro_iq01", "sq_t1", "sq_ramsey", "sq_echo", "sq_cpmg"]);
type Vec = [number, number, number];
function rotate(v: Vec, theta: number, phase: number): Vec {
  const nx = Math.cos(phase),
    ny = Math.sin(phase),
    c = Math.cos(theta),
    s = Math.sin(theta),
    dot = nx * v[0] + ny * v[1];
  return [
    v[0] * c + ny * v[2] * s + nx * dot * (1 - c),
    v[1] * c - nx * v[2] * s + ny * dot * (1 - c),
    v[2] * c + (nx * v[1] - ny * v[0]) * s,
  ];
}

/** A protocol model at one acquired scan point, never an IQ-to-state conversion.
 * Native RZ updates the phase of later drives with a minus sign; it does not
 * physically rotate the instantaneous state. No unknown free detuning is inferred.
 */
export function deriveBlueprintBlochModel(input: BlueprintModelInput): BlueprintBlochModel {
  const { source: s, point, parameters: p, procedureId: method, adapterId, adapterProfileHash } = input;
  if (
    !s ||
    ![s.workflowId, s.nodeId, s.attemptId, s.operationId].every(text) ||
    s.resourceId !== "Q11" ||
    ![s.attemptId + "/measure", s.attemptId + "/verify"].includes(s.operationId) ||
    !point ||
    point.operationId !== s.operationId
  )
    return no("采集点与任务、节点或尝试归属不一致");
  if (
    !Number.isInteger(point.pointIndex) ||
    point.pointIndex < 0 ||
    !Number.isInteger(point.baseIndex) ||
    point.baseIndex < 0 ||
    !Number.isInteger(point.capture) ||
    point.capture < 0 ||
    !text(point.jobId) ||
    !/^[0-9a-f]{64}$/.test(point.pointSha256) ||
    !finite(point.meanI) ||
    !finite(point.meanQ)
  )
    return no("当前点缺少完整的真实采集坐标或摘要");
  for (const key of ["pointIndex", "baseIndex", "capture", "jobId", "pointSha256", "shots"] as const)
    if (s[key] !== undefined && s[key] !== point[key]) return no("所选点已切换，等待对应采集摘要");
  if (!adapterId || !adapterProfileHash || AUDITED_BLUEPRINT_MODEL_PROFILES[adapterId] !== adapterProfileHash)
    return no("当前执行版本的脉冲协议尚未纳入此模型");
  if (!method || !methods.has(method)) return no("当前测项缺少可核实的同工况旋转标定，保留实测 IQ");
  if (
    p.pulse_compatibility !== POLICY ||
    !finite(p.drive_length_s) ||
    p.drive_length_s <= 0 ||
    p.drive_length_s > 2e-6 ||
    !finite(p.drive_amp) ||
    p.drive_amp <= 0 ||
    p.drive_amp > 0.99 ||
    p.half_pi_amp !== p.drive_amp ||
    !close(p.drive_length_s * 2e9, Math.round(p.drive_length_s * 2e9), 1e-7)
  )
    return no("缺少已审的 DC 同幅半时长协议参数");
  const axes = point.axes;
  if (!object(axes)) return no("当前点缺少原生扫描轴");
  const a = (key: string) => number(axes[key]);
  let wait = 0,
    phase: number | undefined,
    delays: number[] = [],
    expected: string[] = [];
  if (method === "ro_iq01") {
    expected = ["exp.cir.default"];
    if (!["ground", "excited"].includes(String(axes["exp.cir.default"]))) return no("制备分支不明确");
  } else if (method === "sq_ramsey" || method === "sq_t1") {
    expected = ["exp.cir.main.wait.params"];
    const t = a(expected[0]);
    if (t === undefined || t < 0) return no("等待轴缺失或非法");
    wait = t;
    delays = [t];
  } else if (method === "sq_echo") {
    expected = ["exp.cir.main.wait_a.params", "exp.cir.main.wait_b.params"];
    const ta = a(expected[0]),
      tb = a(expected[1]);
    if (ta === undefined || tb === undefined || ta < 0 || tb < 0 || !close(ta, tb))
      return no("Echo 两段真实等待不匹配");
    wait = ta + tb;
    delays = [ta, tb];
  } else {
    const n = p.pi_pulses;
    if (!finite(n) || !Number.isInteger(n) || n < 1 || n > 16) return no("CPMG 实际重聚焦脉冲数缺失或超出已审范围");
    expected = ["exp.cir.main.wait_a.params", ...Array.from({ length: n }, (_, i) => `exp.cir.main.wait_${i}.params`)];
    const v = expected.map(a);
    if (v.some(t => t === undefined || t < 0)) return no("CPMG 各段真实等待不完整");
    delays = v as number[];
    wait = delays.reduce((x, y) => x + y, 0);
    if (delays.some((t, i) => !close(t, wait / (i === 0 || i === n ? 2 * n : n))))
      return no("CPMG 逐点等待与实际 N 不一致");
  }
  if (method === "sq_ramsey" || method === "sq_echo") {
    expected.push("exp.cir.main.phase.params");
    phase = a("exp.cir.main.phase.params");
    if (phase === undefined || !finite(p.rotation_hz) || !close(phase, -2 * Math.PI * p.rotation_hz * wait, 1e-10))
      return no("末端分析相位与该点原生等待不一致");
  }
  if (Object.keys(axes).some(k => !expected.includes(k)) || expected.some(k => !(k in axes)))
    return no("当前点存在未解释的扫描维度");
  if (method !== "ro_iq01") {
    if (
      !finite(p.points) ||
      !Number.isInteger(p.points) ||
      p.points < 2 ||
      p.points > 2048 ||
      point.baseIndex >= p.points ||
      !finite(p.start_s) ||
      !finite(p.stop_s) ||
      p.start_s < 0 ||
      p.stop_s < p.start_s ||
      p.stop_s > 80e-6 ||
      !close(wait, p.start_s + ((p.stop_s - p.start_s) * point.baseIndex) / (p.points - 1))
    )
      return no("当前等待未落在本次实际扫描网格");
  }
  let state: Vec = [0, 0, 1],
    time = 0;
  const trajectory: BlueprintModelFrame[] = [],
    sequence: BlueprintModelStep[] = [];
  const frame = (label: string, v = state, t = time) =>
    trajectory.push({ timeNs: t, x: v[0], y: v[1], z: v[2], modelP1: (1 - v[2]) / 2, step: label });
  frame("理想初态 |0⟩");
  const pulse = (label: string, theta: number, phi: number, half = false) => {
    const envelope = p.drive_length_s as number;
    const ns = (envelope * 1e9) / (half ? 2 : 1),
      start = time,
      before: Vec = [...state];
    sequence.push({
      kind: "pulse",
      label,
      startNs: start,
      durationNs: ns + 2,
      angleRad: theta,
      phaseRad: phi,
      envelopeNs: ns,
      bufferNs: 2,
    });
    time += 1;
    frame(label + "（前缓冲）");
    for (let j = 1; j <= 16; j++) frame(label, rotate(before, (theta * j) / 16, phi), start + 1 + (ns * j) / 16);
    state = rotate(before, theta, phi);
    time = start + ns + 2;
    frame(label + "（后缓冲）");
  };
  const hold = (seconds: number) => {
    sequence.push({ kind: "wait", label: "等待（理想无失谐、无耗散）", startNs: time, durationNs: seconds * 1e9 });
    time += seconds * 1e9;
    frame("等待结束");
  };
  if (method === "ro_iq01") {
    // Native ground is RX(0) with a zero-amplitude full-duration envelope.
    pulse(
      axes["exp.cir.default"] === "excited" ? "理想 X 制备" : "零幅驱动，理想基态",
      axes["exp.cir.default"] === "excited" ? Math.PI : 0,
      0,
    );
  } else if (method === "sq_t1") {
    pulse("理想 X 制备", Math.PI, 0);
    hold(wait);
  } else {
    pulse("首个 X/2", Math.PI / 2, 0, true);
    for (let i = 0; i < delays.length; i++) {
      hold(delays[i]);
      if (i < delays.length - 1)
        pulse(method === "sq_cpmg" ? `Y 重聚焦 ${i + 1}` : "X 重聚焦", Math.PI, method === "sq_cpmg" ? Math.PI / 2 : 0);
    }
    pulse("末端 X/2 分析", Math.PI / 2, phase === undefined ? 0 : -phase, true);
  }
  frame("控制序列末态（非实测读出）");
  return {
    available: true,
    kind: "ideal_sequence_model",
    modelVersion: "native-dc-point-model/1",
    label: "当前点的理想脉冲序列模型",
    source: {
      ...s,
      pointIndex: point.pointIndex,
      baseIndex: point.baseIndex,
      capture: point.capture,
      jobId: point.jobId,
      pointSha256: point.pointSha256,
      shots: point.shots,
    },
    procedureId: method,
    referenceFrame: "drive_rotating_frame_native_phase",
    vector: { x: state[0], y: state[1], z: state[2] },
    modelP1: (1 - state[2]) / 2,
    trajectory,
    sequence,
    waitS: wait,
    logicalDurationNs: time,
    ...(phase === undefined ? {} : { virtualPhaseRad: phase, terminalDrivePhaseRad: -phase }),
    assumptions: [
      "根据本次原生扫描轴和已审冻结协议计算；不是实测 Bloch 态或实测概率。",
      "假设初态 |0⟩、理想门角、零自由失谐且无耗散；未从 IQ 或分析相位推断这些物理量。",
      "时间从控制序列首个缓冲开始；含每门 2 ns 缓冲，不代表 ADC 时刻、读出传播延迟或墙钟。",
      "虚拟 Z 只改变后续驱动的负相位；显示的是固定驱动旋转参考系中的理想态。",
    ],
    measuredState: false,
    physicalAccepted: false,
  };
}

/** Reuse the already loaded exact attempt and shared live buffer. Never consult
 * another attempt, a node's latest accepted result, or a workflow calibration. */
export function deriveBlueprintBlochModelForAttempt(
  source: BlueprintModelSource,
  live: { buffer: { points: LivePoint[] } },
  attempt: unknown,
  adapterId?: string,
  adapterProfileHash?: string,
): BlueprintBlochModel {
  const at = object(attempt);
  if (!at || at.id !== source.attemptId || at.nodeId !== source.nodeId || at.mode !== "real")
    return no("等待本次尝试的真实参数快照");
  if (!text(source.jobId) || !Number.isInteger(source.pointIndex) || !text(source.pointSha256))
    return no("尚未选择完整的采集点");
  const matches = live.buffer.points.filter(
    p =>
      p.operationId === source.operationId &&
      p.jobId === source.jobId &&
      p.pointIndex === source.pointIndex &&
      p.pointSha256 === source.pointSha256,
  );
  if (matches.length !== 1) return no("所选点未唯一匹配当前采集缓冲");
  const binding = object(at.executionBinding);
  if (binding) {
    if (
      binding.workflowId !== source.workflowId ||
      binding.nodeId !== source.nodeId ||
      binding.attemptId !== source.attemptId ||
      binding.resourceId !== source.resourceId
    )
      return no("执行版本与本次采集归属不一致");
    adapterId = typeof binding.adapterId === "string" ? binding.adapterId : undefined;
    adapterProfileHash = typeof binding.adapterProfileHash === "string" ? binding.adapterProfileHash : undefined;
  }
  let parameters: Record<string, unknown> | undefined;
  const result = object(at.result),
    provenance = object(result?.provenance);
  if (source.operationId === source.attemptId + "/measure") {
    const selection = object(result?.selectionResult),
      sp = object(selection?.provenance);
    parameters =
      provenance?.operationId === source.operationId
        ? object(result?.parameters)
        : sp?.operationId === source.operationId
          ? object(selection?.parameters)
          : undefined;
    parameters ??= object(at.parameters);
  } else if (source.operationId === source.attemptId + "/verify") {
    parameters = object(at.verificationParameters);
    if (!parameters && provenance?.operationId === source.operationId) parameters = object(result?.parameters);
  }
  if (!parameters) return no("等待这一轮实际参数，首测参数不能替代独立复测");
  return deriveBlueprintBlochModel({
    source,
    point: matches[0],
    parameters,
    procedureId: typeof at.procedureId === "string" ? at.procedureId : undefined,
    adapterId,
    adapterProfileHash,
  });
}
