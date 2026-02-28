import { taskcore } from "@/api/client";
import type { TaskEvent } from "@/types/events";
import type { AttentionData } from "@/types/live";
import type {
  AttemptBudget,
  AttemptBudgets,
  Condition,
  FailureSummary,
  Phase,
  StateRef,
  TaskMetadata,
  Terminal,
} from "@/types/task";

export type TaskPhase = Phase;
export type TaskCondition = Condition;
export type TaskTerminal = Terminal;
export type { AttemptBudget, AttemptBudgets, FailureSummary, StateRef, TaskMetadata };

export interface HealthResponse {
  status: string;
  taskCount: number;
  dispatchable: number;
  sequence: number;
  uptime: number;
}

export interface TaskFilters {
  phase?: string;
  condition?: string;
  terminal?: string;
  parentId?: string;
  full?: boolean;
}

export interface TaskSummary {
  id: string;
  title: string;
  phase: string | null;
  condition: string | null;
  terminal: string | null;
  parentId: string | null;
  assignee: string | null;
  reviewer: string | null;
  priority: string;
  createdAt: number;
  updatedAt: number;
}

export interface CostBudget {
  allocated: number;
  consumed: number;
  childAllocated: number;
  childRecovered: number;
}

export interface Dependency {
  id: string;
  type: "task" | "consultation" | "ack" | "external";
  target: string;
  blocking: boolean;
  timing: "before_start" | "during";
  status: "pending" | "fulfilled" | "timed_out" | "skipped";
}

export interface ReviewVerdict {
  reviewer: string;
  round: number;
  verdict: "approve" | "changes_requested" | "reject" | "needs_discussion";
  reasoning: string;
}

export interface ReviewState {
  round: number;
  verdicts: ReviewVerdict[];
  status: "collecting" | "consensus" | "escalated";
}

export interface ReviewConfig {
  required: boolean;
  attemptBudget: number;
  isolationRules: Array<{
    exclude: string;
    reason: string;
  }>;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  parentId: string | null;
  rootId: string;

  phase: TaskPhase | null;
  condition: TaskCondition | null;
  terminal: TaskTerminal | null;

  currentFenceToken: number;
  leasedTo: string | null;
  leaseExpiresAt: number | null;
  retryAfter: number | null;
  lastAgentExitAt: number | null;

  attempts: AttemptBudgets;
  cost: CostBudget;

  decompositionVersion: number;
  children: string[];
  checkpoints: string[];
  costRecoveredToParent: boolean;
  triggeredCheckpoints: string[];
  completionRule: "and";

  dependencies: Dependency[];

  approachHistory: Array<Record<string, unknown>>;
  failureSummaries: FailureSummary[];
  failureDigestVersion: number;
  terminalSummary: FailureSummary | null;

  stateRef: StateRef | null;
  checkpointRefs: Array<Record<string, unknown>>;

  reviewConfig: ReviewConfig | null;
  reviewState: ReviewState | null;

  sessionPolicy: "fresh" | "continuable";
  currentSessionId: string | null;

  contextIsolation: Array<Record<string, unknown>>;
  contextBudget: number;

  waitState: Record<string, unknown> | null;

  createdAt: number;
  updatedAt: number;
  metadata: TaskMetadata;

  [key: string]: unknown;
}

export type AttentionResponse = AttentionData;

export interface StatusUpdate {
  status: "review" | "done" | "blocked" | "pending" | "execute" | "decompose" | "cancel";
  evidence?: string;
  blocker?: string;
  stateRef?: {
    branch: string;
    commit: string;
    parentCommit: string;
  };
  children?: Array<{
    title: string;
    description: string;
    costAllocation?: number;
    assignee?: string;
    reviewer?: string;
  }>;
}

function buildQuery(filters?: TaskFilters): string {
  if (!filters) {
    return "";
  }
  const params = new URLSearchParams();
  if (filters.phase) params.set("phase", filters.phase);
  if (filters.condition) params.set("condition", filters.condition);
  if (filters.terminal) params.set("terminal", filters.terminal);
  if (filters.parentId) params.set("parentId", filters.parentId);
  if (filters.full) params.set("full", "true");
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function getHealth(): Promise<HealthResponse> {
  return taskcore.get<HealthResponse>("/health");
}

export function listTasks(filters?: TaskFilters): Promise<{ tasks: TaskSummary[] }> {
  return taskcore.get<{ tasks: TaskSummary[] }>(`/tasks${buildQuery(filters)}`);
}

export function listTasksFull(filters?: Omit<TaskFilters, "full">): Promise<{ tasks: Task[] }> {
  return taskcore.get<{ tasks: Task[] }>(`/tasks${buildQuery({ ...filters, full: true })}`);
}

export function getTask(id: string): Promise<{ task: Task }> {
  return taskcore.get<{ task: Task }>(`/tasks/${encodeURIComponent(id)}`);
}

export function getTaskEvents(id: string): Promise<{ events: TaskEvent[] }> {
  return taskcore.get<{ events: TaskEvent[] }>(`/tasks/${encodeURIComponent(id)}/events`);
}

export function getDispatchable(): Promise<{ tasks: TaskSummary[] }> {
  return taskcore.get<{ tasks: TaskSummary[] }>("/dispatchable");
}

export function getAttention(): Promise<AttentionResponse> {
  return taskcore.get<AttentionResponse>("/attention");
}

export function getAttentionTelegram(): Promise<{ text: string }> {
  return taskcore.get<{ text: string }>("/attention/telegram");
}

export function updateStatus(id: string, body: StatusUpdate): Promise<unknown> {
  return taskcore.post<unknown>(`/tasks/${encodeURIComponent(id)}/status`, body);
}
