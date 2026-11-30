import type { Workflow } from "../types.ts";

export type TaskFilter = "all" | "running" | "attention" | "completed";

export const taskFilters: { id: TaskFilter; label: string }[] = [
  { id: "all", label: "全部任务" },
  { id: "running", label: "正在执行" },
  { id: "attention", label: "等待决策" },
  { id: "completed", label: "任务完成" },
];

export function taskCounts(workflows: Workflow[]): Record<TaskFilter, number> {
  const count = (status: Workflow["status"]) => workflows.filter(item => item.status === status).length;
  return {
    all: workflows.length,
    running: count("running"),
    attention: count("attention"),
    completed: count("completed"),
  };
}

/** Every whitespace-separated term must appear in the task name, target or machine. */
export function filterTasks(workflows: Workflow[], filter: TaskFilter, search: string): Workflow[] {
  const terms = search.toLowerCase().split(/\s+/).filter(Boolean);
  return workflows.filter(item => {
    if (filter !== "all" && item.status !== filter) return false;
    const text = `${item.name} ${item.target} ${item.machine}`.toLowerCase();
    return terms.every(term => text.includes(term));
  });
}
