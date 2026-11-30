import type { ScienceRecord } from "./scienceGateway";
import { blochDefaults, deriveBlochReplay } from "./blochReplay.ts";

export const BLOCH_BRIDGE_SCHEMA = "qcal-bloch-lab-bridge/1";
export interface LabScope {
  workflowId?: string;
  resourceIds: string[];
}
export interface LabSnapshotState {
  page: "lab" | "circuit";
  scene: string;
  parameters: Record<string, unknown>;
  circuit?: unknown[];
  cursor?: unknown;
  [key: string]: unknown;
}
export interface LocalBlochSnapshot {
  id: string;
  label: string;
  createdAt: string;
  scope: LabScope;
  state: LabSnapshotState;
  sourceRecordId?: string;
  modelOnly: true;
}
const object = (v: unknown): v is Record<string, any> => v !== null && typeof v === "object" && !Array.isArray(v);
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const safeJson = (value: unknown, maxBytes: number) => {
  let count = 0;
  const visit = (v: unknown, depth: number) => {
    if (++count > 60000 || depth > 16) throw Error("模型快照过大");
    if (v === null || typeof v === "boolean" || (typeof v === "string" && v.length <= 65536) || finite(v)) return;
    if (Array.isArray(v)) {
      if (v.length > 4096) throw Error("模型样点过多");
      v.forEach(x => visit(x, depth + 1));
      return;
    }
    if (object(v)) {
      for (const [key, x] of Object.entries(v)) {
        if (["__proto__", "prototype", "constructor"].includes(key)) throw Error("快照字段无效");
        visit(x, depth + 1);
      }
      return;
    }
    throw Error("模型快照包含无效数值或字段");
  };
  visit(value, 0);
  const text = JSON.stringify(value);
  if (new TextEncoder().encode(text).length > maxBytes) throw Error("模型快照过大");
  return JSON.parse(text);
};
export const sameLabScope = (a: LabScope, b: LabScope) =>
  a.workflowId === b.workflowId &&
  JSON.stringify([...a.resourceIds].sort()) === JSON.stringify([...b.resourceIds].sort());
