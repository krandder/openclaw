import { Link } from "react-router";
import { formatDuration, formatNumber } from "@/lib/format";
import type { HealthResponse } from "@/api/taskcore";

interface SystemHealthProps {
  health: HealthResponse | null;
  healthError: string | null;
  slotsActive: number | null;
  slotsMax: number | null;
  runtimeError: string | null;
  modelSeverity: string | null;
  modelError: string | null;
}

const SEVERITY_STYLE: Record<string, { dot: string; label: string }> = {
  ok: { dot: "bg-emerald-500", label: "OK" },
  warn: { dot: "bg-amber-500", label: "WARN" },
  critical: { dot: "bg-rose-500", label: "DOWN" },
};

function modelStyle(severity: string | null): { dot: string; label: string } {
  if (!severity) {
    return { dot: "bg-slate-400", label: "Data unavailable" };
  }
  const normalized = severity.toLowerCase();
  return SEVERITY_STYLE[normalized] ?? { dot: "bg-slate-400", label: normalized.toUpperCase() };
}

export default function SystemHealth({
  health,
  healthError,
  slotsActive,
  slotsMax,
  runtimeError,
  modelSeverity,
  modelError,
}: SystemHealthProps) {
  if (healthError) {
    return (
      <section className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
        Cannot reach taskcore. Check if the daemon is running.
      </section>
    );
  }

  if (!health) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <p className="text-sm text-slate-600">Loading system health...</p>
      </section>
    );
  }

  const model = modelStyle(modelSeverity);

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-4 text-sm text-slate-800">
        <span className="inline-flex items-center gap-2">
          <span className={`h-2.5 w-2.5 rounded-full ${health.status === "ok" ? "bg-emerald-500" : "bg-rose-500"}`} />
          Daemon: {health.status === "ok" ? "OK" : "Down"}
        </span>

        <span className="inline-flex items-center gap-2">
          <span className={`h-2.5 w-2.5 rounded-full ${model.dot}`} />
          Models: {model.label}
        </span>

        <span className="inline-flex items-center gap-2">
          <span className={`h-2.5 w-2.5 rounded-full ${runtimeError ? "bg-slate-400" : "bg-sky-500"}`} />
          Dispatch: {runtimeError || slotsActive === null || slotsMax === null ? "Data unavailable" : `${slotsActive}/${slotsMax}`}
        </span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-slate-700">
        <span>Tasks: {formatNumber(health.taskCount)}</span>
        <Link to="/live" className="underline decoration-slate-300 underline-offset-2">
          Dispatchable: {formatNumber(health.dispatchable)}
        </Link>
        <span>Uptime: {formatDuration(health.uptime * 1_000)}</span>
      </div>

      {modelError ? <p className="mt-2 text-xs text-amber-700">Models: data unavailable.</p> : null}
      {runtimeError ? <p className="mt-1 text-xs text-amber-700">Runtime: data unavailable.</p> : null}
    </section>
  );
}
