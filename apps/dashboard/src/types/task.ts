export type Phase = "analysis" | "decomposition" | "execution" | "review";
export type Condition = "ready" | "leased" | "active" | "waiting" | "retryWait" | "exhausted";
export type Terminal = "done" | "failed" | "blocked" | "canceled";

export interface AttemptBudget {
  used: number;
  max: number;
}

export interface AttemptBudgets {
  analysis: AttemptBudget;
  decomposition: AttemptBudget;
  execution: AttemptBudget;
  review: AttemptBudget;
}

export interface StateRef {
  branch: string;
  commit: string;
  parentCommit: string;
}

export interface FailureSummary {
  childId: string | null;
  approach: string;
  whatFailed: string;
  whatWasLearned: string;
  artifactRef: StateRef | null;
}

export interface TaskMetadata extends Record<string, unknown> {
  priority?: string;
  assignee?: string;
  reviewer?: string;
  consulted?: string;
  evidence?: string;
}

export interface TaskLike {
  phase: Phase | null;
  condition: Condition | null;
  terminal: Terminal | null;
}

export type DisplayStatus =
  | "running"
  | "ready"
  | "starting"
  | "retry"
  | "waiting"
  | "exhausted"
  | "review"
  | "analysis"
  | "done"
  | "blocked"
  | "failed"
  | "canceled"
  | "pending";

export interface Filters {
  status: DisplayStatus[];
  priority: string[];
  agent: string | null;
  phase: string | null;
  search: string;
}
