import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import AgentBadge from "@/components/AgentBadge";
import ProgressBar from "@/components/ProgressBar";
import { truncateText } from "@/lib/format";
import type { ActiveRun } from "@/types/live";

interface ActiveRunCardProps {
  run: ActiveRun;
  title?: string;
  fallbackTimeoutMs: number;
}

function formatElapsed(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1_000));
  const hours = Math.floor(totalSeconds / 3_600);
  const minutes = Math.floor((totalSeconds % 3_600) / 60);
  const seconds = totalSeconds % 60;

  if (hours > 0) return `${hours}h ${minutes}m ${seconds.toString().padStart(2, "0")}s`;
  return `${minutes}m ${seconds.toString().padStart(2, "0")}s`;
}

function parseStartedAt(startedAt: string, elapsedMs: number): number {
  const parsed = Date.parse(startedAt);
  if (Number.isNaN(parsed)) {
    return Date.now() - Math.max(0, elapsedMs);
  }
  return parsed;
}

export default function ActiveRunCard({ run, title, fallbackTimeoutMs }: ActiveRunCardProps) {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1_000);
    return () => window.clearInterval(id);
  }, []);

  const startedAtMs = useMemo(() => parseStartedAt(run.startedAt, run.elapsedMs), [run.elapsedMs, run.startedAt]);
  const elapsedMs = Math.max(0, nowMs - startedAtMs);
  const timeoutMs = run.timeoutMs && run.timeoutMs > 0 ? run.timeoutMs : fallbackTimeoutMs;
  const budgetFraction = timeoutMs > 0 ? elapsedMs / timeoutMs : 0;

  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={`/tasks/${encodeURIComponent(run.taskId)}`} className="text-sm font-semibold text-sky-700 hover:underline">
            T{run.taskId}
          </Link>
          <p className="mt-1 text-sm text-slate-900">{truncateText(title ?? `Task ${run.taskId}`, 60)}</p>
        </div>

        <div className="flex items-center gap-2">
          <AgentBadge agent={run.agentId} />
          <span className="inline-flex rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-700">
            {run.phase}
          </span>
        </div>
      </div>

      <p className="mt-3 text-sm text-slate-600">Running for: {formatElapsed(elapsedMs)}</p>
      <div className="mt-2">
        <ProgressBar fraction={budgetFraction} />
      </div>
      <p className="mt-1 text-xs text-slate-500">
        {Math.round(Math.max(0, budgetFraction) * 100)}% of {formatElapsed(timeoutMs)} budget
      </p>
    </article>
  );
}
