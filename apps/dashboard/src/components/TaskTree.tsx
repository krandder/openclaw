import { useMemo, useState, type JSX } from "react";
import { Link } from "react-router";
import type { Task } from "@/api/taskcore";
import TaskTreeNode, { type TaskTreeNodeData } from "@/components/TaskTreeNode";

interface TaskTreeProps {
  rootTask: Task;
  taskMap: Map<string, Task>;
  runtimeTaskIds: Set<string>;
}

function buildTree(task: Task, taskMap: Map<string, Task>, depth: number, seen: Set<string>): TaskTreeNodeData {
  if (seen.has(task.id)) {
    return { task, depth, children: [] };
  }
  seen.add(task.id);

  const children: TaskTreeNodeData[] = [];
  for (const childId of task.children) {
    const child = taskMap.get(childId);
    if (!child) continue;
    children.push(buildTree(child, taskMap, depth + 1, new Set(seen)));
  }

  return { task, depth, children };
}

function countNodes(node: TaskTreeNodeData): number {
  let total = 1;
  for (const child of node.children) {
    total += countNodes(child);
  }
  return total;
}

function defaultExpanded(node: TaskTreeNodeData, largeTree: boolean): boolean {
  if (!largeTree) return true;
  return node.depth <= 1;
}

export default function TaskTree({ rootTask, taskMap, runtimeTaskIds }: TaskTreeProps) {
  const tree = useMemo(() => buildTree(rootTask, taskMap, 0, new Set<string>()), [rootTask, taskMap]);
  const totalNodes = useMemo(() => countNodes(tree), [tree]);
  const largeTree = totalNodes > 50;
  const [expandedById, setExpandedById] = useState<Record<string, boolean>>({});

  const breadcrumbs = useMemo(() => {
    const chain: Task[] = [];
    let current: Task | undefined = rootTask;
    const visited = new Set<string>();

    while (current && current.parentId && !visited.has(current.parentId)) {
      visited.add(current.parentId);
      const parent = taskMap.get(current.parentId);
      if (!parent) break;
      chain.unshift(parent);
      current = parent;
    }

    return chain;
  }, [rootTask, taskMap]);

  function isExpanded(node: TaskTreeNodeData): boolean {
    if (Object.hasOwn(expandedById, node.task.id)) {
      return expandedById[node.task.id] ?? true;
    }
    return defaultExpanded(node, largeTree);
  }

  function toggle(taskId: string): void {
    setExpandedById((prev) => ({
      ...prev,
      [taskId]: !(prev[taskId] ?? true),
    }));
  }

  function renderNode(node: TaskTreeNodeData): JSX.Element {
    const expanded = isExpanded(node);
    return (
      <div key={`${node.task.id}-${node.depth}`}>
        <TaskTreeNode
          node={node}
          expanded={expanded}
          largeTree={largeTree}
          runtimeActive={runtimeTaskIds.has(node.task.id)}
          onToggle={toggle}
        />
        {node.children.length > 0 && expanded ? node.children.map((child) => renderNode(child)) : null}
      </div>
    );
  }

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Children</h2>

      {breadcrumbs.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1 text-sm text-slate-600">
          {breadcrumbs.map((task) => (
            <span key={`bc-${task.id}`} className="inline-flex items-center gap-1">
              <Link className="text-blue-600 hover:text-blue-800" to={`/tasks/${task.id}?tab=children`}>
                T{task.id}
              </Link>
              <span>{">"}</span>
            </span>
          ))}
          <span className="font-medium text-slate-900">T{rootTask.id}</span>
        </div>
      ) : null}

      <div className="space-y-1">{renderNode(tree)}</div>

      {rootTask.children.length === 0 ? <p className="text-sm text-slate-600">This task has no children.</p> : null}
    </section>
  );
}
