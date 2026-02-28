import { useCallback, useEffect, useMemo, useState } from "react";
import ActiveNow from "@/components/ActiveNow";
import AttentionSummary from "@/components/AttentionSummary";
import RecentIncidents from "@/components/RecentIncidents";
import StatusBreakdown from "@/components/StatusBreakdown";
import SystemHealth from "@/components/SystemHealth";
import WorkstreamProgress from "@/components/WorkstreamProgress";
import { getIncidents, getModelHealth, getPrefs, getRuntime, putPrefs, type Incident } from "@/api/dashboard";
import { getAttention, getHealth, listTasksFull, type AttentionResponse, type HealthResponse, type Task } from "@/api/taskcore";
import { usePolling } from "@/hooks/usePolling";
import { formatTimeAgo } from "@/lib/format";
import type { RuntimeData } from "@/types/live";
import type { StatusCounts, Workstream } from "@/types/overview";
import type { UserPrefs } from "@/types/prefs";

function errorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function toFiniteNumber(value: unknown): number | null {
  if (typeof value !== "number") return null;
  return Number.isFinite(value) ? value : null;
}

function toStringOrNull(value: unknown): string | null {
  return typeof value === "string" ? value : null;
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

function extractModelSeverity(payload: unknown): string | null {
  if (!payload || typeof payload !== "object") {
    return null;
  }

  const modelHealth = (payload as { modelHealth?: unknown }).modelHealth;
  if (!modelHealth || typeof modelHealth !== "object") {
    return null;
  }

  const severity = (modelHealth as { severity?: unknown }).severity;
  return typeof severity === "string" ? severity : null;
}

function normalizeIncidents(payload: unknown): Incident[] {
  if (!payload || typeof payload !== "object") {
    return [];
  }

  const incidents = (payload as { incidents?: unknown }).incidents;
  if (!Array.isArray(incidents)) {
    return [];
  }

  const normalized: Incident[] = [];

  for (const entry of incidents) {
    if (!entry || typeof entry !== "object") continue;
    const row = entry as Record<string, unknown>;

    const id = toStringOrNull(row.id);
    const ts = toStringOrNull(row.ts);
    const category = toStringOrNull(row.category);
    const summary = toStringOrNull(row.summary);
    const severityRaw = toStringOrNull(row.severity);
    const severity: Incident["severity"] =
      severityRaw === "critical" || severityRaw === "error" || severityRaw === "warning" || severityRaw === "info"
        ? severityRaw
        : "info";

    if (!id || !ts || !category || !summary) {
      continue;
    }

    normalized.push({
      id,
      ts,
      severity,
      category,
      source: null,
      detection: null,
      summary,
      detail: null,
      context: null,
      tags: [],
      chain_id: null,
      parent_id: null,
      resolved: false,
      resolved_at: null,
      resolved_by: null,
    });
  }

  return normalized;
}

function buildStatusCounts(tasks: Task[]): StatusCounts {
  const counts: StatusCounts = {
    running: 0,
    ready: 0,
    review: 0,
    blocked: 0,
    failed: 0,
    done: 0,
    canceled: 0,
    total: tasks.length,
  };

  for (const task of tasks) {
    if (task.terminal === "blocked") {
      counts.blocked += 1;
      continue;
    }
    if (task.terminal === "failed") {
      counts.failed += 1;
      continue;
    }
    if (task.terminal === "done") {
      counts.done += 1;
      continue;
    }
    if (task.terminal === "canceled") {
      counts.canceled += 1;
      continue;
    }

    if (task.condition === "active") {
      counts.running += 1;
      continue;
    }

    if (task.condition === "ready" || task.condition === "leased") {
      counts.ready += 1;
      continue;
    }

    if (task.phase === "review") {
      counts.review += 1;
    }
  }

  return counts;
}

/** Minimum tasks (root + children) for a group to qualify as a "workstream" on the overview. */
const MIN_WORKSTREAM_SIZE = 2;

function buildWorkstreams(tasks: Task[]): Workstream[] {
  if (tasks.length === 0) {
    return [];
  }

  const taskById = new Map<string, Task>();
  for (const task of tasks) {
    taskById.set(task.id, task);
  }

  // Group tasks by rootId (the structural tree root)
  const groups = new Map<string, Workstream>();

  // First pass: identify which rootIds have children (non-standalone roots)
  const rootsWithChildren = new Set<string>();
  for (const task of tasks) {
    const rootId = typeof task.rootId === "string" && task.rootId.length > 0 ? task.rootId : null;
    if (rootId !== null && rootId !== task.id) {
      rootsWithChildren.add(rootId);
    }
  }

  for (const task of tasks) {
    const rootId = typeof task.rootId === "string" && task.rootId.length > 0 ? task.rootId : null;
    if (rootId === null) continue;
    // Skip standalone tasks (self-rooted with no children in the group)
    if (rootId === task.id && !rootsWithChildren.has(rootId)) continue;

    const existing = groups.get(rootId);
    const group =
      existing ??
      ({
        id: rootId,
        name: "",
        total: 0,
        done: 0,
        active: 0,
        blocked: 0,
        lastActivity: 0,
        progress: 0,
      } satisfies Workstream);

    group.total += 1;
    if (task.terminal === "done") group.done += 1;
    if (task.condition === "active") group.active += 1;
    if (task.terminal === "blocked") group.blocked += 1;

    const updatedAt = typeof task.updatedAt === "number" && Number.isFinite(task.updatedAt) ? task.updatedAt : 0;
    group.lastActivity = Math.max(group.lastActivity, updatedAt);

    groups.set(rootId, group);
  }

  const workstreams: Workstream[] = [];

  for (const group of groups.values()) {
    if (group.total < MIN_WORKSTREAM_SIZE) continue;

    const rootTask = taskById.get(group.id);
    const fallbackTitle = `Task ${group.id}`;
    const title = typeof rootTask?.title === "string" && rootTask.title.trim().length > 0 ? rootTask.title : fallbackTitle;

    workstreams.push({
      ...group,
      name: title,
      progress: group.total > 0 ? group.done / group.total : 0,
    });
  }

  return workstreams.sort((a, b) => b.lastActivity - a.lastActivity);
}

function buildTaskTitleMap(tasks: Task[]): Record<string, string> {
  const titles: Record<string, string> = {};
  for (const task of tasks) {
    if (typeof task.id !== "string") continue;
    if (typeof task.title !== "string") continue;
    titles[task.id] = task.title;
  }
  return titles;
}

export default function Overview() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [attention, setAttention] = useState<AttentionResponse | null>(null);
  const [attentionError, setAttentionError] = useState<string | null>(null);

  const [runtime, setRuntime] = useState<RuntimeData | null>(null);
  const [runtimeLoading, setRuntimeLoading] = useState(true);
  const [runtimeError, setRuntimeError] = useState<string | null>(null);

  const [tasks, setTasks] = useState<Task[]>([]);
  const [tasksLoading, setTasksLoading] = useState(true);
  const [tasksError, setTasksError] = useState<string | null>(null);

  const [modelSeverity, setModelSeverity] = useState<string | null>(null);
  const [modelError, setModelError] = useState<string | null>(null);

  const [incidents, setIncidents] = useState<Incident[] | null>(null);
  const [incidentsLoading, setIncidentsLoading] = useState(true);
  const [incidentsError, setIncidentsError] = useState<string | null>(null);

  const [prefs, setPrefs] = useState<UserPrefs>({});

  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);

  const markSuccess = useCallback(() => {
    setLastSuccessAt(Date.now());
  }, []);

  const fetchHealth = useCallback(async () => {
    try {
      const data = await getHealth();
      setHealth(data);
      setHealthError(null);
      markSuccess();
    } catch (error) {
      setHealthError(errorMessage(error));
    } finally {
      setHealthLoading(false);
    }
  }, [markSuccess]);

  const fetchAttention = useCallback(async () => {
    try {
      const data = await getAttention();
      setAttention(data);
      setAttentionError(null);
      markSuccess();
    } catch (error) {
      setAttentionError(errorMessage(error));
    }
  }, [markSuccess]);

  const fetchRuntime = useCallback(async () => {
    try {
      const data = await getRuntime();
      setRuntime(normalizeRuntime(data));
      setRuntimeError(null);
      markSuccess();
    } catch (error) {
      setRuntimeError(errorMessage(error));
    } finally {
      setRuntimeLoading(false);
    }
  }, [markSuccess]);

  const fetchTasks = useCallback(async () => {
    try {
      const data = await listTasksFull();
      setTasks(Array.isArray(data.tasks) ? data.tasks : []);
      setTasksError(null);
      markSuccess();
    } catch (error) {
      setTasksError(errorMessage(error));
    } finally {
      setTasksLoading(false);
    }
  }, [markSuccess]);

  const fetchModels = useCallback(async () => {
    try {
      const payload = await getModelHealth();
      setModelSeverity(extractModelSeverity(payload));
      setModelError(null);
      markSuccess();
    } catch (error) {
      setModelSeverity(null);
      setModelError(errorMessage(error));
    }
  }, [markSuccess]);

  const fetchIncidents = useCallback(async () => {
    try {
      const payload = await getIncidents({
        limit: 5,
        since: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(),
      });
      setIncidents(normalizeIncidents(payload));
      setIncidentsError(null);
      markSuccess();
    } catch (error) {
      setIncidentsError(errorMessage(error));
    } finally {
      setIncidentsLoading(false);
    }
  }, [markSuccess]);

  useEffect(() => {
    getPrefs().then(setPrefs).catch(() => {});
  }, []);

  const handleDismissWorkstream = useCallback(
    async (workstreamId: string) => {
      const dismissed = new Set(prefs.dismissedWorkstreams ?? []);
      dismissed.add(workstreamId);
      const updated: UserPrefs = { ...prefs, dismissedWorkstreams: Array.from(dismissed) };
      setPrefs(updated);
      try {
        await putPrefs(updated);
      } catch {
        // Revert on failure
        setPrefs(prefs);
      }
    },
    [prefs],
  );

  usePolling(fetchHealth, 10_000, true);
  usePolling(fetchAttention, 30_000, true);
  usePolling(fetchRuntime, 5_000, true);
  usePolling(fetchTasks, 60_000, true);
  usePolling(fetchModels, 60_000, true);
  usePolling(fetchIncidents, 60_000, true);

  const taskTitles = useMemo(() => buildTaskTitleMap(tasks), [tasks]);
  const dismissedSet = useMemo(() => new Set(prefs.dismissedWorkstreams ?? []), [prefs.dismissedWorkstreams]);
  const workstreams = useMemo(() => {
    const all = buildWorkstreams(tasks);
    return all.filter((ws) => !dismissedSet.has(ws.id));
  }, [tasks, dismissedSet]);
  const statusCounts = useMemo(() => buildStatusCounts(tasks), [tasks]);

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Overview</h1>
          <p className="mt-1 text-sm text-slate-600">System-wide status at a glance.</p>
        </div>

        <p className="text-sm text-slate-500">{lastSuccessAt ? `Updated ${formatTimeAgo(lastSuccessAt)}` : "Updated never"}</p>
      </header>

      <SystemHealth
        health={health}
        healthError={healthError}
        slotsActive={runtime ? runtime.activeRuns.length : null}
        slotsMax={runtime?.maxConcurrent ?? null}
        runtimeError={runtimeError}
        modelSeverity={modelSeverity}
        modelError={modelError}
      />

      <div className="grid gap-4 md:grid-cols-2">
        <AttentionSummary attention={attention} error={attentionError} />
        <ActiveNow runtime={runtime} runtimeError={runtimeError} taskTitles={taskTitles} />
      </div>

      <WorkstreamProgress workstreams={workstreams} loading={tasksLoading} error={tasksError} onDismiss={handleDismissWorkstream} />

      <div className="grid gap-4 md:grid-cols-2">
        <StatusBreakdown counts={statusCounts} loading={tasksLoading} error={tasksError} />
        <RecentIncidents incidents={incidents} loading={incidentsLoading} error={incidentsError} />
      </div>

      {healthLoading || runtimeLoading ? <p className="text-xs text-slate-500">Loading system snapshot...</p> : null}
    </div>
  );
}
