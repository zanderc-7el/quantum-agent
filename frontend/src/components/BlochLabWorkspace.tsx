import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { ScienceRecord } from "../lib/scienceGateway";
import { scienceRecordLabel, scienceRecordTimes } from "../lib/scienceRecordLabel";
import {
  BLOCH_BRIDGE_SCHEMA,
  blochRecordPayload,
  checkedLabState,
  readLabSnapshots,
  sameLabScope,
  scopedBlochRecord,
  validLabMessage,
  writeLabSnapshots,
} from "../lib/blochLabBridge";
import type { LabScope, LocalBlochSnapshot } from "../lib/blochLabBridge";
import "./bloch-lab-workspace.css";

interface Props {
  scope: LabScope;
  records: ScienceRecord[];
  loadRecord?: (id: string, retry?: boolean) => void;
  legacy: ReactNode;
}
const localSnapshots = (scope: LabScope) => {
  try {
    return readLabSnapshots(localStorage, scope);
  } catch {
    return [];
  }
};
export default function BlochLabWorkspace(props: Props) {
  const [page, setPage] = useState<"lab" | "circuit" | "platform">("lab");
  const [recordId, setRecordId] = useState("");
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [snapshots, setSnapshots] = useState<LocalBlochSnapshot[]>(() => localSnapshots(props.scope));
  const [snapshotId, setSnapshotId] = useState("");
  const [snapshotName, setSnapshotName] = useState("");
  const [saving, setSaving] = useState(false);
  const [sourceBusy, setSourceBusy] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);
  const pending = useRef(new Map<string, "load" | "restore" | "snapshot">());
  const pendingRestore = useRef<LocalBlochSnapshot | undefined>(undefined);
  const activeRecord = useRef<string | undefined>(undefined);
  const initializedSession = useRef<string | undefined>(undefined);
  const scopeKey = JSON.stringify(props.scope);
  const sessionId = useMemo(() => crypto.randomUUID(), [scopeKey, page]);
  const records = props.records.filter(record => scopedBlochRecord(record, props.scope));
  const selected = records.find(record => record.id === recordId);
  const values = useRef({ records, scope: props.scope, page, snapshotName, snapshots });
  values.current = { records, scope: props.scope, page, snapshotName, snapshots };
  const post = (type: string, body: Record<string, unknown> = {}) =>
    frame.current?.contentWindow?.postMessage(
      { schema: BLOCH_BRIDGE_SCHEMA, type, sessionId, ...body },
      location.origin,
    );
  const load = (record: ScienceRecord) => {
    const requestId = crypto.randomUUID();
    const data = blochRecordPayload(record, values.current.scope);
    pending.current.clear();
    setSaving(false);
    setSourceBusy(true);
    pending.current.set(requestId, "load");
    activeRecord.current = record.id;
    post("load", { requestId, ...data });
    setNotice("正在载入所选平台记录…");
  };
  const restore = (row: LocalBlochSnapshot) => {
    if (!sameLabScope(row.scope, values.current.scope)) throw Error("快照不属于当前任务");
    const requestId = crypto.randomUUID();
    const state = checkedLabState(row.state);
    pending.current.clear();
    setSaving(false);
    setSourceBusy(true);
    pending.current.set(requestId, "restore");
    post("restore", { requestId, state });
    activeRecord.current = undefined;
    setNotice("正在恢复本地模型快照…");
  };
  useEffect(() => {
    setReady(false);
    setSaving(false);
    setSourceBusy(false);
    setNotice("");
    setError("");
    pending.current.clear();
    const receive = (event: MessageEvent) => {
      if (!validLabMessage(event, frame.current?.contentWindow ?? null, location.origin, sessionId)) return;
      const data = event.data;
      if (data.type === "ready") {
        if (initializedSession.current === sessionId) return;
        initializedSession.current = sessionId;
        setReady(true);
        post("init", { scope: values.current.scope, theme: "platform", modelOnly: true });
        const row = pendingRestore.current;
        if (row && row.state.page === values.current.page) {
          pendingRestore.current = undefined;
          try {
            restore(row);
          } catch (e) {
            setError(String(e));
          }
        } else if (activeRecord.current) {
          const record = values.current.records.find(r => r.id === activeRecord.current && r.summary !== true);
          if (record)
            try {
              load(record);
            } catch (e) {
              setError(e instanceof Error ? e.message : String(e));
            }
        }
        return;
      }
      if (typeof data.requestId !== "string" || !pending.current.has(data.requestId)) return;
      const action = pending.current.get(data.requestId);
      if (data.type === "snapshot-result" && action === "snapshot") {
        pending.current.delete(data.requestId);
        setSaving(false);
        try {
          const state = checkedLabState(data.state);
          if (state.page !== values.current.page) throw Error("返回快照的页面已变化，请重新保存");
          const row: LocalBlochSnapshot = {
            id: crypto.randomUUID(),
            label:
              values.current.snapshotName.trim().slice(0, 80) ||
              `${state.page === "circuit" ? "电路" : "模型"} · ${state.scene}`,
            createdAt: new Date().toISOString(),
            scope: values.current.scope,
            state,
            modelOnly: true,
          };
          const next = writeLabSnapshots(localStorage, values.current.scope, [...values.current.snapshots, row]);
          setSnapshots(next);
          setSnapshotId(row.id);
          setNotice("已保存到本机浏览器 · 模型快照");
          setError("");
        } catch (e) {
          setError(e instanceof Error ? e.message : String(e));
        }
      } else if (data.type === "ack" && action !== "snapshot") {
        pending.current.delete(data.requestId);
        setSourceBusy(false);
        setNotice(action === "restore" ? "已恢复本地模型快照" : "已载入所选平台记录");
        setError("");
      } else if (data.type === "error") {
        pending.current.delete(data.requestId);
        setSaving(false);
        setSourceBusy(false);
        setError(typeof data.message === "string" ? data.message.slice(0, 300) : "实验台未能完成本次请求");
      }
    };
    window.addEventListener("message", receive);
    return () => {
      window.removeEventListener("message", receive);
      pending.current.clear();
    };
  }, [sessionId]);
  useEffect(() => {
    if (selected?.summary === true) props.loadRecord?.(selected.id);
  }, [recordId, selected?.summary, props.loadRecord]);
  useEffect(() => {
    if (!saving) return;
    const timer = setTimeout(() => {
      for (const [id, type] of pending.current) if (type === "snapshot") pending.current.delete(id);
      setSaving(false);
      setError("模型快照未及时返回，请重试保存");
    }, 8000);
    return () => clearTimeout(timer);
  }, [saving]);
  const requestSnapshot = () => {
    const requestId = crypto.randomUUID();
    pending.current.set(requestId, "snapshot");
    setSaving(true);
    setError("");
    post("snapshot", { requestId });
  };
  const restoreSelected = () => {
    const row = snapshots.find(r => r.id === snapshotId);
    if (!row) return;
    try {
      if (page !== row.state.page) {
        pendingRestore.current = row;
        setPage(row.state.page);
      } else restore(row);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div className="bloch-lab-workspace">
      <nav className="bloch-lab-tabs" aria-label="布洛赫工作区">
        {[
          ["lab", "模型实验台"],
          ["circuit", "电路积木"],
          ["platform", "平台数值回放"],
        ].map(([id, label]) => (
          <button
            key={id}
            aria-pressed={page === id}
            className={page === id ? "active" : ""}
            onClick={() => setPage(id as typeof page)}
          >
            {label}
          </button>
        ))}
      </nav>
      {page === "platform" ? (
        props.legacy
      ) : (
        <>
          <section className="bloch-lab-sources" aria-label="平台记录与本地模型">
            <div className="bloch-lab-source-row">
              <label>
                <span>平台来源记录</span>
                <select
                  aria-label="载入布洛赫平台记录"
                  value={recordId}
                  onChange={e => {
                    setRecordId(e.target.value);
                    setError("");
                  }}
                >
                  <option value="">选择采集或已保存布洛赫模型</option>
                  {records.map(r => (
                    <option key={r.id} value={r.id}>
                      {r.kind === "bloch" ? "模型" : "采集"} · {scienceRecordLabel(r)} · {scienceRecordTimes(r)}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={!ready || !selected || selected.summary === true}
                onClick={() => {
                  if (selected)
                    try {
                      load(selected);
                    } catch (e) {
                      setError(e instanceof Error ? e.message : String(e));
                    }
                }}
              >
                {selected?.summary === true ? "正在读取完整来源…" : "载入记录"}
              </button>
            </div>
            <details className="bloch-lab-snapshots">
              <summary>本地模型快照{snapshots.length ? ` · ${snapshots.length} 份` : ""}</summary>
              <div className="bloch-lab-source-row">
                <label>
                  <span>快照名称</span>
                  <input
                    aria-label="布洛赫快照名称"
                    maxLength={80}
                    value={snapshotName}
                    onChange={e => setSnapshotName(e.target.value)}
                    placeholder="例如 CPMG 参数对照"
                  />
                </label>
                <button disabled={!ready || saving || sourceBusy} onClick={requestSnapshot}>
                  {saving ? "正在保存…" : "保存本地快照"}
                </button>
              </div>
              <div className="bloch-lab-source-row">
                <label>
                  <span>已有模型快照</span>
                  <select aria-label="已有布洛赫快照" value={snapshotId} onChange={e => setSnapshotId(e.target.value)}>
                    <option value="">选择快照</option>
                    {snapshots.map(row => (
                      <option key={row.id} value={row.id}>
                        {row.label} · {new Date(row.createdAt).toLocaleString("zh-CN")}
                      </option>
                    ))}
                  </select>
                </label>
                <button disabled={!ready || !snapshotId} onClick={restoreSelected}>
                  恢复快照
                </button>
                <button
                  disabled={!snapshotId}
                  onClick={() => {
                    try {
                      setSnapshots(
                        writeLabSnapshots(
                          localStorage,
                          props.scope,
                          snapshots.filter(row => row.id !== snapshotId),
                        ),
                      );
                      setSnapshotId("");
                    } catch (e) {
                      setError(String(e));
                    }
                  }}
                >
                  删除快照
                </button>
              </div>
              <p>保存在当前浏览器，按任务区分；仅保存模型设置，不形成实测或校准记录。</p>
            </details>
            {notice && <p role="status">{notice}</p>}
            {error && (
              <p role="alert" className="science-error">
                {error}
              </p>
            )}
          </section>
          <iframe
            key={sessionId}
            ref={frame}
            onLoad={() => post("hello")}
            title={page === "circuit" ? "布洛赫电路积木" : "布洛赫模型实验台"}
            className="bloch-lab-frame"
            src={page === "circuit" ? "/bloch-lab/circuit.html" : "/bloch-lab/index.html"}
            sandbox="allow-scripts allow-same-origin allow-downloads"
          />
          <p className="bloch-lab-footnote">球图是模型演化。平台采集保留原单位与验收状态，在实验台内单独显示。</p>
        </>
      )}
    </div>
  );
}
