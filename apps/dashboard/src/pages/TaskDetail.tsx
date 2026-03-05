import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { getRuntime, getTaskSessions, type TaskSessionRecord } from "@/api/dashboard";
import { getTask, getTaskEvents, listTasksFull, updateStatus, type Task } from "@/api/taskcore";
import type { ActionRequest } from "@/components/ActionMenu";
import AttemptBudgets from "@/components/AttemptBudgets";
import CostBudget from "@/components/CostBudget";
import EventTimeline from "@/components/EventTimeline";
import FailureSummaries from "@/components/FailureSummaries";
import ReviewStateCard from "@/components/ReviewState";
import Spinner from "@/components/Spinner";
import StateMachineCard from "@/components/StateMachineCard";
import TaskHeader from "@/components/TaskHeader";
import TaskTree from "@/components/TaskTree";
import TimeAgo from "@/components/TimeAgo";
import { usePolling } from "@/hooks/usePolling";
import { formatDate, formatNumber } from "@/lib/format";
import type { SessionFromEvents, TaskEvent } from "@/types/events";

type TabKey = "overview" | "timeline" | "children" | "sessions";

const TAB_LABELS: Array<{ key: TabKey; label: string }> = [
  { key: "overview", label: "Overview" },
  { key: "timeline", label: "Timeline" },
  { key: "children", label: "Children" },
  { key: "sessions", label: "Sessions" },
];

interface ToastState {
  tone: "success" | "error";
  message: string;
}

function readMetaString(task: Task, key: string): string | null {
  const value = task.metadata[key];
  return typeof value === "string" && value.trim().length > 0 ? value : null;
}

function activeTabFromQuery(value: string | null): TabKey {
  if (value === "timeline" || value === "children" || value === "sessions") {
    return value;
  }
  return "overview";
}

function runtimeTaskIds(payload: unknown): Set<string> {
  if (!payload || typeof payload !== "object") {
    return new Set<string>();
  }

  const activeRuns = (payload as { activeRuns?: unknown }).activeRuns;
  if (!Array.isArray(activeRuns)) {
    return new Set<string>();
  }

  const taskIds = new Set<string>();
  for (const run of activeRuns) {
    if (!run || typeof run !== "object") continue;
    const raw = (run as { taskId?: unknown }).taskId;
    if (typeof raw === "string") taskIds.add(raw);
    if (typeof raw === "number") taskIds.add(String(raw));
  }
  return taskIds;
}

function extractSessionsFromEvents(events: TaskEvent[]): SessionFromEvents[] {
  const index = new Map<string, SessionFromEvents>();

  for (const event of events) {
    if (event.type === "LeaseGranted") {
      const sessionId = typeof event.sessionId === "string" ? event.sessionId : null;
      const agentId = typeof event.agentId === "string" ? event.agentId : null;
      const phase = typeof event.phase === "string" ? event.phase : null;

      if (!sessionId || !agentId) continue;
      const key = `${agentId}:${sessionId}`;
      const current = index.get(key);

      index.set(key, {
        sessionId,
        agentId,
        phase,
        startedAt: typeof event.ts === "number" ? event.ts : current?.startedAt ?? null,
        modelId: current?.modelId ?? null,
      });
      continue;
    }

    if (event.type === "AgentStarted") {
      const ctx = (event.agentContext ?? {}) as Record<string, unknown>;
      const sessionId = typeof ctx.sessionId === "string" ? ctx.sessionId : null;
      const agentId = typeof ctx.agentId === "string" ? ctx.agentId : null;
      const modelId = typeof ctx.modelId === "string" ? ctx.modelId : null;

      if (!sessionId || !agentId) continue;
      const key = `${agentId}:${sessionId}`;
      const current = index.get(key);

      index.set(key, {
        sessionId,
        agentId,
        phase: current?.phase ?? null,
        startedAt: typeof event.ts === "number" ? event.ts : current?.startedAt ?? null,
        modelId,
      });
    }
  }

  return Array.from(index.values()).sort((a, b) => (b.startedAt ?? 0) - (a.startedAt ?? 0));
}

