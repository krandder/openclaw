import { Link } from "react-router";
import type { Task } from "@/api/taskcore";
import StatusBadge from "@/components/StatusBadge";

export interface TaskTreeNodeData {
  task: Task;
  children: TaskTreeNodeData[];
  depth: number;
}

interface TaskTreeNodeProps {
  node: TaskTreeNodeData;
  expanded: boolean;
  largeTree: boolean;
  runtimeActive: boolean;
  onToggle: (taskId: string) => void;
}

function truncateTitle(title: string): string {
  if (title.length <= 88) return title;
  return `${title.slice(0, 85)}...`;
}

export default function TaskTreeNode({
  node,
  expanded,
  largeTree,
  runtimeActive,
  onToggle,
}: TaskTreeNodeProps) {
  const hasChildren = node.children.length > 0;
  const indent = node.depth * 16;
  const showToggle = hasChildren && (largeTree || node.depth > 0);

  return (
    <div style={{ marginLeft: indent }}>
      <div className="flex flex-wrap items-center gap-2 py-1">
        {showToggle ? (
          <button
            type="button"
            onClick={() => onToggle(node.task.id)}
            className="inline-flex h-5 w-5 items-center justify-center rounded border border-slate-300 text-xs text-slate-600 hover:bg-slate-50"
            aria-label={expanded ? "Collapse node" : "Expand node"}
          >
            {expanded ? "-" : "+"}
          </button>
        ) : (
          <span className="inline-block h-5 w-5" />
        )}

        <Link to={`/tasks/${node.task.id}?tab=children`} className="font-mono text-sm text-blue-600 hover:text-blue-800">
          T{node.task.id}
        </Link>
        <span className="text-sm text-slate-800">{truncateTitle(node.task.title)}</span>
        {runtimeActive ? <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-blue-500" title="Currently dispatched" /> : null}
        <StatusBadge terminal={node.task.terminal} phase={node.task.phase} condition={node.task.condition} />
      </div>
    </div>
  );
}
