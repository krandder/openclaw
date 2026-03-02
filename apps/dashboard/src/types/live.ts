export interface ActiveRun {
  taskId: string;
  runId: string;
  agentId: string;
  phase: string;
  startedAt: string;
  elapsedMs: number;
  timeoutMs?: number | null;
}

export interface RuntimeData {
  pid: number | null;
  startedAt: string | null;
  activeRuns: ActiveRun[];
  maxConcurrent: number;
}

export interface HealthData {
  status: string;
  taskCount: number;
  dispatchable: number;
  sequence: number;
  uptime: number;
}

export interface AttentionTask {
  id: string;
  title: string;
  terminal: string | null;
  phase: string | null;
  condition: string | null;
  priority: string;
  assignee: string | null;
  reason: string | null;
  updatedAt: number;
  reviewRound: number | null;
}

export interface AttentionData {
  blocked: number;
  failed: number;
  stalled: number;
  exhausted: number;
  tasks: {
    blocked: AttentionTask[];
    failed: AttentionTask[];
    stalled: AttentionTask[];
    exhausted: AttentionTask[];
  };
}

export interface DispatchQueueTask {
  id: string;
  title: string;
  phase: string | null;
  condition: string | null;
  assignee: string | null;
  priority: string;
  createdAt: number;
}
