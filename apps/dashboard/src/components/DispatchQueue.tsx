import { useMemo } from "react";
import { Link } from "react-router";
import AgentBadge from "@/components/AgentBadge";
import PriorityBadge from "@/components/PriorityBadge";
import { truncateText } from "@/lib/format";
import type { DispatchQueueTask } from "@/types/live";

interface DispatchQueueProps {
  tasks: DispatchQueueTask[];
  loading: boolean;
  error: string | null;
}

const PRIORITY_ORDER: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  backlog: 4,
};

function priorityRank(priority: string | null | undefined): number {
  const key = (priority ?? "medium").toLowerCase();
  return PRIORITY_ORDER[key] ?? PRIORITY_ORDER.medium;
}

function shortPhase(phase: string | null): string {
  if (!phase) return "-";
  if (phase === "execution") return "exec";
  if (phase === "decomposition") return "decomp";
  return phase;
}

export default function DispatchQueue({ tasks, loading, error }: DispatchQueueProps) {
  const nextTasks = useMemo(() => {
    return [...tasks]
      .sort((a, b) => {
        const byPriority = priorityRank(a.priority) - priorityRank(b.priority);
        if (byPriority !== 0) return byPriority;
        return a.createdAt - b.createdAt;
      })
      .slice(0, 10);
  }, [tasks]);

  if (loading && tasks.length === 0) {
    return <p className="text-sm text-slate-600">Loading dispatch queue...</p>;
  }

  if (error && tasks.length === 0) {
    return <p className="text-sm text-rose-700">Failed to load dispatch queue: {error}</p>;
  }

  if (nextTasks.length === 0) {
    return <p className="text-sm text-slate-600">Queue empty &mdash; all tasks are terminal or backlog.</p>;
  }

  return (
    <div className="space-y-3">
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-2 py-2">#</th>
              <th className="px-2 py-2">ID</th>
              <th className="px-2 py-2">Title</th>
              <th className="px-2 py-2">Pri</th>
              <th className="px-2 py-2">Agent</th>
              <th className="px-2 py-2">Phase</th>
            </tr>
          </thead>
          <tbody>
            {nextTasks.map((task, index) => (
              <tr key={task.id} className="border-t border-slate-200">
                <td className="px-2 py-2 text-slate-500">{index + 1}</td>
                <td className="px-2 py-2 font-medium text-sky-700">
                  <Link to={`/tasks/${encodeURIComponent(task.id)}`} className="hover:underline">
                    {task.id}
                  </Link>
                </td>
                <td className="px-2 py-2 text-slate-900">{truncateText(task.title, 80)}</td>
                <td className="px-2 py-2">
                  <PriorityBadge priority={task.priority} />
                </td>
                <td className="px-2 py-2">
                  <AgentBadge agent={task.assignee} />
                </td>
                <td className="px-2 py-2 text-slate-700">{shortPhase(task.phase)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="space-y-2 md:hidden">
        {nextTasks.map((task, index) => (
          <article key={task.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold text-slate-500">#{index + 1}</p>
              <PriorityBadge priority={task.priority} />
            </div>
            <p className="mt-1 text-sm font-medium text-slate-900">{truncateText(task.title, 60)}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <Link to={`/tasks/${encodeURIComponent(task.id)}`} className="font-semibold text-sky-700 hover:underline">
                T{task.id}
              </Link>
              <AgentBadge agent={task.assignee} />
              <span>{shortPhase(task.phase)}</span>
            </div>
          </article>
        ))}
      </div>

      {error ? <p className="text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </div>
  );
}
