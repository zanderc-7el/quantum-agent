import { useEffect, useRef } from "react";
import { ArrowRight, Plus, Search } from "lucide-react";
import type { Workflow } from "../types";
import { EmptyState } from "../components/RemotePanels";
import { engineLabel } from "../lib/runtimeLabels";
import { filterTasks, taskCounts, taskFilters } from "../lib/taskList";
import type { TaskFilter } from "../lib/taskList";
import { workflowPolicyLabel } from "../lib/workflowControls";
import StatusBadge from "./StatusBadge";

const typingInField = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

export default function Dashboard({
  workflows,
  canCreate,
  search,
  filter,
  onSearch,
  onFilter,
  onOpen,
  onCreate,
}: {
  workflows: Workflow[];
  canCreate: boolean;
  /** Search text and status filter live in the shell so they survive opening a task and coming back. */
  search: string;
  filter: TaskFilter;
  onSearch: (value: string) => void;
  onFilter: (value: TaskFilter) => void;
  onOpen: (workflow: Workflow) => void;
  onCreate: () => void;
}) {
  const searchInput = useRef<HTMLInputElement>(null);
  const counts = taskCounts(workflows);
  const visible = filterTasks(workflows, filter, search);
  const narrowed = filter !== "all" || search.trim() !== "";

  useEffect(() => {
    // "/" jumps to the search field, unless the user is typing or a dialog is open.
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      if (typingInField(event.target) || document.querySelector('[aria-modal="true"]')) return;
      event.preventDefault();
      searchInput.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const clear = () => {
    onSearch("");
    onFilter("all");
  };

  return (
    <main className="rp-dashboard page-enter">
      <div className="page-heading">
        <div>
          <h1>实验任务</h1>
        </div>
        <button className="primary" onClick={onCreate} disabled={!canCreate}>
          <Plus size={16} />
          新建工作流
        </button>
      </div>
      <div className="rp-overview" role="group" aria-label="按状态筛选任务">
        {taskFilters.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            className={`rp-stat${counts[id] ? "" : " is-zero"}`}
            aria-pressed={filter === id}
            onClick={() => onFilter(filter === id ? "all" : id)}
          >
            <span>{label}</span>
            <strong>{counts[id]}</strong>
          </button>
        ))}
      </div>
      <section className="rp-workflow-list">
        <div className="rp-section-heading">
          <h2>
            实验工作流 <small>{narrowed ? `${visible.length} / ${workflows.length}` : workflows.length}</small>
          </h2>
          <label className="rp-search">
            <Search size={16} />
            <input
              ref={searchInput}
              aria-label="搜索任务"
              aria-keyshortcuts="/"
              placeholder="搜索任务、比特或机器"
              value={search}
              onChange={event => onSearch(event.target.value)}
              onKeyDown={event => {
                if (event.key !== "Escape") return;
                if (search) onSearch("");
                else event.currentTarget.blur();
              }}
            />
            {!search && <kbd aria-hidden="true">/</kbd>}
          </label>
        </div>
        {visible.length ? (
          <div className="rp-table-scroll">
            <table className="rp-table">
              <thead>
                <tr>
                  <th>任务与目标</th>
                  <th>运行方式</th>
                  <th>状态</th>
                  <th>当前步骤</th>
                  <th>进度</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {visible.map(item => (
                  <tr
                    key={item.id}
                    className="rp-row"
                    onClick={event => {
                      // The name and arrow buttons open the task themselves; the rest of the row is a larger target.
                      if (!(event.target as HTMLElement).closest("button, a")) onOpen(item);
                    }}
                  >
                    <td>
                      <button className="rp-task-link" onClick={() => onOpen(item)}>
                        {item.name}
                      </button>
                      <small>
                        {item.machine} · {item.target}
                      </small>
                    </td>
                    <td>
                      <span className={`rp-mode ${item.mode}`}>{item.mode === "real" ? "真实测量" : "历史回放"}</span>
                      {item.mode === "real" && <small>{workflowPolicyLabel(item)}</small>}
                    </td>
                    <td>
                      <StatusBadge workflow={item} />
                    </td>
                    <td>{item.nodes.find(n => n.id === item.currentNodeId)?.label ?? engineLabel(item.engineState)}</td>
                    <td>
                      <span>{Math.round(item.progress)}%</span>
                      <div className="rp-progress" aria-hidden="true">
                        <i style={{ width: `${item.progress}%` }} />
                      </div>
                    </td>
                    <td>
                      <button
                        className="icon-button"
                        tabIndex={-1}
                        onClick={() => onOpen(item)}
                        aria-label={`打开 ${item.name}`}
                      >
                        <ArrowRight size={17} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : narrowed ? (
          <EmptyState
            title="没有匹配的任务"
            action={
              <button className="secondary" onClick={clear}>
                清除筛选
              </button>
            }
          />
        ) : (
          <EmptyState
            title="暂无任务"
            action={
              <button className="primary" onClick={onCreate}>
                <Plus size={15} />
                创建任务
              </button>
            }
          />
        )}
      </section>
    </main>
  );
}