function mergedSessions(eventSessions: SessionFromEvents[], apiSessions: TaskSessionRecord[]): TaskSessionRecord[] {
  const merged = new Map<string, TaskSessionRecord>();

  for (const row of eventSessions) {
    const key = `${row.agentId}:${row.sessionId}`;
    merged.set(key, {
      sessionId: row.sessionId,
      agentId: row.agentId,
      phase: row.phase,
      startedAt: row.startedAt,
      status: row.startedAt && Date.now() - row.startedAt < 15 * 60_000 ? "Open" : "Closed",
      modelId: row.modelId,
    });
  }

  for (const row of apiSessions) {
    const agentId = typeof row.agentId === "string" ? row.agentId : "unknown";
    const sessionId = typeof row.sessionId === "string" ? row.sessionId : "";
    if (!sessionId) continue;

    const key = `${agentId}:${sessionId}`;
    const existing = merged.get(key);
    merged.set(key, {
      ...existing,
      ...row,
      sessionId,
      agentId,
      phase: (row.phase ?? existing?.phase ?? null) as string | null,
      startedAt: (row.startedAt ?? existing?.startedAt ?? null) as number | null,
      status: (row.status ?? existing?.status ?? null) as string | null,
    });
  }

  return Array.from(merged.values()).sort((a, b) => {
    const left = typeof a.startedAt === "number" ? a.startedAt : 0;
    const right = typeof b.startedAt === "number" ? b.startedAt : 0;
    return right - left;
  });
}

function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "-";
  }
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function shortSessionId(value: string): string {
  if (value.length <= 16) return value;
  return `${value.slice(0, 8)}...${value.slice(-8)}`;
}

