import type { Conversation, WorkspaceGateway } from "./workspaceGateway.ts";
import { namespace, operationId } from "./workspaceGateway.ts";
export interface WorkflowConversationScope {
  projectId: string;
  workflowId: string;
}
interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}
interface Pointer {
  id?: string;
  pending?: boolean;
}
export interface WorkflowConversationSnapshot {
  conversation?: Conversation;
  pending?: "running" | "unresolved";
  loading?: boolean;
  error?: string;
}
export const workflowConversationKey = (scope: WorkflowConversationScope) =>
  namespace(scope.projectId, { kind: "workflow", id: scope.workflowId }) + ":orb";
export function createWorkflowConversationStore(options: { storage?: () => StorageLike; id?: () => string } = {}) {
  const snapshots = new Map<string, WorkflowConversationSnapshot>(),
    pointers = new Map<string, Pointer>(),
    listeners = new Map<string, Set<() => void>>(),
    requests = new Map<string, Promise<void>>();
  const storage = options.storage ?? (() => globalThis.localStorage),
    id = options.id ?? operationId;
  const get = (scope: WorkflowConversationScope) => {
    const key = workflowConversationKey(scope);
    if (!snapshots.has(key)) {
      let pointer: Pointer = {};
      let error: string | undefined;
      try {
        pointer = JSON.parse(storage().getItem(key) ?? "{}");
        if (!pointer || typeof pointer !== "object" || (pointer.id !== undefined && typeof pointer.id !== "string"))
          throw new Error();
      } catch {
        pointer = {};
        error = "无法读取会话索引，请检查本地存储。";
      }
      pointers.set(key, pointer);
      snapshots.set(key, { pending: pointer.pending ? "unresolved" : undefined, error });
    }
    return snapshots.get(key)!;
  };
  const publish = (scope: WorkflowConversationScope, next: WorkflowConversationSnapshot) => {
    const key = workflowConversationKey(scope);
    snapshots.set(key, next);
    listeners.get(key)?.forEach(fn => fn());
  };
  const save = (scope: WorkflowConversationScope, pointer: Pointer) => {
    const key = workflowConversationKey(scope);
    storage().setItem(key, JSON.stringify(pointer));
    pointers.set(key, pointer);
  };
  const verify = (scope: WorkflowConversationScope, value: Conversation) => {
    if (value.scope?.kind !== "workflow" || value.scope.id !== scope.workflowId)
      throw new Error("服务端会话范围与当前工作流不一致。");
    return value;
  };
  const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
  const refresh = (scope: WorkflowConversationScope, api: WorkspaceGateway): Promise<void> => {
    const key = workflowConversationKey(scope);
    if (requests.has(key)) return requests.get(key)!;
    get(scope);
    const pointer = pointers.get(key)!;
    if (!pointer.id) return Promise.resolve();
    publish(scope, { ...get(scope), loading: true, error: undefined });
    const request = Promise.resolve()
      .then(async () => {
        try {
          const conv = verify(scope, await api.get<Conversation>(`/conversations/${encodeURIComponent(pointer.id!)}`));
          save(scope, { id: conv.id, pending: Boolean(conv.pending) });
          publish(scope, { conversation: conv, pending: conv.pending ? "unresolved" : undefined, error: conv.error });
        } catch (e) {
          publish(scope, { ...get(scope), loading: false, error: errorText(e) });
        }
      })
      .finally(() => requests.delete(key));
    requests.set(key, request);
    return request;
  };
  const send = (
    scope: WorkflowConversationScope,
    api: WorkspaceGateway,
    text: string,
    nodeId?: string,
  ): Promise<void> => {
    const key = workflowConversationKey(scope);
    if (requests.has(key)) return requests.get(key)!;
    const before = get(scope);
    if (before.pending) return Promise.reject(new Error("上一条请求等待回执，请先查询。"));
    if (!text.trim() || text.length > 20000) return Promise.reject(new Error("请输入 1–20000 字符。"));
    publish(scope, { ...before, pending: "running", error: undefined });
    let dispatched = false;
    const request = Promise.resolve()
      .then(async () => {
        try {
          let conv = before.conversation;
          const pointer = pointers.get(key)!;
          if (!conv && pointer.id)
            conv = verify(scope, await api.get<Conversation>(`/conversations/${encodeURIComponent(pointer.id)}`));
          if (conv?.pending) {
            save(scope, { id: conv.id, pending: true });
            publish(scope, { conversation: conv, pending: "unresolved" });
            return;
          }
          if (!conv) {
            conv = verify(
              scope,
              await api.write<Conversation>("/conversations", {
                operationId: id(),
                scope: { kind: "workflow", id: scope.workflowId },
              }),
            );
            save(scope, { id: conv.id });
          }
          save(scope, { id: conv.id, pending: true });
          publish(scope, { conversation: conv, pending: "running" });
          dispatched = true;
          const next = verify(
            scope,
            await api.write<Conversation>(`/conversations/${encodeURIComponent(conv.id)}/messages`, {
              operationId: id(),
              expectedRevision: conv.revision,
              message: text.trim(),
              intent: "discuss",
              ...(nodeId ? { nodeId } : {}),
            }),
          );
          save(scope, { id: next.id, pending: Boolean(next.pending) });
          publish(scope, { conversation: next, pending: next.pending ? "unresolved" : undefined, error: next.error });
        } catch (e) {
          publish(scope, {
            ...get(scope),
            pending: dispatched ? "unresolved" : undefined,
            loading: false,
            error: errorText(e),
          });
        }
      })
      .finally(() => requests.delete(key));
    requests.set(key, request);
    return request;
  };
  const newConversation = (scope: WorkflowConversationScope, api: WorkspaceGateway): Promise<void> => {
    const key = workflowConversationKey(scope);
    if (requests.has(key) || get(scope).pending) return Promise.reject(new Error("请先取得上一条请求的回执。"));
    publish(scope, { ...get(scope), loading: true, error: undefined });
    const request = Promise.resolve()
      .then(async () => {
        try {
          const conv = verify(
            scope,
            await api.write<Conversation>("/conversations", {
              operationId: id(),
              scope: { kind: "workflow", id: scope.workflowId },
            }),
          );
          save(scope, { id: conv.id });
          publish(scope, { conversation: conv });
        } catch (e) {
          publish(scope, { ...get(scope), loading: false, error: errorText(e) });
        }
      })
      .finally(() => requests.delete(key));
    requests.set(key, request);
    return request;
  };
  return {
    get,
    refresh,
    send,
    newConversation,
    subscribe(scope: WorkflowConversationScope, fn: () => void) {
      const key = workflowConversationKey(scope);
      let set = listeners.get(key);
      if (!set) {
        set = new Set();
        listeners.set(key, set);
      }
      set.add(fn);
      return () => {
        set?.delete(fn);
      };
    },
  };
}
export const workflowConversationStore = createWorkflowConversationStore();
