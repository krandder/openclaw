import { useEffect, useMemo, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router";
import type { Task } from "@/api/taskcore";
import AgentBadge from "@/components/AgentBadge";
import PriorityBadge from "@/components/PriorityBadge";
import Spinner from "@/components/Spinner";
import StatusBadge from "@/components/StatusBadge";
import TimeAgo from "@/components/TimeAgo";
import { useTasks } from "@/hooks/useTasks";
import { formatNumber } from "@/lib/format";
import {
  PRIORITY_OPTIONS,
  STATUS_FILTER_OPTIONS,
  computeDisplayStatus,
  getPrioritySortRank,
  getStatusSortRank,
  isDisplayStatus,
  matchesStatusFilter,
  normalizePriority,
} from "@/lib/status";
import type { DisplayStatus } from "@/types/task";

const PAGE_SIZE = 50;

const PHASE_OPTIONS = ["analysis", "execution", "review", "decomposition", "terminal"] as const;
const ACTIVE_CHIP_STATUSES: DisplayStatus[] = ["running", "ready", "retry", "review", "analysis"];
const ATTENTION_CHIP_STATUSES: DisplayStatus[] = ["blocked", "failed", "exhausted"];

type SortKey = "id" | "status" | "priority" | "agent" | "phase" | "updated";
type SortDirection = "asc" | "desc";

function parseCsv(value: string | null): string[] {
  if (!value) return [];
  return value
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

function getAssignee(task: Task): string | null {
  const assignee = task.metadata.assignee;
  return typeof assignee === "string" && assignee.trim().length > 0 ? assignee : null;
}

function getPhaseLabel(task: Task): string {
  if (task.terminal) {
    return task.terminal;
  }
  return task.phase ?? "-";
}

function getAttemptText(task: Task): string {
  if (!task.phase) {
    return "-";
  }
  const bucket = task.attempts[task.phase];
  if (!bucket) {
    return "-";
  }
  return `${bucket.used}/${bucket.max}`;
}

function compareStrings(a: string, b: string): number {
  return a.localeCompare(b, "en", { sensitivity: "base" });
}

function compareTasks(a: Task, b: Task, key: SortKey): number {
  if (key === "id") {
    const aId = Number.parseInt(a.id, 10);
    const bId = Number.parseInt(b.id, 10);
    return aId - bId;
  }

  if (key === "status") {
    const aStatus = computeDisplayStatus(a);
    const bStatus = computeDisplayStatus(b);
    return getStatusSortRank(aStatus) - getStatusSortRank(bStatus);
  }

  if (key === "priority") {
    return getPrioritySortRank(a.metadata.priority) - getPrioritySortRank(b.metadata.priority);
  }

  if (key === "agent") {
    return compareStrings(getAssignee(a) ?? "~", getAssignee(b) ?? "~");
  }

  if (key === "phase") {
    return compareStrings(getPhaseLabel(a), getPhaseLabel(b));
  }

  return a.updatedAt - b.updatedAt;
}

function arraysEqual(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  const aSorted = [...a].sort();
  const bSorted = [...b].sort();
  for (let i = 0; i < aSorted.length; i += 1) {
    if (aSorted[i] !== bSorted[i]) return false;
  }
  return true;
}

function buildPageButtons(totalPages: number): Array<number | "ellipsis"> {
  if (totalPages <= 1) return [1];

  const head = Array.from({ length: Math.min(5, totalPages) }, (_, index) => index + 1);
  const tailStart = Math.max(totalPages - 1, 1);
  const tail = Array.from({ length: totalPages - tailStart + 1 }, (_, index) => tailStart + index);

  const numbers = Array.from(new Set([...head, ...tail])).sort((a, b) => a - b);
  const out: Array<number | "ellipsis"> = [];

  for (let i = 0; i < numbers.length; i += 1) {
    const current = numbers[i] ?? 1;
    const previous = numbers[i - 1];
    if (previous !== undefined && current - previous > 1) {
      out.push("ellipsis");
    }
    out.push(current);
  }

  return out;
}

function HeaderSortButton({
  label,
  column,
  currentSort,
  currentDirection,
  onToggle,
}: {
  label: string;
  column: SortKey;
  currentSort: SortKey | null;
  currentDirection: SortDirection | null;
  onToggle: (column: SortKey) => void;
}) {
  let indicator = "";
  if (currentSort === column) {
    indicator = currentDirection === "asc" ? "↑" : "↓";
  } else if (currentSort === null && column === "updated") {
    indicator = "↓";
  }

  return (
    <button
      type="button"
      className="inline-flex items-center gap-1 text-left text-xs font-semibold uppercase tracking-wide text-slate-600 hover:text-slate-900"
      onClick={() => onToggle(column)}
    >
      <span>{label}</span>
      <span className="w-3 text-[11px] text-slate-500">{indicator}</span>
    </button>
  );
}

function SkeletonRows() {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3 h-4 w-48 animate-pulse rounded bg-slate-200" />
      <div className="space-y-2">
        {Array.from({ length: 10 }).map((_, index) => (
          <div key={index} className="h-10 animate-pulse rounded bg-slate-100" />
        ))}
      </div>
    </div>
  );
}

export default function TaskList() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const { tasks, health, runtime, loading, error, lastUpdatedAt } = useTasks({ pollMs: 30_000 });

  const statusParam = searchParams.get("status");
  const isStatusAll = statusParam === "all";
  const selectedStatuses = parseCsv(statusParam).filter((value): value is DisplayStatus => isDisplayStatus(value));

  const selectedPriorities = parseCsv(searchParams.get("priority")).filter((value) =>
    PRIORITY_OPTIONS.includes(value as (typeof PRIORITY_OPTIONS)[number]),
  );

  const phaseFilter = searchParams.get("phase");
  const agentFilter = searchParams.get("agent");
  const searchFilter = (searchParams.get("q") ?? "").trim();
  const searchFilterLower = searchFilter.toLowerCase();

  const sortRaw = searchParams.get("sort");
  const sortDirectionRaw = searchParams.get("dir");
  const sortKey =
    sortRaw === "id" ||
    sortRaw === "status" ||
    sortRaw === "priority" ||
    sortRaw === "agent" ||
    sortRaw === "phase" ||
    sortRaw === "updated"
      ? (sortRaw as SortKey)
      : null;
  const sortDirection = sortDirectionRaw === "asc" || sortDirectionRaw === "desc" ? (sortDirectionRaw as SortDirection) : null;

  const pageParam = Number.parseInt(searchParams.get("page") ?? "1", 10);
  const requestedPage = Number.isFinite(pageParam) && pageParam > 0 ? pageParam : 1;

  const setParams = (mutator: (next: URLSearchParams) => void, replace = false) => {
    const next = new URLSearchParams(searchParams);
    mutator(next);
    setSearchParams(next, { replace });
  };

  const handleSortToggle = (column: SortKey) => {
    setParams((next) => {
      const currentSort = next.get("sort");
      const currentDirection = next.get("dir");

      if (currentSort !== column) {
        next.set("sort", column);
        next.set("dir", "asc");
      } else if (currentDirection === "asc") {
        next.set("dir", "desc");
      } else {
        next.delete("sort");
        next.delete("dir");
      }

      next.delete("page");
    });
  };

  const setStatusFilter = (statuses: DisplayStatus[] | "all") => {
    setParams((next) => {
      if (statuses === "all") {
        next.set("status", "all");
      } else if (statuses.length === 0) {
        next.delete("status");
      } else {
        next.set("status", statuses.join(","));
      }
      next.delete("page");
    });
  };

  const setPriorityFilter = (priorities: string[]) => {
    setParams((next) => {
      if (priorities.length === 0) {
        next.delete("priority");
      } else {
        next.set("priority", priorities.join(","));
      }
      next.delete("page");
    });
  };

  const clearFilterParams = (next: URLSearchParams) => {
    next.delete("status");
    next.delete("priority");
    next.delete("agent");
    next.delete("phase");
    next.delete("q");
    next.delete("page");
  };

  const setQuickChip = (kind: "attention" | "active" | "backlog" | "all") => {
    setParams((next) => {
      clearFilterParams(next);

      if (kind === "attention") {
        next.set("status", ATTENTION_CHIP_STATUSES.join(","));
        return;
      }

      if (kind === "active") {
        next.set("status", ACTIVE_CHIP_STATUSES.join(","));
        return;
      }

      if (kind === "backlog") {
        next.set("priority", "backlog");
        return;
      }

      next.delete("sort");
      next.delete("dir");
    });
  };

  const activeRunTaskIds = useMemo(() => {
    const ids = new Set<string>();
    for (const run of runtime?.activeRuns ?? []) {
      if (run && run.taskId !== undefined && run.taskId !== null) {
        ids.add(String(run.taskId));
      }
    }
    return ids;
  }, [runtime]);

  const knownAgents = useMemo(() => {
    const agents = new Set<string>();
    for (const task of tasks) {
      const assignee = getAssignee(task);
      if (assignee) agents.add(assignee);
    }
    return Array.from(agents).sort((a, b) => compareStrings(a, b));
  }, [tasks]);

  const filteredTasks = useMemo(() => {
    return tasks.filter((task) => {
      const status = computeDisplayStatus(task);
      const priority = normalizePriority(task.metadata.priority);
      const assignee = getAssignee(task);

      // When searching by ID, bypass all other filters so you always find the task.
      const matchesById = searchFilterLower.length > 0 && task.id === searchFilterLower;

      if (!matchesById) {
        if (statusParam === null) {
          if (task.terminal === "done" || task.terminal === "canceled") {
            return false;
          }
        } else if (!isStatusAll && selectedStatuses.length > 0) {
          if (!matchesStatusFilter(status, selectedStatuses)) {
            return false;
          }
        }

        if (selectedPriorities.length > 0 && !selectedPriorities.includes(priority)) {
          return false;
        }

        if (agentFilter && agentFilter !== "all" && assignee !== agentFilter) {
          return false;
        }

        if (phaseFilter && phaseFilter !== "all") {
          if (phaseFilter === "terminal") {
            if (!task.terminal) {
              return false;
            }
          } else if (task.phase !== phaseFilter) {
            return false;
          }
        }
      }

      if (searchFilterLower.length > 0 && !task.id.includes(searchFilterLower) && !task.title.toLowerCase().includes(searchFilterLower)) {
        return false;
      }

      return true;
    });
  }, [tasks, statusParam, isStatusAll, selectedStatuses, selectedPriorities, agentFilter, phaseFilter, searchFilterLower]);

  const sortedTasks = useMemo(() => {
    const out = [...filteredTasks];

    if (!sortKey) {
      out.sort((a, b) => b.updatedAt - a.updatedAt || compareTasks(a, b, "id"));
      return out;
    }

    const direction = sortDirection ?? "asc";
    out.sort((a, b) => {
      const base = compareTasks(a, b, sortKey);
      if (base !== 0) {
        return direction === "asc" ? base : -base;
      }
      return b.updatedAt - a.updatedAt;
    });

    return out;
  }, [filteredTasks, sortKey, sortDirection]);

  const totalPages = Math.max(1, Math.ceil(sortedTasks.length / PAGE_SIZE));
  const currentPage = Math.min(requestedPage, totalPages);

  const pagedTasks = useMemo(() => {
    const startIndex = (currentPage - 1) * PAGE_SIZE;
    return sortedTasks.slice(startIndex, startIndex + PAGE_SIZE);
  }, [sortedTasks, currentPage]);

  useEffect(() => {
    if (requestedPage > totalPages) {
      setParams((next) => {
        if (totalPages <= 1) {
          next.delete("page");
        } else {
          next.set("page", String(totalPages));
        }
      }, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestedPage, totalPages]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "/") return;
      const target = event.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement
      ) {
        return;
      }
      event.preventDefault();
      searchInputRef.current?.focus();
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const statusCounts = useMemo(() => {
    const counts = {
      running: 0,
      ready: 0,
      exhausted: 0,
      review: 0,
      analysis: 0,
      done: 0,
      blocked: 0,
      humanReview: 0,
      waiting: 0,
    };

    for (const task of tasks) {
      if (!task.terminal && task.condition === "active") counts.running += 1;
      if (!task.terminal && (task.condition === "ready" || task.condition === "leased" || task.condition === "retryWait")) {
        counts.ready += 1;
      }
      if (!task.terminal && task.condition === "exhausted") counts.exhausted += 1;
      if (!task.terminal && task.condition === "waiting") counts.waiting += 1;
      if (task.terminal === "blocked" || task.terminal === "failed") counts.blocked += 1;
      if (task.terminal === "done" || task.terminal === "canceled") counts.done += 1;
      if (!task.terminal && task.phase === "review") counts.review += 1;
      if (!task.terminal && task.phase === "analysis") counts.analysis += 1;
      if (
        !task.terminal &&
        task.phase === "review" &&
        typeof task.metadata.reviewer === "string" &&
        task.metadata.reviewer.startsWith("human")
      ) {
        counts.humanReview += 1;
      }
    }

    return counts;
  }, [tasks]);

  const totalCount = health?.taskCount ?? tasks.length;
  const pageStart = sortedTasks.length === 0 ? 0 : (currentPage - 1) * PAGE_SIZE + 1;
  const pageEnd = Math.min(currentPage * PAGE_SIZE, sortedTasks.length);
  const pageButtons = buildPageButtons(totalPages);

  const needsAttentionActive = arraysEqual(selectedStatuses, ATTENTION_CHIP_STATUSES);
  const activeChipActive = arraysEqual(selectedStatuses, ACTIVE_CHIP_STATUSES);
  const backlogChipActive = selectedPriorities.length === 1 && selectedPriorities[0] === "backlog";
  const allChipActive =
    (statusParam === null || statusParam === "all") &&
    selectedPriorities.length === 0 &&
    !agentFilter &&
    !phaseFilter &&
    searchFilter.length === 0 &&
    sortKey === null &&
    sortDirection === null;

  const initialLoading = loading && tasks.length === 0;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Tasks</h1>
          <p className="mt-1 text-sm text-slate-500">
            {formatNumber(totalCount)} total
            {lastUpdatedAt ? (
              <>
                {" · Updated "}
                <TimeAgo value={lastUpdatedAt} />
              </>
            ) : null}
            {runtime === null ? " · runtime unavailable" : ""}
          </p>
        </div>
        {loading && !initialLoading ? <Spinner label="Refreshing" /> : null}
      </div>

      {error ? (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          Failed to load tasks: {error}. Retrying...
        </div>
      ) : null}

      <div className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="grid gap-3 md:grid-cols-5">
          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Status
            <select
              multiple
              value={isStatusAll ? [] : selectedStatuses}
              onChange={(event) => {
                const selected = Array.from(event.currentTarget.selectedOptions)
                  .map((option) => option.value)
                  .filter((value): value is DisplayStatus => isDisplayStatus(value));
                setStatusFilter(selected);
              }}
              className="mt-1 h-28 w-full rounded border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              {STATUS_FILTER_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Priority
            <select
              multiple
              value={selectedPriorities}
              onChange={(event) => {
                const selected = Array.from(event.currentTarget.selectedOptions)
                  .map((option) => option.value)
                  .filter((value) => PRIORITY_OPTIONS.includes(value as (typeof PRIORITY_OPTIONS)[number]));
                setPriorityFilter(selected);
              }}
              className="mt-1 h-28 w-full rounded border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              {PRIORITY_OPTIONS.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Agent
            <select
              value={agentFilter ?? "all"}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value === "all") next.delete("agent");
                  else next.set("agent", value);
                  next.delete("page");
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm"
            >
              <option value="all">All</option>
              {knownAgents.map((agent) => (
                <option key={agent} value={agent}>
                  {agent}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Phase
            <select
              value={phaseFilter ?? "all"}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value === "all") next.delete("phase");
                  else next.set("phase", value);
                  next.delete("page");
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm"
            >
              <option value="all">All</option>
              {PHASE_OPTIONS.map((phase) => (
                <option key={phase} value={phase}>
                  {phase}
                </option>
              ))}
            </select>
          </label>

          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Search
            <input
              ref={searchInputRef}
              value={searchFilter}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value.trim().length === 0) next.delete("q");
                  else next.set("q", value);
                  next.delete("page");
                }, true);
              }}
              placeholder="Search title..."
              className="mt-1 h-9 w-full rounded border border-slate-300 px-3 text-sm font-normal normal-case"
            />
            <div className="mt-2">
              <button
                type="button"
                className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                onClick={() => setQuickChip("all")}
              >
                Reset
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setQuickChip("attention")}
          className={`rounded-full border px-3 py-1 text-xs font-medium ${
            needsAttentionActive ? "border-rose-300 bg-rose-100 text-rose-800" : "border-slate-300 bg-white text-slate-700"
          }`}
        >
          Needs attention
        </button>
        <button
          type="button"
          onClick={() => setQuickChip("active")}
          className={`rounded-full border px-3 py-1 text-xs font-medium ${
            activeChipActive ? "border-blue-300 bg-blue-100 text-blue-800" : "border-slate-300 bg-white text-slate-700"
          }`}
        >
          Active
        </button>
        <button
          type="button"
          onClick={() => setQuickChip("backlog")}
          className={`rounded-full border px-3 py-1 text-xs font-medium ${
            backlogChipActive ? "border-slate-400 bg-slate-200 text-slate-800" : "border-slate-300 bg-white text-slate-700"
          }`}
        >
          Backlog
        </button>
        <button
          type="button"
          onClick={() => setQuickChip("all")}
          className={`rounded-full border px-3 py-1 text-xs font-medium ${
            allChipActive ? "border-emerald-300 bg-emerald-100 text-emerald-800" : "border-slate-300 bg-white text-slate-700"
          }`}
        >
          All
        </button>
      </div>

      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <button
            type="button"
            onClick={() => setStatusFilter(["running"])}
            className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-blue-700">Running</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-blue-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-blue-900">{formatNumber(statusCounts.running)}</p>
            )}
          </button>
          <button
            type="button"
            onClick={() => setStatusFilter(["ready", "retry"])}
            className="rounded-lg border border-cyan-200 bg-cyan-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Ready</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-cyan-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-cyan-900">{formatNumber(statusCounts.ready)}</p>
            )}
            {statusCounts.waiting > 0 ? (
              <p className="mt-0.5 text-xs text-cyan-600">{statusCounts.waiting} waiting</p>
            ) : null}
          </button>
          <button
            type="button"
            onClick={() => setStatusFilter(["exhausted"])}
            className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-amber-700">Exhausted</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-amber-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-amber-900">{formatNumber(statusCounts.exhausted)}</p>
            )}
          </button>
          <button
            type="button"
            onClick={() => setStatusFilter(["review"])}
            className="rounded-lg border border-violet-200 bg-violet-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-violet-700">Review</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-violet-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-violet-900">{formatNumber(statusCounts.review)}</p>
            )}
            {statusCounts.humanReview > 0 ? (
              <p className="mt-0.5 text-xs text-violet-600">{statusCounts.humanReview} human</p>
            ) : null}
          </button>
          <button
            type="button"
            onClick={() => setStatusFilter(["analysis"])}
            className="rounded-lg border border-orange-200 bg-orange-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-orange-700">Analysis</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-orange-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-orange-900">{formatNumber(statusCounts.analysis)}</p>
            )}
          </button>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <button
            type="button"
            onClick={() => setStatusFilter(["done", "canceled"])}
            className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Done</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-emerald-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-emerald-900">{formatNumber(statusCounts.done)}</p>
            )}
          </button>
          <button
            type="button"
            onClick={() => setStatusFilter(["blocked", "failed"])}
            className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-left"
          >
            <p className="text-xs font-semibold uppercase tracking-wide text-rose-700">Blocked</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-rose-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-rose-900">{formatNumber(statusCounts.blocked)}</p>
            )}
          </button>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-left">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">Total</p>
            {initialLoading ? (
              <div className="mt-2 h-7 w-12 animate-pulse rounded bg-slate-200" />
            ) : (
              <p className="mt-1 text-2xl font-semibold text-slate-900">{formatNumber(totalCount)}</p>
            )}
          </div>
        </div>
      </div>

      {initialLoading ? <SkeletonRows /> : null}

      {!initialLoading ? (
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead className="bg-slate-50">
                <tr>
                  <th className="w-[60px] px-3 py-2 text-right">
                    <HeaderSortButton
                      label="ID"
                      column="id"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                  <th className="px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Title</th>
                  <th className="w-[110px] px-3 py-2 text-left">
                    <HeaderSortButton
                      label="Status"
                      column="status"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                  <th className="w-[80px] px-3 py-2 text-left">
                    <HeaderSortButton
                      label="Pri"
                      column="priority"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                  <th className="w-[100px] px-3 py-2 text-left">
                    <HeaderSortButton
                      label="Agent"
                      column="agent"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                  <th className="w-[90px] px-3 py-2 text-left">
                    <HeaderSortButton
                      label="Phase"
                      column="phase"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                  <th className="w-[90px] px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">Attempts</th>
                  <th className="w-[100px] px-3 py-2 text-left">
                    <HeaderSortButton
                      label="Updated"
                      column="updated"
                      currentSort={sortKey}
                      currentDirection={sortDirection}
                      onToggle={handleSortToggle}
                    />
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedTasks.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-3 py-10 text-center text-sm text-slate-500">
                      No tasks match the current filters.
                    </td>
                  </tr>
                ) : (
                  pagedTasks.map((task) => {
                    const displayStatus = computeDisplayStatus(task);
                    const assignee = getAssignee(task);
                    const priority = normalizePriority(task.metadata.priority);
                    const isTerminalDimmed = task.terminal === "done" || task.terminal === "canceled";
                    const isBlockedOrFailed = task.terminal === "blocked" || task.terminal === "failed";
                    const isRunningDispatch = displayStatus === "running" && activeRunTaskIds.has(task.id);

                    const rowClasses = [
                      "cursor-pointer border-l-4 transition-colors hover:bg-slate-50",
                      isTerminalDimmed ? "opacity-60" : "opacity-100",
                      isBlockedOrFailed ? "border-rose-400" : isRunningDispatch ? "border-blue-400" : "border-transparent",
                    ].join(" ");

                    return (
                      <tr
                        key={task.id}
                        className={rowClasses}
                        onClick={() => navigate(`/tasks/${task.id}`)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter") {
                            navigate(`/tasks/${task.id}`);
                          }
                        }}
                        tabIndex={0}
                      >
                        <td className="px-3 py-2 text-right font-mono text-sm text-slate-700">{task.id}</td>
                        <td className="px-3 py-2">
                          <div className="flex items-center gap-2">
                            <span className="max-w-[520px] truncate text-sm font-medium text-slate-900">{task.title}</span>
                            {task.children.length > 0 ? (
                              <span className="text-xs text-slate-500">[+{task.children.length}]</span>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge
                            status={displayStatus}
                            terminal={task.terminal}
                            phase={task.phase}
                            condition={task.condition}
                            isActiveDispatch={isRunningDispatch}
                          />
                        </td>
                        <td className="px-3 py-2">
                          <PriorityBadge priority={priority} compact />
                        </td>
                        <td className="px-3 py-2">
                          <AgentBadge agent={assignee} />
                        </td>
                        <td className="px-3 py-2 text-sm text-slate-700">{getPhaseLabel(task)}</td>
                        <td className="px-3 py-2 text-sm text-slate-600">{getAttemptText(task)}</td>
                        <td className="px-3 py-2">
                          <TimeAgo value={task.updatedAt} />
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">
            <span>
              Showing {pageStart}-{pageEnd} of {formatNumber(sortedTasks.length)} tasks
            </span>

            <div className="flex items-center gap-1">
              <button
                type="button"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:cursor-not-allowed disabled:opacity-50"
                disabled={currentPage <= 1}
                onClick={() => {
                  setParams((next) => {
                    if (currentPage <= 2) next.delete("page");
                    else next.set("page", String(currentPage - 1));
                  });
                }}
              >
                Previous
              </button>

              {pageButtons.map((item, index) =>
                item === "ellipsis" ? (
                  <span key={`ellipsis-${index}`} className="px-1 text-slate-400">
                    …
                  </span>
                ) : (
                  <button
                    key={item}
                    type="button"
                    className={`rounded border px-2 py-1 text-xs ${
                      item === currentPage
                        ? "border-blue-300 bg-blue-100 text-blue-800"
                        : "border-slate-300 bg-white text-slate-700"
                    }`}
                    onClick={() => {
                      setParams((next) => {
                        if (item <= 1) next.delete("page");
                        else next.set("page", String(item));
                      });
                    }}
                  >
                    {item}
                  </button>
                ),
              )}

              <button
                type="button"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:cursor-not-allowed disabled:opacity-50"
                disabled={currentPage >= totalPages}
                onClick={() => {
                  setParams((next) => {
                    next.set("page", String(currentPage + 1));
                  });
                }}
              >
                Next
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