export default function TaskDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [task, setTask] = useState<Task | null>(null);
  const [taskLoading, setTaskLoading] = useState(true);
  const [taskError, setTaskError] = useState<string | null>(null);
  const initialTaskFetchRef = useRef(true);

  const [events, setEvents] = useState<TaskEvent[]>([]);
  const [eventsError, setEventsError] = useState<string | null>(null);

  const [allTasks, setAllTasks] = useState<Task[]>([]);
  const [tasksError, setTasksError] = useState<string | null>(null);

  const [runtimeIds, setRuntimeIds] = useState<Set<string>>(new Set());
  const [runtimeAvailable, setRuntimeAvailable] = useState(true);

  const [sessionRows, setSessionRows] = useState<TaskSessionRecord[]>([]);
  const [sessionsApiAvailable, setSessionsApiAvailable] = useState(true);

  const [actionBusy, setActionBusy] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [evidenceExpanded, setEvidenceExpanded] = useState(false);

  const activeTab = activeTabFromQuery(searchParams.get("tab"));

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2600);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    initialTaskFetchRef.current = true;
    setTask(null);
    setTaskLoading(true);
    setEvents([]);
  }, [id]);

  const refreshTask = useCallback(async () => {
    if (!id) return;
    if (initialTaskFetchRef.current) setTaskLoading(true);

    try {
      const response = await getTask(id);
      setTask(response.task);
      setTaskError(null);
    } catch (err) {
      setTask(null);
      setTaskError(err instanceof Error ? err.message : String(err));
    } finally {
      setTaskLoading(false);
      initialTaskFetchRef.current = false;
    }
  }, [id]);

  const refreshEvents = useCallback(async () => {
    if (!id) return;
    try {
      const response = await getTaskEvents(id);
      setEvents(response.events);
      setEventsError(null);
    } catch (err) {
      setEventsError(err instanceof Error ? err.message : String(err));
    }
  }, [id]);

  const refreshAllTasks = useCallback(async () => {
    try {
      const response = await listTasksFull();
      setAllTasks(response.tasks);
      setTasksError(null);
    } catch (err) {
      setTasksError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const refreshRuntime = useCallback(async () => {
    try {
      const response = await getRuntime();
      setRuntimeIds(runtimeTaskIds(response));
      setRuntimeAvailable(true);
    } catch {
      setRuntimeAvailable(false);
      setRuntimeIds(new Set<string>());
    }
  }, []);

  const refreshSessions = useCallback(async () => {
    if (!id) return;
    try {
      const response = await getTaskSessions(id);
      setSessionRows(response.sessions);
      setSessionsApiAvailable(true);
    } catch {
      setSessionsApiAvailable(false);
      setSessionRows([]);
    }
  }, [id]);

  usePolling(refreshTask, 15_000, Boolean(id), id);
  usePolling(refreshEvents, 30_000, Boolean(id), id);
  usePolling(refreshAllTasks, 30_000, Boolean(id));
  usePolling(refreshRuntime, 15_000, Boolean(id));
  usePolling(refreshSessions, 30_000, Boolean(id), id);

  const sortedEvents = useMemo(() => [...events].sort((a, b) => b.ts - a.ts), [events]);

  const taskMap = useMemo(() => {
    const map = new Map<string, Task>();
    for (const row of allTasks) {
      map.set(row.id, row);
    }
    if (task) {
      map.set(task.id, task);
    }
    return map;
  }, [allTasks, task]);

  const sessionsFromEvents = useMemo(() => extractSessionsFromEvents(events), [events]);
  const sessions = useMemo(() => mergedSessions(sessionsFromEvents, sessionRows), [sessionRows, sessionsFromEvents]);

  const isRunning = task ? runtimeIds.has(task.id) : false;

  const setTab = useCallback(
    (tab: TabKey) => {
      const next = new URLSearchParams(searchParams);
      if (tab === "overview") {
        next.delete("tab");
      } else {
        next.set("tab", tab);
      }
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const onAction = useCallback(
    async (request: ActionRequest) => {
      if (!id) return;
      setActionBusy(true);
      try {
        await updateStatus(id, request.body);
        setToast({ tone: "success", message: `${request.label} requested.` });
        await Promise.all([refreshTask(), refreshEvents(), refreshAllTasks(), refreshRuntime(), refreshSessions()]);
      } catch (err) {
        setToast({
          tone: "error",
          message: err instanceof Error ? err.message : String(err),
        });
      } finally {
        setActionBusy(false);
      }
    },
    [id, refreshAllTasks, refreshEvents, refreshRuntime, refreshSessions, refreshTask],
  );

  if (!id) {
    return <p className="text-sm text-red-600">Missing task ID in route.</p>;
  }

  if (taskLoading && !task) {
    return <Spinner label={`Loading task ${id}`} />;
  }

  if (taskError && !task) {
    const missing = taskError.toLowerCase().includes("not found");
    return (
      <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-6">
        <h1 className="text-xl font-semibold text-slate-900">{missing ? "Task not found" : "Failed to load task"}</h1>
        <p className="text-sm text-slate-600">{taskError}</p>
        <button
          type="button"
          onClick={() => navigate("/tasks")}
          className="rounded border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
        >
          Go to Task List
        </button>
      </div>
    );
  }

  if (!task) {
    return <p className="text-sm text-red-600">Task unavailable.</p>;
  }

  const parentLink = task.parentId ? `/tasks/${task.parentId}?tab=children` : null;
  const evidence = readMetaString(task, "evidence");
  const evidencePreview = evidence && !evidenceExpanded ? evidence.slice(0, 240) : evidence;

  return (
    <div className="space-y-4">
      <TaskHeader
        task={task}
        actionBusy={actionBusy}
        isRunning={isRunning}
        onBack={() => navigate(-1)}
        onAction={onAction}
      />

      {toast ? (
        <div
          className={[
            "rounded border px-3 py-2 text-sm",
            toast.tone === "success" ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-red-200 bg-red-50 text-red-800",
          ].join(" ")}
        >
          {toast.message}
        </div>
      ) : null}

      {taskError ? <p className="text-xs text-amber-700">Task refresh warning: {taskError}</p> : null}

      <div className="rounded-lg border border-slate-200 bg-white p-2">
        <div className="flex flex-wrap gap-1">
          {TAB_LABELS.map((tab) => {
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setTab(tab.key)}
                className={[
                  "rounded px-3 py-1.5 text-sm",
                  active ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100",
                ].join(" ")}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {activeTab === "overview" ? (
        <div className="grid gap-4 xl:grid-cols-[1.4fr,1fr]">
          <div className="space-y-4">
            <StateMachineCard task={task} />
            <AttemptBudgets attempts={task.attempts} />

            <section className="space-y-2 rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-base font-semibold text-slate-900">Description</h2>
              <pre
                className={[
                  "whitespace-pre-wrap text-sm text-slate-700",
                  descriptionExpanded ? "" : "max-h-72 overflow-auto",
                ].join(" ")}
              >
                {task.description || "-"}
              </pre>
              {task.description.length > 600 ? (
                <button
                  type="button"
                  onClick={() => setDescriptionExpanded((value) => !value)}
                  className="text-sm text-blue-600 hover:text-blue-800"
                >
                  {descriptionExpanded ? "Collapse" : "Expand"}
                </button>
              ) : null}
            </section>

            <FailureSummaries terminalSummary={task.terminalSummary} summaries={task.failureSummaries} />
          </div>

          <div className="space-y-4">
            <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-base font-semibold text-slate-900">Metadata</h2>

              <dl className="space-y-2 text-sm">
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Created</dt>
                  <dd className="text-slate-800">{formatDate(task.createdAt)}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Updated</dt>
                  <dd className="text-slate-800">
                    <TimeAgo value={task.updatedAt} />
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Priority</dt>
                  <dd className="text-slate-800">{readMetaString(task, "priority") ?? "medium"}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Assignee</dt>
                  <dd className="text-slate-800">{readMetaString(task, "assignee") ?? "-"}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Reviewer</dt>
                  <dd className="text-slate-800">{readMetaString(task, "reviewer") ?? "-"}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Consulted</dt>
                  <dd className="text-slate-800">{readMetaString(task, "consulted") ?? "-"}</dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Parent</dt>
                  <dd>
                    {parentLink ? (
                      <Link to={parentLink} className="text-blue-600 hover:text-blue-800">
                        T{task.parentId}
                      </Link>
                    ) : (
                      <span className="text-slate-800">Root task</span>
                    )}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <dt className="text-slate-500">Children</dt>
                  <dd>
                    <button
                      type="button"
                      className="text-blue-600 hover:text-blue-800"
                      onClick={() => setTab("children")}
                    >
                      {formatNumber(task.children.length)}
                    </button>
                  </dd>
                </div>
              </dl>

              {evidence ? (
                <div className="space-y-1 border-t border-slate-100 pt-2">
                  <p className="text-sm text-slate-500">Evidence</p>
                  <pre className="whitespace-pre-wrap text-sm text-slate-700">{evidencePreview}</pre>
                  {evidence.length > 240 ? (
                    <button
                      type="button"
                      onClick={() => setEvidenceExpanded((value) => !value)}
                      className="text-sm text-blue-600 hover:text-blue-800"
                    >
                      {evidenceExpanded ? "Collapse" : "Expand"}
                    </button>
                  ) : null}
                </div>
              ) : null}
            </section>

            <CostBudget cost={task.cost} />
            <ReviewStateCard reviewState={task.reviewState} reviewConfig={task.reviewConfig} />

            {task.dependencies.length > 0 ? (
              <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
                <h2 className="text-base font-semibold text-slate-900">Dependencies</h2>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-sm">
                    <thead className="text-left text-slate-500">
                      <tr>
                        <th className="px-2 py-1">Dep ID</th>
                        <th className="px-2 py-1">Type</th>
                        <th className="px-2 py-1">Target</th>
                        <th className="px-2 py-1">Status</th>
                        <th className="px-2 py-1">Blocking</th>
                      </tr>
                    </thead>
                    <tbody>
                      {task.dependencies.map((dep) => (
                        <tr key={dep.id} className="border-t border-slate-100">
                          <td className="px-2 py-1 font-mono text-slate-700">{dep.id}</td>
                          <td className="px-2 py-1 text-slate-700">{dep.type}</td>
                          <td className="px-2 py-1 text-slate-700">{dep.target}</td>
                          <td className="px-2 py-1 text-slate-700">{dep.status}</td>
                          <td className="px-2 py-1 text-slate-700">{dep.blocking ? "yes" : "no"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            ) : null}
          </div>
        </div>
      ) : null}

      {activeTab === "timeline" ? (
        <div className="space-y-2">
          {eventsError ? <p className="text-sm text-amber-700">Event refresh warning: {eventsError}</p> : null}
          <EventTimeline events={sortedEvents} />
        </div>
      ) : null}

      {activeTab === "children" ? (
        <div className="space-y-2">
          {tasksError ? <p className="text-sm text-amber-700">Task tree refresh warning: {tasksError}</p> : null}
          <TaskTree rootTask={task} taskMap={taskMap} runtimeTaskIds={runtimeIds} />
        </div>
      ) : null}

      {activeTab === "sessions" ? (
        <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="text-base font-semibold text-slate-900">Sessions</h2>

          {!sessionsApiAvailable ? (
            <p className="text-sm text-slate-600">Session enrichment from sidecar is unavailable.</p>
          ) : null}

          {sessions.length === 0 ? (
            <p className="text-sm text-slate-600">
              {sessionsApiAvailable ? "No sessions recorded for this task." : "Session data requires the dashboard sidecar API."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-left text-slate-500">
                  <tr>
                    <th className="px-2 py-1">Session</th>
                    <th className="px-2 py-1">Agent</th>
                    <th className="px-2 py-1">Phase</th>
                    <th className="px-2 py-1">Started</th>
                    <th className="px-2 py-1">Messages</th>
                    <th className="px-2 py-1">Size</th>
                    <th className="px-2 py-1">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((session) => {
                    const started = typeof session.startedAt === "number" ? session.startedAt : null;
                    const messages = typeof session.messages === "number" ? session.messages : null;
                    const sizeBytes = typeof session.sizeBytes === "number" ? session.sizeBytes : null;
                    return (
                      <tr key={`${session.agentId}:${session.sessionId}`} className="border-t border-slate-100">
                        <td className="px-2 py-1">
                          <Link
                            className="font-mono text-blue-600 hover:text-blue-800"
                            to={`/sessions/${encodeURIComponent(session.agentId)}/${encodeURIComponent(session.sessionId)}`}
                          >
                            {shortSessionId(session.sessionId)}
                          </Link>
                        </td>
                        <td className="px-2 py-1 text-slate-700">{session.agentId}</td>
                        <td className="px-2 py-1 text-slate-700">{session.phase ?? "-"}</td>
                        <td className="px-2 py-1 text-slate-700">{started ? formatDate(started) : "-"}</td>
                        <td className="px-2 py-1 text-slate-700">{messages ?? "-"}</td>
                        <td className="px-2 py-1 text-slate-700">{formatBytes(sizeBytes)}</td>
                        <td className="px-2 py-1 text-slate-700">{session.status ?? "-"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {!runtimeAvailable ? <p className="text-xs text-slate-500">Runtime sidecar unavailable; active dispatch indicators hidden.</p> : null}
    </div>
  );
}
