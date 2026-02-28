import { formatNumber, formatTimeAgo } from "@/lib/format";
import type { HealthData, RuntimeData } from "@/types/live";

interface DaemonStatusProps {
  health: HealthData | null;
  runtime: RuntimeData | null;
  healthError: string | null;
  lastHealthSuccessAt: number | null;
}

function formatUptime(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3_600);
  const minutes = Math.floor((total % 3_600) / 60);
  const secs = total % 60;

  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${secs}s`;
  return `${secs}s`;
}

export default function DaemonStatus({
  health,
  runtime,
  healthError,
  lastHealthSuccessAt,
}: DaemonStatusProps) {
  if (healthError) {
    return (
      <section className="rounded-lg border border-rose-300 bg-rose-50 p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-rose-900">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-500" />
          Daemon unreachable
        </div>
        <p className="mt-2 text-sm text-rose-800">
          Daemon unreachable - last seen {lastHealthSuccessAt ? formatTimeAgo(lastHealthSuccessAt) : "never"}.
        </p>
      </section>
    );
  }

  if (!health) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <p className="text-sm text-slate-600">Loading daemon status...</p>
      </section>
    );
  }

  const isRunning = health.status === "ok";
  const activeRuns = runtime?.activeRuns.length ?? 0;
  const maxConcurrent = runtime?.maxConcurrent ?? 1;

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span className={`h-2.5 w-2.5 rounded-full ${isRunning ? "bg-emerald-500" : "bg-rose-500"}`} />
        <span className="font-semibold text-slate-900">{isRunning ? "Running" : "Down"}</span>
        <span className="text-slate-500">PID {runtime?.pid ?? "-"}</span>
        <span className="text-slate-500">Uptime {formatUptime(health.uptime)}</span>
      </div>

      <div className="mt-3 grid gap-2 text-sm text-slate-700 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
          Slots: {activeRuns}/{maxConcurrent} used
        </div>
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
          Tasks: {formatNumber(health.taskCount)}
        </div>
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
          <a href="#dispatch-queue" className="underline decoration-slate-300 underline-offset-2">
            Dispatchable: {formatNumber(health.dispatchable)}
          </a>
        </div>
        <div className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
          Event sequence: {formatNumber(health.sequence)}
        </div>
      </div>
    </section>
  );
}
