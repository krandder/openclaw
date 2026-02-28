import { Link } from "react-router";
import AgentBadge from "@/components/AgentBadge";
import PriorityBadge from "@/components/PriorityBadge";
import { formatTimeAgo, truncateText } from "@/lib/format";
import type { AttentionTask } from "@/types/live";

export type AttentionKind = "blocked" | "failed" | "stalled";

interface AttentionCardProps {
  task: AttentionTask;
  kind: AttentionKind;
}

function stalledDuration(updatedAt: number): string {
  const diffMs = Math.max(0, Date.now() - updatedAt);
  const minutes = Math.max(1, Math.floor(diffMs / 60_000));
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const remMinutes = minutes % 60;
  return `${hours}h ${remMinutes}m`;
}

function reasonForTask(task: AttentionTask, kind: AttentionKind): string {
  if (kind === "stalled") {
    return `Active for ${stalledDuration(task.updatedAt)}, no update`;
  }
  if (task.reason && task.reason.trim().length > 0) {
    return task.reason;
  }
  if (kind === "blocked") {
    return "Task is blocked and needs human input.";
  }
  return "Task failed and may need retry.";
}

function timeLabel(task: AttentionTask, kind: AttentionKind): string {
  if (kind === "blocked") return `Blocked since ${formatTimeAgo(task.updatedAt)}`;
  if (kind === "failed") return `Failed ${formatTimeAgo(task.updatedAt)}`;
  return `Last update ${formatTimeAgo(task.updatedAt)}`;
}

export default function AttentionCard({ task, kind }: AttentionCardProps) {
  return (
    <article className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Link to={`/tasks/${encodeURIComponent(task.id)}`} className="text-sm font-semibold text-sky-700 hover:underline">
              T{task.id}
            </Link>
            <PriorityBadge priority={task.priority} />
          </div>
          <p className="mt-1 text-sm text-slate-900">{truncateText(task.title, 50)}</p>
          <p className="mt-1 text-sm text-slate-600">Reason: {truncateText(reasonForTask(task, kind), 120)}</p>
          <p className="mt-1 text-xs text-slate-500">{timeLabel(task, kind)}</p>
        </div>

        <div className="flex items-center gap-2">
          <AgentBadge agent={task.assignee} />
          <Link
            to={`/tasks/${encodeURIComponent(task.id)}`}
            className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
          >
            View
          </Link>
        </div>
      </div>
    </article>
  );
}
