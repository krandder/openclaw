import type { DisplayStatus } from "@/types/task";

export interface StatusInput {
  status?: DisplayStatus;
  terminal?: string | null;
  phase?: string | null;
  condition?: string | null;
}

export interface StatusOutput {
  key: DisplayStatus;
  label: string;
  tone: "green" | "red" | "slate" | "violet" | "blue" | "yellow" | "cyan" | "orange";
}

export const STATUS_FILTER_OPTIONS: Array<{ value: DisplayStatus; label: string }> = [
  { value: "running", label: "Running" },
  { value: "ready", label: "Ready" },
  { value: "retry", label: "Retry" },
  { value: "exhausted", label: "Exhausted" },
  { value: "review", label: "Review" },
  { value: "analysis", label: "Analysis" },
  { value: "blocked", label: "Blocked" },
  { value: "failed", label: "Failed" },
  { value: "done", label: "Done" },
  { value: "canceled", label: "Canceled" },
];

export const PRIORITY_OPTIONS = ["critical", "high", "medium", "low", "backlog"] as const;
export type NormalizedPriority = (typeof PRIORITY_OPTIONS)[number];

const PRIORITY_SORT_RANK: Record<NormalizedPriority, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  backlog: 4,
};

const ALL_DISPLAY_STATUSES: DisplayStatus[] = [
  "running",
  "ready",
  "starting",
  "retry",
  "waiting",
  "exhausted",
  "review",
  "analysis",
  "done",
  "blocked",
  "failed",
  "canceled",
  "pending",
];

const STATUS_LABELS: Record<DisplayStatus, string> = {
  running: "Running",
  ready: "Ready",
  starting: "Starting",
  retry: "Retry",
  waiting: "Waiting",
  exhausted: "Exhausted",
  review: "Review",
  analysis: "Analysis",
  done: "Done",
  blocked: "Blocked",
  failed: "Failed",
  canceled: "Canceled",
  pending: "Pending",
};

const STATUS_TONES: Record<DisplayStatus, StatusOutput["tone"]> = {
  running: "blue",
  ready: "cyan",
  starting: "cyan",
  retry: "yellow",
  waiting: "yellow",
  exhausted: "yellow",
  review: "violet",
  analysis: "orange",
  done: "green",
  blocked: "red",
  failed: "red",
  canceled: "slate",
  pending: "slate",
};

const STATUS_SORT_RANK: Record<DisplayStatus, number> = {
  running: 0,
  review: 1,
  analysis: 2,
  ready: 3,
  starting: 4,
  retry: 5,
  waiting: 6,
  exhausted: 7,
  blocked: 8,
  failed: 9,
  done: 10,
  canceled: 11,
  pending: 12,
};

export function normalizePriority(priority: unknown): NormalizedPriority {
  if (typeof priority !== "string") return "medium";
  const normalized = priority.toLowerCase();
  return PRIORITY_OPTIONS.includes(normalized as NormalizedPriority) ? (normalized as NormalizedPriority) : "medium";
}

export function computeDisplayStatus(input: {
  phase?: string | null;
  condition?: string | null;
  terminal?: string | null;
}): DisplayStatus {
  const terminal = input.terminal ?? null;
  const phase = input.phase ?? null;
  const condition = input.condition ?? null;

  if (terminal === "done") return "done";
  if (terminal === "blocked") return "blocked";
  if (terminal === "failed") return "failed";
  if (terminal === "canceled") return "canceled";

  if (condition === "active") return "running";
  if (condition === "ready") return "ready";
  if (condition === "leased") return "starting";
  if (condition === "retryWait") return "retry";
  if (condition === "exhausted") return "exhausted";
  if (condition === "waiting") return "waiting";

  if (phase === "review") return "review";
  if (phase === "analysis") return "analysis";

  return "pending";
}

export function getStatusDisplay(input: StatusInput): StatusOutput {
  const key =
    input.status ??
    computeDisplayStatus({
      terminal: input.terminal ?? null,
      phase: input.phase ?? null,
      condition: input.condition ?? null,
    });

  return {
    key,
    label: STATUS_LABELS[key],
    tone: STATUS_TONES[key],
  };
}

export function isDisplayStatus(value: string): value is DisplayStatus {
  return ALL_DISPLAY_STATUSES.includes(value as DisplayStatus);
}

export function getStatusSortRank(status: DisplayStatus): number {
  return STATUS_SORT_RANK[status];
}

export function getPrioritySortRank(priority: unknown): number {
  return PRIORITY_SORT_RANK[normalizePriority(priority)];
}

export function matchesStatusFilter(status: DisplayStatus, selected: DisplayStatus[]): boolean {
  if (selected.length === 0) {
    return true;
  }
  if (selected.includes(status)) {
    return true;
  }

  // Keep "Ready" and "Retry" practical despite richer internal states.
  if (selected.includes("ready") && status === "starting") {
    return true;
  }
  if (selected.includes("retry") && status === "waiting") {
    return true;
  }

  return false;
}
