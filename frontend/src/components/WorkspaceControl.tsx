import AssistantReply from "./AssistantReply";
import { technicalReplyRequested } from "../lib/assistantReplyPresentation";
import { qualityDecisionPoints } from "../lib/qualityPresentation";
import { ownershipRows } from "../lib/ownershipPresentation";
import {
  attentionQueueItems,
  attentionQueueState,
  attentionWorkflowLabel,
  attentionRowLabel,
} from "../lib/attentionQueuePresentation";
import { useEffect, useRef, useState } from "react";
import type {
  Attention,
  Campaign,
  Configuration,
  Conversation,
  ImportRecord,
  Qubit,
  Scope,
  WorkspaceGateway,
} from "../lib/workspaceGateway";
import {
  attentionCandidate,
  calibrationParameterLabel,
  campaignAction,
  eligibleCampaignResources,
  namespace,
  operationId,
  parameterUnit,
  persist,
  readStored,
  uploadBody,
} from "../lib/workspaceGateway";
import ConversationEvidence from "./ConversationEvidence";
import ConversationReports from "./ConversationReports";
import { reportReceipts } from "../lib/conversationReports";
import { createWorkflowStopGate } from "../lib/workflowStopGate";
import { shouldSendAgentMessage } from "../lib/agentMessageScroll";
import { useAgentMessageScroll } from "../lib/useAgentMessageScroll";
import "./workspace-control.css";
import ChipTopology from "./ChipTopology";
import { isConfirmedExecutionQubit, topologyExecutionTarget } from "../lib/topologyExecutionTarget";
import SignalPaths from "./SignalPaths";
import ConfigurationDiagramEditor from "./ConfigurationDiagramEditor";
import BiasRoutesEditor from "./BiasRoutesEditor";
import PhysicalRoutesEditor from "./PhysicalRoutesEditor";
import type { ChipTopologyData, SignalPath } from "../lib/configurationDiagrams";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const labels: Record<string, string> = {
  draft: "草稿",
  queued: "排队中",
  running: "运行中",
  paused: "已暂停",
  attention: "待处理",
  blocked: "受阻",
  completed: "已完成",
  failed: "失败",
  aborted: "已终止",
  skipped: "已跳过",
  partial: "部分完成",
  open: "待处理",
  deferred: "稍后处理",
  resolved: "已处理",
  parsed: "已读取",
  analyzed: "已提取",
  edited: "已编辑",
  extracted: "已读取",
};
const stateLabel = (s: string) => labels[s] ?? s;
const pretty = (v: unknown) => JSON.stringify(v, null, 2);
const asList = <T,>(v: T[] | { items: T[] }) => (Array.isArray(v) ? v : (v.items ?? []));
export function useWorkspaceCall() {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (fn: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(message(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  return { busy, error, setError, run };
}
async function upload(api: WorkspaceGateway, file: File) {
  const data = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(new Error("文件读取失败"));
    r.readAsDataURL(file);
  });
  return api.write<ImportRecord>("/chip-imports", uploadBody(file.name, data));
}
export function WorkspaceAgent({
  api,
  project,
  active = true,
  selectedWorkflowId,
}: {
  api: WorkspaceGateway;
  project: string;
  active?: boolean;
  selectedWorkflowId?: string;
}) {
  const [scope, setScope] = useState<Scope>({ kind: "workspace" });
  const [scopeOptions, setScopeOptions] = useState<{ id: string; name: string }[]>([]);
  const key = namespace(project, scope);
  const [conversation, setConversation] = useState<Conversation>();
  const [draft, setDraft] = useState("");
  const [attachments, setAttachments] = useState<ImportRecord[]>([]);
  const [pending, setPending] = useState(false);
  const { busy, error, setError, run } = useWorkspaceCall();
  const generation = useRef(0);
  const loadedKey = useRef("");
  const composing = useRef(false);
  const [restoring, setRestoring] = useState(true);
  const [conversationEpoch, setConversationEpoch] = useState(0);
  const scrolling = useAgentMessageScroll(
    {
      session: `${key}:${conversation?.id ?? "new"}:${conversationEpoch}`,
      active,
      ready: !restoring && loadedKey.current === key,
    },
    conversation,
  );
  useEffect(() => {
    let active = true;
    setScopeOptions([]);
    if (scope.kind !== "workspace")
      void api
        .get<{ id: string; name: string }[] | { items: { id: string; name: string }[] }>(
          scope.kind === "campaign" ? "/campaigns" : "/workflows",
        )
        .then(v => {
          if (active) setScopeOptions(Array.isArray(v) ? v : v.items);
        })
        .catch(e => {
          if (active) setError(message(e));
        });
    return () => {
      active = false;
    };
  }, [api, scope.kind]);
  useEffect(() => {
    if (!active || busy) return;
    const gen = ++generation.current;
    if (loadedKey.current !== key) {
      setConversation(undefined);
      setDraft(readStored(key + ":draft", ""));
      setAttachments(readStored(key + ":attachments", []));
      setPending(readStored(key + ":pending", false));
      setError("");
      loadedKey.current = key;
    }
    const id = readStored<string>(key + ":conversation", "");
    setRestoring(Boolean(id));
    if (id)
      void api
        .get<Conversation>(`/conversations/${encodeURIComponent(id)}`)
        .then(v => {
          if (gen === generation.current) {
            setConversation(v);
            persist(key + ":pending", Boolean(v.pending));
            setPending(Boolean(v.pending));
          }
        })
        .catch(e => {
          if (gen === generation.current) setError(message(e));
        })
        .finally(() => {
          if (gen === generation.current) setRestoring(false);
        });
    return () => {
      generation.current++;
    };
  }, [api, key, active]);
  const changeDraft = (text: string) => {
    setDraft(text);
    try {
      persist(key + ":draft", text);
    } catch (e) {
      setError(message(e));
    }
  };
  const send = (intent: "auto" | "discuss" = "auto") =>
    void run(async () => {
      if (!draft.trim() || pending || restoring || (scope.kind !== "workspace" && !scope.id)) return;
      scrolling.followLatest();
      let current = conversation;
      if (!current) {
        current = await api.write<Conversation>("/conversations", { operationId: operationId(), scope });
        persist(key + ":conversation", current.id);
        setConversation(current);
      }
      // Persist before dispatch. A refresh cannot silently resend an execution request.
      persist(key + ":pending", true);
      setPending(true);
      const next = await api.write<Conversation>(`/conversations/${encodeURIComponent(current.id)}/messages`, {
        operationId: operationId(),
        expectedRevision: current.revision,
        message: draft.trim(),
        attachmentIds: attachments.map(i => i.id),
        intent,
        ...(selectedWorkflowId ? { selectedWorkflowId } : {}),
      });
      setConversation(next);
      persist(key + ":pending", Boolean(next.pending));
      setPending(Boolean(next.pending));
      changeDraft("");
      setAttachments([]);
      persist(key + ":attachments", []);
    });
  const reconcile = () =>
    void run(async () => {
      const id = conversation?.id ?? readStored(key + ":conversation", "");
      if (!id) return;
      const next = await api.get<Conversation>(`/conversations/${encodeURIComponent(id)}`);
      setConversation(next);
      persist(key + ":pending", Boolean(next.pending));
      setPending(Boolean(next.pending));
    });
  const newConversation = () => {
    if (busy || pending || restoring) return;
    try {
      persist(key + ":conversation", "");
      persist(key + ":draft", "");
      persist(key + ":attachments", []);
      persist(key + ":pending", false);
      generation.current++;
      setConversation(undefined);
      setDraft("");
      setAttachments([]);
      setPending(false);
      setError("");
      setConversationEpoch(v => v + 1);
      composing.current = false;
    } catch (e) {
      setError(message(e));
    }
  };
  return (
    <main className="wc-page wc-agent">
      <div className="page-heading">
        <div>
          <h1>总 Agent</h1>
        </div>
        <button type="button" className="secondary" disabled={busy || pending || restoring} onClick={newConversation}>
          新对话
        </button>
      </div>
      <details className="wc-conversation-scope">
        <summary>指定讨论范围</summary>
        <div className="wc-toolbar">
          <label>
            会话范围
            <select
              aria-label="会话范围"
              disabled={busy || pending}
              value={scope.kind}
              onChange={e => {
                setScope({ kind: e.target.value as Scope["kind"] });
              }}
            >
              <option value="workspace">工作空间</option>
              <option value="campaign">指定批次</option>
            </select>
          </label>
          {scope.kind !== "workspace" && (
            <label>
              {scope.kind === "campaign" ? "批次" : "工作流"}
              <select
                aria-label={scope.kind === "campaign" ? "会话批次" : "会话工作流"}
                disabled={busy || pending}
                value={scope.id ?? ""}
                onChange={e => setScope({ ...scope, id: e.target.value || undefined })}
              >
                <option value="">{scope.kind === "campaign" ? "选择批次" : "选择工作流"}</option>
                {scopeOptions.map(item => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </details>
      <div className="wc-message-region">
        <div
          className="wc-messages"
          ref={scrolling.viewportRef}
          onScroll={scrolling.onScroll}
          role="log"
          aria-label="总 Agent 对话"
          aria-live="polite"
          aria-busy={restoring}
          tabIndex={0}
        >
          <div ref={scrolling.contentRef} className="wc-message-content">
            {conversation?.messages.map((m, index, history) => (
              <article key={m.id} className={`wc-message ${m.role}`}>
                <strong>{m.role === "user" ? "你" : "总 Agent"}</strong>
                {m.role === "assistant" ? (
                  <AssistantReply text={m.content} technical={technicalReplyRequested(history, index)} />
                ) : (
                  <div>{m.content}</div>
                )}
                {m.role === "assistant" && (
                  <>
                    <ConversationEvidence items={m.inspections} />
                    <ConversationReports api={api} value={m} />
                    {typeof m.analysisMessage === "string" &&
                      m.analysisMessage.trim() &&
                      m.analysisMessage.trim() !== m.content.trim() && (
                        <details className="wc-followup-analysis">
                          <summary>后续分析</summary>
                          <AssistantReply
                            text={m.analysisMessage}
                            technical={technicalReplyRequested(history, index)}
                          />
                        </details>
                      )}
                  </>
                )}
                <small>{new Date(m.createdAt).toLocaleString("zh-CN")}</small>
              </article>
            ))}
            {conversation && !conversation.messages.some(m => reportReceipts(m).length > 0) && (
              <ConversationReports api={api} value={conversation} />
            )}{" "}
            {conversation?.proposals?.length ? (
              <details>
                <summary>建议操作</summary>
                <pre>{pretty(conversation.proposals)}</pre>
              </details>
            ) : null}
            {conversation?.toolResults?.length ? (
              <details>
                <summary>操作回执</summary>
                <pre>{pretty(conversation.toolResults)}</pre>
              </details>
            ) : null}
          </div>
        </div>
        {scrolling.showLatest && (
          <button type="button" className="secondary wc-latest-message" onClick={scrolling.followLatest}>
            ↓ 最新消息
          </button>
        )}
      </div>
      <div className="wc-composer">
        <div className="wc-agent-status">
          {conversation?.error && (
            <p role="alert" className="wc-error">
              {conversation.error}
            </p>
          )}
          {error && (
            <p role="alert" className="wc-error">
              {error}
            </p>
          )}
          {pending && (
            <p role="status">
              等待回执
              <button className="secondary" disabled={busy || restoring} onClick={reconcile}>
                查询回执
              </button>
            </p>
          )}
        </div>
        <textarea
          aria-label="总 Agent 消息"
          placeholder="发送消息…"
          value={draft}
          onChange={e => changeDraft(e.target.value)}
          disabled={busy || pending || restoring}
          maxLength={20000}
          onCompositionStart={() => {
            composing.current = true;
          }}
          onCompositionEnd={() => {
            composing.current = false;
          }}
          onKeyDown={e => {
            if (shouldSendAgentMessage(e.nativeEvent, composing.current)) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="wc-toolbar">
          <label className="wc-upload">
            添加资料
            <input
              type="file"
              accept=".pdf,.pptx,.docx,.xlsx,.png,.jpg,.jpeg,.bmp,.tif,.tiff"
              disabled={busy || pending || restoring}
              onChange={e => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file)
                  void run(async () => {
                    const item = await upload(api, file);
                    const next = [...attachments, item];
                    setAttachments(next);
                    persist(key + ":attachments", next);
                  });
              }}
            />
          </label>
          {attachments.map(a => (
            <span className="wc-agent-attachment" key={a.id}>
              {a.filename}
              <button
                aria-label={`移除 ${a.filename}`}
                disabled={busy || pending || restoring}
                onClick={() => {
                  const next = attachments.filter(i => i.id !== a.id);
                  setAttachments(next);
                  persist(key + ":attachments", next);
                }}
              >
                ×
              </button>
            </span>
          ))}
          <button
            className="primary"
            disabled={busy || pending || restoring || !draft.trim() || (scope.kind !== "workspace" && !scope.id)}
            onClick={() => send()}
          >
            发送
          </button>
        </div>
      </div>
    </main>
  );
}
function Issues({ items }: { items?: unknown[] }) {
  return items?.length ? (
    <section className="wc-issues">
      <h3>待核对项</h3>
      {items.map((i, n) => (
        <p key={n}>
          {typeof i === "string"
            ? i
            : i && typeof i === "object"
              ? String((i as Record<string, unknown>).message ?? (i as Record<string, unknown>).detail ?? pretty(i))
              : String(i)}
        </p>
      ))}
    </section>
  ) : null;
}
function ParameterField({ name, value, onChange }: { name: string; value: unknown; onChange: (v: unknown) => void }) {
  const object =
    value !== null && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
  const raw = object?.value ?? value;
  const unit = String(object?.unit ?? parameterUnit(name));
  return (
    <label title={name}>
      {calibrationParameterLabel(name)}
      {unit && ` (${unit})`}
      <input
        value={typeof raw === "object" ? pretty(raw) : String(raw ?? "")}
        type={typeof raw === "number" ? "number" : "text"}
        step="any"
        onChange={e => {
          const next = typeof raw === "number" ? (e.target.value === "" ? "" : Number(e.target.value)) : e.target.value;
          onChange(object ? { ...object, value: next } : next);
        }}
      />
    </label>
  );
}
function QubitEditor({
  qubit,
  onChange,
  onRemove,
}: {
  qubit: Qubit;
  onChange: (q: Qubit) => void;
  onRemove: () => void;
}) {
  const [parameter, setParameter] = useState("");
  const edit = (next: Qubit, field: string) => {
    const old =
      qubit.provenance && typeof qubit.provenance === "object" ? (qubit.provenance as Record<string, unknown>) : {};
    onChange({
      ...next,
      provenance: {
        ...old,
        [field]: {
          kind: "manual",
          sourceId: "workspace-editor",
          location: field,
          original:
            old[field] && typeof old[field] === "object" && (old[field] as Record<string, unknown>).kind === "manual"
              ? (old[field] as Record<string, unknown>).original
              : old[field],
        },
      },
    });
  };
  return (
    <fieldset className="wc-qubit">
      <legend>
        {qubit.label || qubit.id || "新比特"}
        {qubit.frequencyAlias && <small> · 频序 {qubit.frequencyAlias}</small>}
      </legend>
      <div className="wc-grid">
        <label>
          频序别名（只读）
          <input readOnly value={qubit.frequencyAlias ?? "尚未生成"} />
        </label>
        {(["id", "label", "physicalId", "busId"] as const).map(k => (
          <label key={k}>
            {{ id: "逻辑比特 ID", label: "显示名称", physicalId: "物理比特 ID", busId: "总线 ID" }[k]}
            <input value={qubit[k] ?? ""} onChange={e => edit({ ...qubit, [k]: e.target.value }, k)} />
          </label>
        ))}
        <label>
          身份核对
          <select
            aria-label="身份核对"
            value={qubit.identityStatus ?? "unresolved"}
            onChange={e => edit({ ...qubit, identityStatus: e.target.value }, "identityStatus")}
          >
            <option value="unresolved">待核对</option>
            <option value="confirmed">已人工确认</option>
          </select>
        </label>
        {Object.entries(qubit.parameters ?? {}).map(([k, v]) => (
          <ParameterField
            key={k}
            name={k}
            value={v}
            onChange={next => edit({ ...qubit, parameters: { ...qubit.parameters, [k]: next } }, k)}
          />
        ))}
      </div>
      <Issues items={qubit.issueMessages ?? qubit.issues} />
      <div className="wc-toolbar">
        <input
          aria-label="新参数名称（带单位后缀）"
          placeholder="参数名，例如 drive_hz"
          value={parameter}
          onChange={e => setParameter(e.target.value)}
        />
        <button
          type="button"
          className="secondary"
          disabled={!parameter.trim()}
          onClick={() => {
            onChange({ ...qubit, parameters: { ...qubit.parameters, [parameter.trim()]: 0 } });
            setParameter("");
          }}
        >
          添加参数
        </button>
        <button type="button" className="secondary" onClick={onRemove}>
          移除此比特
        </button>
      </div>
      {qubit.provenance ? (
        <details>
          <summary>字段来源</summary>
          <dl className="wc-provenance">
            {Object.entries(qubit.provenance as Record<string, unknown>).map(([field, value]) => {
              const source = value && typeof value === "object" ? (value as Record<string, unknown>) : {};
              return (
                <div key={field}>
                  <dt>{field}</dt>
                  <dd>
                    {(
                      {
                        document: "文档",
                        inferred: "推断",
                        default: "默认",
                        calibrated: "已校准",
                        manual: "人工编辑",
                      } as Record<string, string>
                    )[String(source.kind)] ?? String(source.kind ?? "待核对")}{" "}
                    · {String(source.sourceId ?? "")} · {String(source.location ?? "")}
                  </dd>
                </div>
              );
            })}
          </dl>
          <details>
            <summary>来源原始记录</summary>
            <pre>{pretty(qubit.provenance)}</pre>
          </details>
        </details>
      ) : null}
    </fieldset>
  );
}
const emptyConfig = (): Configuration => ({
  id: "",
  revision: 0,
  name: "新芯片",
  qubits: [],
  issues: [],
  versions: [],
});
const emptyDeployment = (): Configuration => ({
  id: "",
  revision: 0,
  name: "新接线",
  machine: "",
  instrument: { id: "CeyearStationF8", host: "", port: 7110, address: "" },
  routes: {},
  wiringConfirmed: false,
  versions: [],
});
export function ChipWiring({ api, active = true }: { api: WorkspaceGateway; active?: boolean }) {
  const [chips, setChips] = useState<Configuration[]>([]);
  const [deployments, setDeployments] = useState<Configuration[]>([]);
  const [imports, setImports] = useState<ImportRecord[]>([]);
  const [draft, updateDraft] = useState<Configuration>(emptyConfig);
  const [deployment, updateDeployment] = useState<Configuration>(emptyDeployment);
  const [source, updateSource] = useState<ImportRecord>();
  const [tab, updateTab] = useState<"chip" | "wiring">("chip");
  // The refs are updated in the input event, before React renders. Publishing
  // through a stale button callback must still see the latest unsaved edit.
  const currentDraft = useRef(draft),
    currentDeployment = useRef(deployment),
    currentSource = useRef(source),
    currentTab = useRef(tab);
  const savedDraft = useRef(JSON.stringify(draft)),
    savedDeployment = useRef(JSON.stringify(deployment));
  const setDraft = (next: Configuration) => {
    currentDraft.current = next;
    updateDraft(next);
  };
  const setDeployment = (next: Configuration) => {
    currentDeployment.current = next;
    updateDeployment(next);
  };
  const setSource = (next: ImportRecord | undefined) => {
    currentSource.current = next;
    updateSource(next);
  };
  const setTab = (next: "chip" | "wiring") => {
    currentTab.current = next;
    updateTab(next);
  };
  const acceptDraft = (next: Configuration) => {
    savedDraft.current = JSON.stringify(next);
    setDraft(next);
  };
  const acceptDeployment = (next: Configuration) => {
    savedDeployment.current = JSON.stringify(next);
    setDeployment(next);
  };
  const hasUnsavedChanges =
    JSON.stringify(tab === "chip" ? draft : deployment) !==
    (tab === "chip" ? savedDraft.current : savedDeployment.current);
  const { busy, error, run } = useWorkspaceCall();
  const load = async () => {
    const values = await Promise.all([
      api.get<Configuration[] | { items: Configuration[] }>("/chips"),
      api.get<Configuration[] | { items: Configuration[] }>("/deployments"),
      api.get<ImportRecord[] | { items: ImportRecord[] }>("/chip-imports"),
    ]);
    setChips(asList(values[0]));
    setDeployments(asList(values[1]));
    setImports(asList(values[2]));
  };
  useEffect(() => {
    if (active) void run(load);
  }, [api, active]);
  const showImport = (item: ImportRecord) => {
    setSource(item);
    if (item.draft) setDraft({ ...emptyConfig(), ...item.draft, id: "", revision: 0 });
    setTab("chip");
  };
  const save = () =>
    void run(async () => {
      const selected = currentTab.current;
      if (selected === "chip") {
        const snapshot = currentDraft.current;
        const imported = currentSource.current;
        if (imported) {
          const updated = await api.write<ImportRecord>(
            `/chip-imports/${encodeURIComponent(imported.id)}`,
            { operationId: operationId(), expectedRevision: imported.revision, draft: snapshot },
            "PATCH",
          );
          if (currentSource.current === imported) setSource(updated);
        }
        const next = await api.write<Configuration>("/chips", {
          operationId: operationId(),
          expectedRevision: snapshot.revision,
          draft: snapshot,
        });
        if (currentDraft.current === snapshot) acceptDraft(next);
      } else {
        const snapshot = currentDeployment.current;
        const next = await api.write<Configuration>("/deployments", {
          operationId: operationId(),
          expectedRevision: snapshot.revision,
          draft: snapshot,
        });
        if (currentDeployment.current === snapshot) acceptDeployment(next);
      }
      await load();
    });
  const publish = () =>
    void run(async () => {
      const selected = currentTab.current;
      const entity = selected === "chip" ? currentDraft.current : currentDeployment.current;
      const saved = selected === "chip" ? savedDraft.current : savedDeployment.current;
      if (!entity.id || JSON.stringify(entity) !== saved) throw new Error("请先保存草稿。");
      const endpoint = `/${selected === "chip" ? "chips" : "deployments"}/${encodeURIComponent(entity.id)}`;
      await api.write(`${endpoint}/publish`, { operationId: operationId(), expectedRevision: entity.revision });
      const next = await api.get<Configuration>(endpoint);
      if (selected === "chip") {
        if (currentDraft.current === entity) acceptDraft(next);
      } else if (currentDeployment.current === entity) acceptDeployment(next);
      await load();
    });
  return (
    <main className="wc-page">
      <div className="page-heading">
        <div>
          <h1>设备与芯片</h1>
        </div>
        <button className="secondary" disabled={busy} onClick={() => void run(load)}>
          刷新
        </button>
      </div>
      {error && (
        <p role="alert" className="wc-error">
          {error}
        </p>
      )}
      <div className="wc-toolbar">
        <button className={tab === "chip" ? "primary" : "secondary"} onClick={() => setTab("chip")}>
          芯片配置
        </button>
        <button className={tab === "wiring" ? "primary" : "secondary"} onClick={() => setTab("wiring")}>
          仪器接线
        </button>
        <label className="wc-upload">
          导入资料
          <input
            type="file"
            accept=".pdf,.pptx,.docx,.xlsx,.png,.jpg,.jpeg,.bmp,.tif,.tiff"
            disabled={busy}
            onChange={e => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file)
                void run(async () => {
                  const imported = await upload(api, file);
                  showImport(imported);
                  await load();
                });
            }}
          />
        </label>
      </div>
      <div className="wc-config-layout">
        <aside className="wc-card">
          <h3>资料</h3>
          {imports.map(i => (
            <button
              className="wc-list-item"
              key={i.id}
              disabled={busy}
              onClick={() =>
                void run(async () =>
                  showImport(await api.get<ImportRecord>(`/chip-imports/${encodeURIComponent(i.id)}`)),
                )
              }
            >
              {i.filename ?? "导入资料"}
              <small>{stateLabel(i.status ?? "parsed")}</small>
            </button>
          ))}
          <h3>{tab === "chip" ? "芯片" : "接线"}</h3>
          {(tab === "chip" ? chips : deployments).map(c => (
            <button
              key={c.id}
              className="wc-list-item"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const next = await api.get<Configuration>(
                    `/${tab === "chip" ? "chips" : "deployments"}/${encodeURIComponent(c.id)}`,
                  );
                  if (tab === "chip") {
                    acceptDraft(next);
                    setSource(undefined);
                  } else acceptDeployment(next);
                })
              }
            >
              {c.name}
              <small>
                版本 {c.revision} · 已发布 {c.versions?.length ?? 0}
              </small>
            </button>
          ))}
          <button
            className="secondary"
            disabled={busy}
            onClick={() => {
              if (tab === "chip") {
                setDraft(emptyConfig());
                setSource(undefined);
              } else setDeployment(emptyDeployment());
            }}
          >
            新建{tab === "chip" ? "芯片" : "接线"}
          </button>
        </aside>
        <section className="wc-card">
          <fieldset disabled={busy} className="wc-fields">
            {tab === "chip" ? (
              <>
                <label>
                  芯片名称
                  <input value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} />
                </label>
                {source && (
                  <div className="wc-toolbar">
                    <span>来源：{source.filename}</span>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() =>
                        void run(async () => {
                          const next = await api.write<ImportRecord>(
                            `/chip-imports/${encodeURIComponent(source.id)}/analyze`,
                            { operationId: operationId(), expectedRevision: source.revision },
                          );
                          showImport(next);
                          await load();
                        })
                      }
                    >
                      提取配置
                    </button>
                  </div>
                )}
                <Issues items={source?.issues} />
                <Issues items={draft.issues} />
                <ChipTopology
                  key={draft.id || source?.id || "new-chip"}
                  scope={`${draft.id}:${draft.revision}`}
                  topology={draft.topology}
                  qubits={draft.qubits}
                  disabled={busy}
                />
                <ConfigurationDiagramEditor
                  key={`topology:${draft.id}:${draft.revision}`}
                  kind="topology"
                  scope={`${draft.id}:${draft.revision}:${source?.id ?? "new"}`}
                  resources={draft.qubits ?? []}
                  value={draft.topology}
                  onChange={topology => setDraft({ ...draft, topology: topology as ChipTopologyData })}
                />
                {draft.qubits?.map((q, i) => (
                  <QubitEditor
                    key={i}
                    qubit={q}
                    onChange={next =>
                      setDraft({ ...draft, qubits: draft.qubits?.map((old, n) => (n === i ? next : old)) })
                    }
                    onRemove={() => setDraft({ ...draft, qubits: draft.qubits?.filter((_, n) => n !== i) })}
                  />
                ))}
                <button
                  type="button"
                  className="secondary"
                  onClick={() =>
                    setDraft({
                      ...draft,
                      qubits: [
                        ...(draft.qubits ?? []),
                        { id: "", label: "", physicalId: "", busId: "", identityStatus: "unresolved", parameters: {} },
                      ],
                    })
                  }
                >
                  添加比特
                </button>
                {source?.blocks ? (
                  <details>
                    <summary>提取原文与位置</summary>
                    <pre>{pretty(source.blocks)}</pre>
                  </details>
                ) : null}
                {source?.analysisSummary ? (
                  <details>
                    <summary>提取诊断</summary>
                    <pre>{pretty(source.analysisSummary)}</pre>
                  </details>
                ) : null}
              </>
            ) : (
              <>
                <div className="wc-grid">
                  {(["name", "machine"] as const).map(k => (
                    <label key={k}>
                      {{ name: "接线名称", machine: "机器" }[k]}
                      <input
                        value={deployment[k] ?? ""}
                        onChange={e => setDeployment({ ...deployment, [k]: e.target.value })}
                      />
                    </label>
                  ))}
                </div>
                <fieldset className="wc-qubit">
                  <legend>仪器连接</legend>
                  <div className="wc-grid">
                    {["id", "host", "port", "address"].map(k => (
                      <label key={k}>
                        {{ id: "仪器类型 ID", host: "主机地址", port: "端口", address: "仪器地址" }[k]}
                        <input
                          type={k === "port" ? "number" : "text"}
                          min={k === "port" ? 1 : undefined}
                          max={k === "port" ? 65535 : undefined}
                          value={String(deployment.instrument?.[k] ?? "")}
                          onChange={e => {
                            const instrument = {
                              ...deployment.instrument,
                              [k]: k === "port" ? Number(e.target.value) : e.target.value,
                            };
                            if (k === "host" || k === "port")
                              instrument.address = `TCPIP::${instrument.host ?? ""}::${instrument.port ?? 7110}::SOCKET`;
                            setDeployment({ ...deployment, instrument });
                          }}
                        />
                      </label>
                    ))}
                  </div>
                </fieldset>
                <Issues items={deployment.issues} />
                <SignalPaths
                  key={deployment.id || "new-deployment"}
                  scope={`${deployment.id}:${deployment.revision}`}
                  paths={deployment.signalPaths}
                />
                <ConfigurationDiagramEditor
                  key={`paths:${deployment.id}:${deployment.revision}`}
                  kind="signalPaths"
                  scope={`${deployment.id}:${deployment.revision}`}
                  value={deployment.signalPaths}
                  onChange={signalPaths => setDeployment({ ...deployment, signalPaths: signalPaths as SignalPath[] })}
                />
                <PhysicalRoutesEditor
                  key={`physical:${deployment.id}:${deployment.revision}`}
                  routes={deployment.routes}
                  onChange={routes => setDeployment({ ...deployment, routes })}
                />
                <BiasRoutesEditor key={deployment.id} deployment={deployment} onChange={setDeployment} />
                <label className="wc-check">
                  <input
                    type="checkbox"
                    checked={deployment.wiringConfirmed ?? false}
                    onChange={e => setDeployment({ ...deployment, wiringConfirmed: e.target.checked })}
                  />
                  已逐项核对上述实际接线
                </label>
              </>
            )}
          </fieldset>
          <div className="wc-toolbar">
            <button className="primary" disabled={busy} onClick={save}>
              {busy ? "处理中…" : "保存草稿"}
            </button>
            <button
              className="secondary"
              disabled={busy || hasUnsavedChanges || !(tab === "chip" ? draft : deployment).id}
              title={hasUnsavedChanges ? "请先保存草稿" : undefined}
              onClick={publish}
            >
              发布当前配置
            </button>
          </div>
          <details>
            <summary>版本与高级信息</summary>
            <pre>{pretty(tab === "chip" ? draft : deployment)}</pre>
          </details>
        </section>
      </div>
    </main>
  );
}
export function Campaigns({
  api,
  onOpenWorkflow,
  active = true,
}: {
  api: WorkspaceGateway;
  onOpenWorkflow: (id: string) => void;
  active?: boolean;
}) {
  const [items, setItems] = useState<Campaign[]>([]);
  const [selected, setSelected] = useState<Campaign>();
  const [chips, setChips] = useState<Configuration[]>([]);
  const [deployments, setDeployments] = useState<Configuration[]>([]);
  const [name, setName] = useState("");
  const [chipVersionId, setChip] = useState("");
  const [deploymentVersionId, setDeployment] = useState("");
  const [resourceIds, setResources] = useState<string[]>([]);
  const { busy, error, setError, run } = useWorkspaceCall();
  const stopGate = useRef(createWorkflowStopGate()).current;
  const [, refreshStop] = useState(0);
  const load = async () => {
    const values = await Promise.all([
      api.get<Campaign[] | { items: Campaign[] }>("/campaigns"),
      api.get<Configuration[] | { items: Configuration[] }>("/chips"),
      api.get<Configuration[] | { items: Configuration[] }>("/deployments"),
    ]);
    const campaigns = asList(values[0]);
    setItems(campaigns);
    setChips(asList(values[1]));
    setDeployments(asList(values[2]));
    setSelected(old => (old ? (campaigns.find(i => i.id === old.id) ?? old) : undefined));
  };
  useEffect(() => {
    if (!active) return;
    void run(load);
    const timer = setInterval(() => {
      void api
        .get<Campaign[] | { items: Campaign[] }>("/campaigns")
        .then(v => {
          const campaigns = asList(v);
          setItems(campaigns);
          setSelected(old => (old ? (campaigns.find(i => i.id === old.id) ?? old) : undefined));
        })
        .catch(() => {});
    }, 15000);
    return () => clearInterval(timer);
  }, [api, active]);
  const chip = chips.flatMap(c => c.versions ?? []).find(v => v.id === chipVersionId);
  const confirmedResource = (id: string) =>
    chip?.qubits?.filter(q => q.id === id).length === 1 &&
    isConfirmedExecutionQubit(chip.qubits.find(q => q.id === id));
  const validTargets = resourceIds.length > 0 && resourceIds.every(confirmedResource);
  const selectResource = (id: string, checked: boolean) => {
    if (busy) return;
    if (checked && !confirmedResource(id)) {
      setError("此编号的实测身份尚未确认或不属于当前芯片版本，仅供浏览。");
      return;
    }
    setError("");
    setResources(old => (checked ? (old.includes(id) ? old : [...old, id]) : old.filter(value => value !== id)));
  };
  const act = (campaign: Campaign, action: string, resources?: string[]) => {
    const stopping = action === "pause" || action === "abort";
    const stop = stopping ? stopGate.begin(campaign.id, action) : undefined;
    if (stopping && !stop) return;
    const execute = async () => {
      const next = await api.write<Campaign>(
        `/campaigns/${encodeURIComponent(campaign.id)}/actions`,
        campaignAction(campaign, action, resources),
      );
      setSelected(next);
      await load();
    };
    if (!stop) {
      void run(execute);
      return;
    }
    refreshStop(v => v + 1);
    setError("");
    void execute()
      .catch(cause => {
        if (stopGate.owns(stop)) setError(message(cause));
      })
      .finally(() => {
        if (stopGate.finish(stop)) refreshStop(v => v + 1);
      });
  };
  const controls = (campaign: Campaign, resources?: string[]) => (
    <div className="wc-toolbar">
      {[
        ["start", "启动"],
        ["pause", "暂停"],
        ["resume", "继续"],
        ["abort", "终止"],
        ["skip", "跳过"],
      ].map(([a, l]) => (
        <button
          key={a}
          className={a === "start" ? "primary" : "secondary"}
          disabled={
            (a === "pause"
              ? Boolean(stopGate.current(campaign.id))
              : a === "abort"
                ? stopGate.current(campaign.id)?.action === "abort"
                : busy || Boolean(stopGate.current(campaign.id))) ||
            !eligibleCampaignResources(campaign, a, resources).length
          }
          onClick={() => {
            const eligible = eligibleCampaignResources(campaign, a, resources);
            act(campaign, a, resources ?? (eligible.length === campaign.resourceIds.length ? undefined : eligible));
          }}
        >
          {resources ? "" : "全部"}
          {l}
        </button>
      ))}
    </div>
  );
  return (
    <main className="wc-page">
      <div className="page-heading">
        <div>
          <h1>多比特任务</h1>
        </div>
        <button className="secondary" disabled={busy} onClick={() => void run(load)}>
          刷新
        </button>
      </div>
      {error && (
        <p className="wc-error" role="alert">
          {error}
        </p>
      )}
      <details className="wc-card">
        <summary>手动安排多个比特</summary>
        <h2>新建任务组</h2>
        <form
          onSubmit={e => {
            e.preventDefault();
            if (!validTargets) {
              setError("请选择当前芯片版本中已确认实测身份的比特");
              return;
            }
            void run(async () => {
              const next = await api.write<Campaign>("/campaigns", {
                operationId: operationId(),
                name,
                chipVersionId,
                deploymentVersionId,
                resourceIds,
                coverage: "full",
              });
              setSelected(next);
              await load();
            });
          }}
        >
          <fieldset disabled={busy} className="wc-fields">
            <div className="wc-grid">
              <label>
                任务组名称
                <input required value={name} onChange={e => setName(e.target.value)} />
              </label>
              <label>
                芯片版本
                <select
                  aria-label="芯片版本"
                  required
                  value={chipVersionId}
                  onChange={e => {
                    setChip(e.target.value);
                    setResources([]);
                  }}
                >
                  <option value="">选择版本</option>
                  {chips.flatMap(
                    c =>
                      c.versions?.map((v, n) => (
                        <option value={v.id} key={v.id}>
                          {c.name} · 发布 {n + 1}
                        </option>
                      )) ?? [],
                  )}
                </select>
              </label>
              <label>
                接线版本
                <select
                  aria-label="接线版本"
                  required
                  value={deploymentVersionId}
                  onChange={e => setDeployment(e.target.value)}
                >
                  <option value="">选择版本</option>
                  {deployments.flatMap(
                    c =>
                      c.versions?.map((v, n) => (
                        <option value={v.id} key={v.id}>
                          {c.name} · 发布 {n + 1}
                        </option>
                      )) ?? [],
                  )}
                </select>
              </label>
            </div>
            <ChipTopology
              key={chipVersionId}
              scope={chipVersionId}
              topology={chip?.topology}
              qubits={chip?.qubits}
              disabled={busy}
              onSelect={id => {
                const target = topologyExecutionTarget(chip?.topology, chip?.qubits ?? [], id);
                if (target.resourceId) selectResource(target.resourceId, true);
                else setError(target.reason ?? "此比特仅供浏览");
              }}
            />
            <p className="cd-note">点图查看单个比特；已确认的实验对象会加入下方多选列表，可分别取消。</p>
            <div className="wc-toolbar">
              {chip?.qubits?.map(q => (
                <label key={q.id} className="wc-check">
                  <input
                    type="checkbox"
                    checked={resourceIds.includes(q.id)}
                    disabled={!confirmedResource(q.id)}
                    onChange={e => selectResource(q.id, e.target.checked)}
                  />
                  {q.label || q.id}
                  {confirmedResource(q.id) ? "" : " · 实测身份待核实"}
                </label>
              ))}
            </div>
            <button
              className="primary"
              disabled={!name.trim() || !validTargets || !chipVersionId || !deploymentVersionId}
            >
              创建任务组
            </button>
          </fieldset>
        </form>
      </details>
      <section className="wc-card">
        <h2>任务组</h2>
        {!items.length && <p>暂无任务</p>}
        {items.map(c => (
          <button
            className="wc-list-item"
            key={c.id}
            disabled={busy}
            onClick={() =>
              void run(async () => setSelected(await api.get<Campaign>(`/campaigns/${encodeURIComponent(c.id)}`)))
            }
          >
            {c.name}
            <small>
              {stateLabel(c.state)} · {c.children?.length ?? c.resourceIds.length} 比特
            </small>
          </button>
        ))}
      </section>
      {selected && (
        <section className="wc-card">
          <div className="wc-toolbar">
            <h2>{selected.name}</h2>
            <span>{stateLabel(selected.state)}</span>
          </div>
          {controls(selected)}
          <div className="wc-table-scroll">
            <table className="rp-table">
              <thead>
                <tr>
                  <th>比特</th>
                  <th>状态</th>
                  <th>当前步骤</th>
                  <th>独立验证</th>
                  <th>比特操作</th>
                </tr>
              </thead>
              <tbody>
                {selected.children?.map(c => (
                  <tr key={c.resourceId}>
                    <td>
                      {c.resourceId}
                      {c.workflowId && (
                        <button className="wc-text-button" onClick={() => onOpenWorkflow(c.workflowId)}>
                          查看工作流
                        </button>
                      )}
                    </td>
                    <td>
                      {stateLabel(c.status)}
                      {c.error ? (
                        <p className="wc-error">{typeof c.error === "string" ? c.error : pretty(c.error)}</p>
                      ) : null}
                    </td>
                    <td>{c.currentStep ?? "—"}</td>
                    <td>
                      {c.verifiedCount ?? 0} / {c.totalCount ?? 0}
                    </td>
                    <td>{controls(selected, [c.resourceId])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details>
            <summary>冻结版本与高级信息</summary>
            <pre>
              {pretty({
                id: selected.id,
                revision: selected.revision,
                chipVersionId: selected.chipVersionId,
                deploymentVersionId: selected.deploymentVersionId,
              })}
            </pre>
          </details>
        </section>
      )}
    </main>
  );
}
export function AttentionQueue({
  api,
  project,
  onOpenWorkflow,
}: {
  api: WorkspaceGateway;
  project: string;
  onOpenWorkflow?: (id: string) => void;
}) {
  const storageKey = namespace(project, { kind: "workspace" }) + ":attentionSeen";
  const [items, setItems] = useState<Attention[]>([]);
  const [active, setActive] = useState<Attention>();
  const [listOpen, setListOpen] = useState(false);
  const seen = useRef<Record<string, number>>(readStored(storageKey, {}));
  const activeRef = useRef<Attention | undefined>(undefined);
  const panel = useRef<HTMLElement>(null);
  const { busy, error, run } = useWorkspaceCall();
  const accept = (next: Attention[]) => {
    setItems(next);
    if (activeRef.current) {
      const current = next.find(i => i.id === activeRef.current?.id && i.state !== "resolved");
      activeRef.current = current;
      setActive(current);
    }
    if (!activeRef.current) {
      const item = attentionCandidate(next, seen.current);
      if (item) {
        activeRef.current = item;
        setActive(item);
        seen.current[item.id] = item.revision;
        try {
          persist(storageKey, seen.current);
        } catch {
          /* Server remains authoritative for item state. */
        }
      }
    }
  };
  useEffect(() => {
    let live = true;
    seen.current = readStored(storageKey, {});
    const load = () =>
      void api
        .get<Attention[] | { items: Attention[] }>("/attention-items")
        .then(v => {
          if (live) accept(asList(v));
        })
        .catch(() => {});
    load();
    const timer = setInterval(load, 15000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [api, storageKey]);
  const open = Boolean(active || listOpen);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const trap = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        e.preventDefault();
        return;
      }
      if (e.key !== "Tab") return;
      const elements = panel.current?.querySelectorAll<HTMLElement>(
        'button:not(:disabled), a[href], input, select, textarea, summary, [tabindex="0"]',
      );
      if (!elements?.length) {
        e.preventDefault();
        return;
      }
      const first = elements[0],
        last = elements[elements.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", trap, true);
    return () => {
      document.removeEventListener("keydown", trap, true);
      previous?.focus();
    };
  }, [open]);
  const act = (item: Attention, action: string) =>
    void run(async () => {
      await api.write(`/attention-items/${encodeURIComponent(item.id)}/actions`, {
        operationId: operationId(),
        expectedRevision: item.revision,
        action,
      });
      if (action === "open_workflow" && item.workflowId) {
        setListOpen(false);
        onOpenWorkflow?.(item.workflowId);
      }
      activeRef.current = undefined;
      setActive(undefined);
      accept(asList(await api.get<Attention[] | { items: Attention[] }>("/attention-items")));
    });
  const checks = ownershipRows(active?.ownershipCheck);
  const unresolved = attentionQueueItems(items);
  return (
    <>
      <button className="secondary wc-attention-badge" onClick={() => setListOpen(true)}>
        待处理 {unresolved.length}
      </button>
      {open && (
        <div className="wc-attention-backdrop">
          <section
            ref={panel}
            tabIndex={-1}
            className="wc-attention-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="attention-heading"
          >
            <h2 id="attention-heading">{active ? attentionWorkflowLabel(active, unresolved) : "人工处理队列"}</h2>
            {active && <p className="wc-muted">{active.title}</p>}
            {error && (
              <p role="alert" className="wc-error">
                {error}
              </p>
            )}
            {active ? (
              <>
                {qualityDecisionPoints(active.message, active.rabiFitEvidence).map((line, index) => (
                  <p key={index}>{line}</p>
                ))}
                {active.recommendation && <p>建议：{active.recommendation}</p>}
                <div className="wc-muted">
                  {active.scope === "device" ? "共享设备" : "单比特任务"} ·{" "}
                  {active.severity === "error" ? "错误" : "提醒"}
                </div>
                <details>
                  <summary>原始说明与任务信息</summary>
                  <p>{active.message}</p>
                  {checks.length > 0 && (
                    <dl aria-label="设备占用核查详情">
                      {checks.map(([key, value]) => (
                        <div key={key}>
                          <dt>{key}</dt>
                          <dd>{value}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  <pre>
                    {pretty({
                      workflowId: active.workflowId,
                      campaignId: active.campaignId,
                      nodeId: active.nodeId,
                      revision: active.revision,
                    })}
                  </pre>
                </details>
                <div className="wc-toolbar">
                  {active.actions
                    .filter(a => a.id !== "defer")
                    .map(a => (
                      <button key={a.id} className="primary" disabled={busy} onClick={() => act(active, a.id)}>
                        {a.label}
                      </button>
                    ))}
                  <button className="secondary" disabled={busy} onClick={() => act(active, "defer")}>
                    稍后处理
                  </button>
                </div>
              </>
            ) : (
              <>
                {unresolved.length ? (
                  unresolved.map(i => (
                    <button
                      key={i.id}
                      className="wc-list-item"
                      aria-label={attentionRowLabel(i, unresolved)}
                      onClick={() => {
                        activeRef.current = i;
                        setActive(i);
                        seen.current[i.id] = i.revision;
                        try {
                          persist(storageKey, seen.current);
                        } catch {}
                      }}
                    >
                      <span>{attentionWorkflowLabel(i, unresolved)}</span>
                      <small>
                        {i.title} · {attentionQueueState(i.state)}
                      </small>
                    </button>
                  ))
                ) : (
                  <p>暂无待处理项</p>
                )}
                <button className="secondary" onClick={() => setListOpen(false)}>
                  关闭队列
                </button>
              </>
            )}
          </section>
        </div>
      )}
    </>
  );
}
