export interface TaskEvent {
  type: string;
  taskId: string;
  ts: number;
  [key: string]: unknown;
}

export interface SessionFromEvents {
  sessionId: string;
  agentId: string;
  phase: string | null;
  startedAt: number | null;
  modelId: string | null;
}
