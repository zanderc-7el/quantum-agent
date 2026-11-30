import test from "node:test";
import assert from "node:assert/strict";
import { filterTasks, taskCounts, taskFilters } from "../src/lib/taskList.ts";
import type { Workflow } from "../src/types.ts";

const task = (id: string, status: Workflow["status"], name: string, target = "Q11", machine = "八号机") =>
  ({ id, status, name, target, machine, nodes: [] }) as unknown as Workflow;

const tasks = [
  task("a", "running", "Q11 完整单比特流程"),
  task("b", "attention", "Q18 读出优化", "Q18"),
  task("c", "completed", "Q11 历史回放"),
  task("d", "paused", "Q19 Ramsey", "Q19", "七号机"),
];

test("counts cover every filter shown above the task table", () => {
  assert.deepEqual(taskCounts(tasks), { all: 4, running: 1, attention: 1, completed: 1 });
  assert.deepEqual(
    taskFilters.map(item => item.id),
    ["all", "running", "attention", "completed"],
  );
  assert.deepEqual(taskCounts([]), { all: 0, running: 0, attention: 0, completed: 0 });
});

test("status filter and search narrow the list together", () => {
  const ids = (list: Workflow[]) => list.map(item => item.id);
  assert.deepEqual(ids(filterTasks(tasks, "all", "")), ["a", "b", "c", "d"]);
  assert.deepEqual(ids(filterTasks(tasks, "running", "")), ["a"]);
  assert.deepEqual(ids(filterTasks(tasks, "all", "q11")), ["a", "c"]);
  assert.deepEqual(ids(filterTasks(tasks, "completed", "q11")), ["c"]);
  assert.deepEqual(ids(filterTasks(tasks, "running", "q18")), []);
});

test("search ignores surrounding spaces, matches machine and target, and requires every term", () => {
  const ids = (list: Workflow[]) => list.map(item => item.id);
  assert.deepEqual(ids(filterTasks(tasks, "all", "  Q18 ")), ["b"]);
  assert.deepEqual(ids(filterTasks(tasks, "all", "七号机")), ["d"]);
  assert.deepEqual(ids(filterTasks(tasks, "all", "q11 回放")), ["c"]);
  assert.deepEqual(ids(filterTasks(tasks, "all", "q11 ramsey")), []);
  assert.deepEqual(ids(filterTasks(tasks, "all", "   ")), ["a", "b", "c", "d"]);
});
