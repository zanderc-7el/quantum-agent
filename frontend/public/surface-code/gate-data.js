// File interface only. The workbench model uses total nonidentity Pauli probability.
export const gateSchema = "qcal.surface-code.single-gate/v1";

function requiredText(value, label) {
  if (typeof value !== "string" || !value.trim()) throw new Error("缺少" + label + "。");
  return value.trim();
}

function fraction(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1;
}

// The platform reader export labels this particular result X/2, even when its
// originating metric is called gate_fidelity. It is evidence for display only.
function readerGate(report) {
  const identifier = requiredText(report.workflowId, "工作流编号");
  const gate = report.smartGate;
  const pair = gate?.fidelity;
  if (gate?.verified !== true || !Array.isArray(pair) || pair.length !== 2) {
    throw new Error("这份报告缺少已验收的 X/2 首测和独立复测。");
  }
  const [initial, repeat] = pair;
  if (!pair.every(row => row && fraction(row.value) && typeof row.operationId === "string" && row.operationId
      && typeof row.sourceWorkflowId === "string" && row.sourceWorkflowId && typeof row.attemptId === "string" && row.attemptId)
      || initial.role !== "首测" || repeat.role !== "独立复测" || initial.operationId === repeat.operationId
      || initial.attemptId !== repeat.attemptId || initial.sourceWorkflowId !== repeat.sourceWorkflowId) {
    throw new Error("报告的首测和复测记录不匹配。");
  }
  const target = /^(Q[0-9]+) 测量报告$/.exec(report.title)?.[1];
  if (!target) throw new Error("报告未明确标识比特。");
  return {
    kind: "reference", qubit: target, gate: "X/2", metric: "conditional_irb_fidelity",
    fidelity: repeat.value, initialFidelity: initial.value,
    source: identifier, operationId: repeat.operationId, sourceWorkflowId: repeat.sourceWorkflowId,
    attemptId: repeat.attemptId,
  };
}

export function parseGateRecord(data) {
  if (data?.schema === "qcal-reader-report/1") return readerGate(data);
  if (data?.schema !== gateSchema) throw new Error("请选择单门数据 JSON 或平台导出的 reader.json。");
  if (data.gate !== "H") throw new Error("当前模型的单比特门为 H；请选择 H 门数据。");
  if (data.metric !== "average_gate_fidelity") throw new Error("需要 H 平均门保真度。");
  const qubit = requiredText(data.qubit, "比特编号");
  const source = requiredText(data.source, "记录来源");
  if (!["fraction", "percent"].includes(data.unit)) throw new Error("单位须为 fraction 或 percent。");
  if (!Number.isFinite(data.value)) throw new Error("保真度须为有限数值。");
  const fidelity = data.unit === "percent" ? data.value / 100 : data.value;
  if (fidelity <= .5 || fidelity > 1) throw new Error("本模型要求 H 平均门保真度大于 50% 且不超过 100%。");
  if (!["measurement", "example"].includes(data.sourceKind)) throw new Error("请用 sourceKind 标明 measurement 或 example。");
  return Object.freeze({
    kind: "h-average", qubit, gate: "H", metric: data.metric, fidelity, p_1q: 1.5 * (1 - fidelity),
    source, sourceKind: data.sourceKind, value: data.value, unit: data.unit,
  });
}

export function appliesToConfig(record, config) {
  if (!record || record.kind !== "h-average" || !config?.noise || config.channels?.p_1q) return false;
  return Number.isFinite(config.noise.p_1q) && Math.abs(config.noise.p_1q - record.p_1q) <= 2e-15;
}