export function scopedBlochRecord(record: ScienceRecord, scope: LabScope): boolean {
  if (record.scope?.workflowId !== scope.workflowId) return false;
  if (scope.resourceIds.length && (!record.scope.resourceId || !scope.resourceIds.includes(record.scope.resourceId)))
    return false;
  return (
    record.kind === "bloch" ||
    (record.kind === "measurement" && (record.dataKind ?? record.result?.dataKind) === "real")
  );
}
export function blochRecordPayload(record: ScienceRecord, scope: LabScope) {
  if (!scopedBlochRecord(record, scope) || record.summary === true || !record.result)
    throw Error("记录不属于当前任务或尚未载入完整来源");
  const result = record.result;
  if (record.kind === "bloch") {
    return safeJson(
      {
        scope,
        source: {
          type: "saved_model",
          recordId: record.id,
          modelVersion: result.modelVersion ?? null,
          createdAt: record.createdAt ?? null,
          provenance: record.provenance ?? {},
          physicalAcceptance: false,
        },
        modelInput: record.input ?? {},
        modelResult: pickResult(result),
      },
      2 * 1024 * 1024,
    );
  }
  if (!record.reference?.attemptId || record.reference.workflowId !== scope.workflowId)
    throw Error("采集记录的任务与尝试归属不一致");
  const replay = deriveBlochReplay(record);
  const rawSeries = result.sourceSeries ?? result.series ?? [];
  const axis = result.axes?.x ?? null;
  return safeJson(
    {
      scope,
      source: {
        type: "acquisition",
        recordId: record.id,
        reference: record.reference,
        procedureId: result.procedureId ?? null,
        acquiredAt: result.acquiredAt ?? null,
        quality: result.quality ?? null,
        parameters: result.parameters ?? {},
        evidenceCurrent: record.evidenceCurrent ?? null,
        evidenceIntact: record.evidenceIntact ?? null,
        provenance: {
          sourceFields: replay.sourceFields,
          missingFields: replay.missingFields,
          warnings: replay.warnings,
          modelCoordinateConvention: "native_mapped_model",
        },
        probabilityCalibration: "not_provided",
        physicalAcceptance: false,
      },
      modelInput: Object.keys(replay.input).length ? { ...blochDefaults(), ...replay.input } : null,
      rawObservation: { axis, series: rawSeries },
      nativeMetrics: result.metrics ?? {},
    },
    2 * 1024 * 1024,
  );
}
function pickResult(result: Record<string, any>) {
  const keys = [
    "kind",
    "modelVersion",
    "dataKind",
    "source",
    "axes",
    "series",
    "trajectory",
    "segments",
    "metrics",
    "selectedDelayNs",
    "selectedScanIndex",
    "scanInterpretation",
    "trajectoryMeaning",
    "parameters",
  ];
  return Object.fromEntries(keys.filter(k => result[k] !== undefined).map(k => [k, result[k]]));
}
export function validLabMessage(
  event: Pick<MessageEvent, "source" | "origin" | "data">,
  frame: Window | null,
  origin: string,
  sessionId: string,
) {
  if (
    !frame ||
    event.source !== frame ||
    event.origin !== origin ||
    !object(event.data) ||
    event.data.schema !== BLOCH_BRIDGE_SCHEMA
  )
    return false;
  return event.data.type === "ready" || event.data.sessionId === sessionId;
}
export function checkedLabState(value: unknown): LabSnapshotState {
  if (
    !object(value) ||
    !["lab", "circuit"].includes(value.page) ||
    typeof value.scene !== "string" ||
    !/^[A-Za-z0-9_-]{1,80}$/.test(value.scene) ||
    !object(value.parameters)
  )
    throw Error("模型快照格式不匹配");
  if (Object.keys(value).some(k => !["page", "scene", "parameters", "circuit", "cursor", "view"].includes(k)))
    throw Error("模型快照包含未支持字段");
  if (value.circuit !== undefined && (!Array.isArray(value.circuit) || value.circuit.length > 256))
    throw Error("电路步骤过多");
  return safeJson(value, 256 * 1024);
}
export const snapshotStorageKey = (scope: LabScope) =>
  `qcal-bloch-lab-snapshots/1:${JSON.stringify([scope.workflowId ?? null, [...scope.resourceIds].sort()])}`;
export function readLabSnapshots(storage: Pick<Storage, "getItem">, scope: LabScope): LocalBlochSnapshot[] {
  try {
    const raw = storage.getItem(snapshotStorageKey(scope));
    if (!raw || raw.length > 3 * 1024 * 1024) return [];
    const values = JSON.parse(raw);
    if (!Array.isArray(values)) return [];
    return values
      .filter(
        v =>
          object(v) &&
          v.modelOnly === true &&
          object(v.scope) &&
          Array.isArray(v.scope.resourceIds) &&
          sameLabScope(v.scope as LabScope, scope) &&
          typeof v.id === "string" &&
          typeof v.label === "string" &&
          typeof v.createdAt === "string",
      )
      .slice(-8)
      .flatMap(v => {
        try {
          return [{ ...v, state: checkedLabState(v.state) } as LocalBlochSnapshot];
        } catch {
          return [];
        }
      });
  } catch {
    return [];
  }
}
export function writeLabSnapshots(
  storage: Pick<Storage, "setItem">,
  scope: LabScope,
  rows: LocalBlochSnapshot[],
): LocalBlochSnapshot[] {
  const safe = rows.slice(-8).map(row => {
    if (!sameLabScope(row.scope, scope)) throw Error("不能保存其他任务的模型快照");
    return { ...row, modelOnly: true as const, state: checkedLabState(row.state) };
  });
  storage.setItem(snapshotStorageKey(scope), JSON.stringify(safe));
  return safe;
}
