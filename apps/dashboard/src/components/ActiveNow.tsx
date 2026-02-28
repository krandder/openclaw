import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import AgentBadge from "@/components/AgentBadge";
import { truncateText } from "@/lib/format";
import type { RuntimeData } from "@/types/live";

interface ActiveNowProps {
  runtime: RuntimeData | null;
  runtimeError: string | null;
  taskTitles: Record<string, string>;
}

function parseStartedAt(startedAt: string, elapsedMs: number): number {
  const parsed = Date.parse(startedAt);
  if (Number.isNaN(parsed)) {
    return Date.now() - Math.max(0, elapsedMs);
  }
  return parsed;
}

function formatElapsed(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1_000));
  const hours = Math.floor(totalSeconds / 3_600);
  const minutes = Math.floor((totalSeconds % 3_600) / 60);
  const seconds = totalSeconds % 60;

  if (hours > 0) {
    return `${hours}h ${minutes}m ${seconds.toString().padStart(2, "0")}s`;
  }

  return `${minutes}m ${seconds.toString().padStart(2, "0")}s`;
}

export default function ActiveNow({ runtime, runtimeError, taskTitles }: ActiveNowProps) {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1_000);
    return () => window.clearInterval(id);
  }, []);

  const runs = runtime?.activeRuns ?? [];

  const elapsedByRun = useMemo(() => {
    const out: Record<string, string> = {};
    for (const run of runs) {
      const startedAtMs = parseStartedAt(run.startedAt, run.elapsedMs);
      const elapsedMs = Math.max(0, nowMs - startedAtMs);
      out[run.runId] = formatElapsed(elapsedMs);
    }
    return out;
  }, [nowMs, runs]);

  if (!runtime && runtimeError) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Active Now</h2>
        <p className="mt-2 text-sm text-slate-600">Data unavailable.</p>
      </section>
    );
  }

  if (!runtime) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Active Now</h2>
        <p className="mt-2 text-sm text-slate-600">Loading runtime...</p>
      </section>
    );
  }

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-slate-900">Active Now</h2>
        <span className="text-xs text-slate-600">{runs.length} running</span>
      </div>

      {runs.length === 0 ? <p className="mt-3 text-sm text-slate-600">No agents running.</p> : null}

      {runs.length > 0 ? (
        <div className="mt-3 space-y-3">
          {runs.map((run) => {
            const title = taskTitles[run.taskId] ?? `Task ${run.taskId}`;

            return (
              <article key={run.runId} className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
                <Link to={`/tasks/${encodeURIComponent(run.taskId)}`} className="text-sm text-slate-900 hover:text-sky-700 hover:underline">
                  <span className="font-semibold text-sky-700">T{run.taskId}</span>{" "}
                  {truncateText(title, 72)}
                </Link>

                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                  <AgentBadge agent={run.agentId} />
                  <span>{run.phase}</span>
                  <span>{elapsedByRun[run.runId] ?? "0m 00s"}</span>
                </div>
              </article>
            );
          })}
        </div>
      ) : null}

      <p className="mt-3 text-xs text-slate-500">
        ({runs.length}/{runtime.maxConcurrent} slots)
      </p>

      {runtimeError ? <p className="mt-1 text-xs text-amber-700">Last refresh warning: {runtimeError}</p> : null}
    </section>
  );
}
