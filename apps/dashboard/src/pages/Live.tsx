import { useCallback, useEffect, useRef, useState } from "react";
import ActiveRunCard from "@/components/ActiveRunCard";
import AttentionPanel from "@/components/AttentionPanel";
import DaemonStatus from "@/components/DaemonStatus";
import DispatchQueue from "@/components/DispatchQueue";
import { getRuntime } from "@/api/dashboard";
import { getAttention, getDispatchable, getHealth, getTask } from "@/api/taskcore";
import { usePolling } from "@/hooks/usePolling";
import { formatTimeAgo } from "@/lib/format";
import type { AttentionData, DispatchQueueTask, HealthData, RuntimeData } from "@/types/live";

const DEFAULT_AGENT_TIMEOUT_MS = (() => {
  const parsed = Number(import.meta.env.VITE_AGENT_TIMEOUT_MS);
  if (Number.isFinite(parsed) && parsed > 0) {
    return parsed;
  }
  return 600_000;
})();

function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function toStringOrNull(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function toFiniteNumber(value: unknown): number | null {
  if (typeof value !== "number") return null;
  return Number.isFinite(value) ? value : null;
}

function normalizeRuntime(payload: unknown): RuntimeData {
  const root = payload && typeof payload === "object" ? (payload as Record<string, unknown>) : {};
  const rawRuns = Array.isArray(root.activeRuns) ? root.activeRuns : [];

  return {
    pid: toFiniteNumber(root.pid),
    startedAt: toStringOrNull(root.startedAt),
    maxConcurrent: toFiniteNumber(root.maxConcurrent) ?? 1,
    activeRuns: rawRuns.map((entry, index) => {
      const run = entry && typeof entry === "object" ? (entry as Record<string, unknown>) : {};
      const taskId = run.taskId;
      const runId = run.runId;
      const phase = run.phase;

      const numericStartedAt = toFiniteNumber(run.startedAt);
      const startedAt =
        toStringOrNull(run.startedAt) ??
        (numericStartedAt !== null ? new Date(numericStartedAt).toISOString() : new Date().toISOString());

      return {
        taskId: typeof taskId === "string" || typeof taskId === "number" ? String(taskId) : "unknown",
        runId:
          typeof runId === "string"
            ? runId
            : `run-${typeof taskId === "string" || typeof taskId === "number" ? String(taskId) : index}`,
        agentId: toStringOrNull(run.agentId) ?? "unknown",
        phase: typeof phase === "string" ? phase : "execution",
        startedAt,
        elapsedMs: toFiniteNumber(run.elapsedMs) ?? 0,
        timeoutMs: toFiniteNumber(run.timeoutMs),
      };
    }),
  };
}

function normalizeDispatchable(tasks: unknown): DispatchQueueTask[] {
  if (!Array.isArray(tasks)) {
    return [];
  }

  return tasks.map((entry) => {
    const task = entry && typeof entry === "object" ? (entry as Record<string, unknown>) : {};

    return {
      id: String(task.id ?? ""),
      title: String(task.title ?? "Untitled task"),
      phase: typeof task.phase === "string" ? task.phase : null,
      condition: typeof task.condition === "string" ? task.condition : null,
      assignee: typeof task.assignee === "string" ? task.assignee : null,
      priority: typeof task.priority === "string" ? task.priority : "medium",
      createdAt: toFiniteNumber(task.createdAt) ?? Date.now(),
    };
  });
}

export default function Live() {
  const [health, setHealth] = useState<HealthData | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [runtime, setRuntime] = useState<RuntimeData | null>(null);
  const [runtimeLoading, setRuntimeLoading] = useState(true);
  const [runtimeError, setRuntimeError] = useState<string | null>(null);

  const [attention, setAttention] = useState<AttentionData | null>(null);
  const [attentionLoading, setAttentionLoading] = useState(true);
  const [attentionError, setAttentionError] = useState<string | null>(null);

  const [dispatchable, setDispatchable] = useState<DispatchQueueTask[]>([]);
  const [dispatchableLoading, setDispatchableLoading] = useState(true);
  const [dispatchableError, setDispatchableError] = useState<string | null>(null);

  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);
  const [lastHealthSuccessAt, setLastHealthSuccessAt] = useState<number | null>(null);
  const [taskTitles, setTaskTitles] = useState<Record<string, string>>({});
  const titleFetchInFlight = useRef(new Set<string>());

  const [, setNowTick] = useState(0);

  useEffect(() => {
    const id = window.setInterval(() => setNowTick((prev) => prev + 1), 1_000);
    return () => window.clearInterval(id);
  }, []);

  const markSuccess = useCallback((isHealth = false) => {
    const ts = Date.now();
    setLastSuccessAt(ts);
    if (isHealth) {
      setLastHealthSuccessAt(ts);
    }
  }, []);

  const fetchHealth = useCallback(async () => {
    try {
      const data = await getHealth();
      setHealth(data);
      setHealthError(null);
      setHealthLoading(false);
      markSuccess(true);
    } catch (error) {
      setHealthError(errorMessage(error));
      setHealthLoading(false);
    }
  }, [markSuccess]);

  const fetchRuntime = useCallback(async () => {
    try {
      const data = await getRuntime();
      setRuntime(normalizeRuntime(data));
      setRuntimeError(null);
      setRuntimeLoading(false);
      markSuccess();
    } catch (error) {
      setRuntimeError(errorMessage(error));
      setRuntimeLoading(false);
    }
  }, [markSuccess]);

  const fetchAttention = useCallback(async () => {
    try {
      const data = await getAttention();
      setAttention(data);
      setAttentionError(null);
      setAttentionLoading(false);
      markSuccess();
    } catch (error) {
      setAttentionError(errorMessage(error));
      setAttentionLoading(false);
    }
  }, [markSuccess]);

  const fetchDispatchable = useCallback(async () => {
    try {
      const data = await getDispatchable();
      setDispatchable(normalizeDispatchable(data.tasks));
      setDispatchableError(null);
      setDispatchableLoading(false);
      markSuccess();
    } catch (error) {
      setDispatchableError(errorMessage(error));
      setDispatchableLoading(false);
    }
  }, [markSuccess]);

  usePolling(fetchRuntime, 5_000, true);
  usePolling(fetchAttention, 30_000, true);
  usePolling(fetchHealth, 10_000, true);
  usePolling(fetchDispatchable, 30_000, true);

  useEffect(() => {
    const runs = runtime?.activeRuns ?? [];
    for (const run of runs) {
      const taskId = run.taskId;
      if (taskTitles[taskId]) continue;
      if (titleFetchInFlight.current.has(taskId)) continue;

      titleFetchInFlight.current.add(taskId);
      void getTask(taskId)
        .then((response) => {
          const title = typeof response.task.title === "string" ? response.task.title : `Task ${taskId}`;
          setTaskTitles((prev) => ({ ...prev, [taskId]: title }));
        })
        .catch(() => {
          setTaskTitles((prev) => ({ ...prev, [taskId]: `Task ${taskId}` }));
        })
        .finally(() => {
          titleFetchInFlight.current.delete(taskId);
        });
    }
  }, [runtime, taskTitles]);

  const activeRuns = runtime?.activeRuns ?? [];
  const queueCount = health?.dispatchable ?? dispatchable.length;
  const daemonDown = Boolean(healthError);

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Live</h1>
          <p className="mt-1 text-sm text-slate-600">Real-time dispatch and attention view.</p>
        </div>
        <p className="text-sm text-slate-500">{lastSuccessAt ? `Updated ${formatTimeAgo(lastSuccessAt)}` : "Updated never"}</p>
      </header>

      {daemonDown ? (
        <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          Cannot reach taskcore daemon at 127.0.0.1:18800.
        </div>
      ) : null}

      <DaemonStatus
        health={health}
        runtime={runtime}
        healthError={healthError}
        lastHealthSuccessAt={lastHealthSuccessAt}
      />

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold text-slate-900">Active Runs</h2>

        {runtimeLoading && !runtime ? <p className="mt-2 text-sm text-slate-600">Loading runtime data...</p> : null}

        {runtimeError && !runtime ? (
          <p className="mt-2 text-sm text-amber-700">Runtime data unavailable - sidecar API not running.</p>
        ) : null}

        {!runtimeError && runtime && activeRuns.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No agents running. {queueCount} tasks in queue.</p>
        ) : null}

        {activeRuns.length > 0 ? (
          <div className="mt-3 space-y-3">
            {activeRuns.map((run) => (
              <ActiveRunCard
                key={run.runId}
                run={run}
                title={taskTitles[run.taskId]}
                fallbackTimeoutMs={DEFAULT_AGENT_TIMEOUT_MS}
              />
            ))}
            <p className="text-xs text-slate-500">{activeRuns.length}/{runtime?.maxConcurrent ?? 1} slots used</p>
          </div>
        ) : null}

        {runtimeError ? <p className="mt-2 text-xs text-amber-700">Last refresh warning: {runtimeError}</p> : null}
      </section>

      <AttentionPanel attention={attention} loading={attentionLoading} error={attentionError} />

      <section id="dispatch-queue" className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold text-slate-900">Dispatch Queue (next 10)</h2>
        <div className="mt-3">
          <DispatchQueue tasks={dispatchable} loading={dispatchableLoading} error={dispatchableError} />
        </div>
      </section>

      {healthLoading && !health ? <p className="text-xs text-slate-500">Loading daemon health...</p> : null}
    </div>
  );
}
