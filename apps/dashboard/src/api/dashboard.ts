import { dashboard } from "@/api/client";
import type { ModelHealthResponse } from "@/types/models";
import type { UserPrefs } from "@/types/prefs";

export interface SessionListEntry {
  sessionId: string;
  filePath: string;
  sizeBytes: number;
  modifiedAt: string;
  source: "global" | "workspace";
}

export interface SessionListAgent {
  agentId: string;
  sessionCount: number;
  sessions: SessionListEntry[];
}

export interface SessionListResponse {
  agents: SessionListAgent[];
}

export interface RuntimeActiveRun {
  taskId: string | number;
  agentId?: string;
  phase?: string;
  startedAt?: string | number;
  elapsedMs?: number;
  [key: string]: unknown;
}

export interface RuntimeResponse {
  activeRuns?: RuntimeActiveRun[];
  [key: string]: unknown;
}

export interface TaskSessionRecord {
  sessionId: string;
  agentId: string;
  phase?: string | null;
  startedAt?: number | null;
  messages?: number | null;
  sizeBytes?: number | null;
  status?: string | null;
  path?: string | null;
  [key: string]: unknown;
}

export interface ToolCall {
  name: string;
  arguments?: unknown;
}

export interface SessionMessage {
  id: string;
  role: "user" | "assistant" | "tool";
  timestamp: string;
  content: string;
  toolCalls: ToolCall[] | null;
  toolName: string | null;
  usage: {
    inputTokens: number;
    outputTokens: number;
    cost: number;
  } | null;
}

export interface SessionDetailResponse {
  sessionId: string;
  agentId: string;
  startedAt: string;
  messageCount: number;
  messages: SessionMessage[];
}

export interface IncidentQueryParams {
  severity?: string;
  category?: string;
  since?: string;
  resolved?: string;
  limit?: number;
}

export interface Incident {
  id: string;
  ts: string;
  severity: "critical" | "error" | "warning" | "info";
  category: string;
  source: string | null;
  detection: string | null;
  summary: string;
  detail: string | null;
  context: Record<string, unknown> | string | null;
  tags: string[] | string | null;
  chain_id: string | null;
  parent_id: string | null;
  resolved: boolean;
  resolved_at: string | null;
  resolved_by: string | null;
}

export interface IncidentResponse {
  ok: boolean;
  incidents: Incident[];
  count: number;
}

export interface IncidentStatsResponse {
  ok: boolean;
  total: number;
  hours: number;
  by_severity: Record<string, number>;
  by_category: Record<string, number>;
}

export interface CommsDirectMessage {
  userId: string;
  contactName: string;
  username: string | null;
  role: string | null;
  relation: string | null;
  onAllowlist: boolean;
  lastActivity: string | null;
  sessionCount: number;
  pendingPairing: {
    code: string;
    createdAt: string;
  } | null;
}

export interface CommsGroup {
  groupId: string;
  name: string;
  type: string;
}

export interface CommsPendingPairing {
  id: string;
  code: string;
  createdAt: string;
  meta?: {
    username?: string | null;
    firstName?: string | null;
    [key: string]: unknown;
  } | null;
}

export interface CommsData {
  ok: boolean;
  dms: CommsDirectMessage[];
  groups: CommsGroup[];
  allowlist: string[];
  pendingPairings: CommsPendingPairing[];
}

export interface SessionPageParams {
  offset?: number;
  limit?: number;
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined) continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

export function listSessions(agentId?: string): Promise<SessionListResponse> {
  return dashboard.get<SessionListResponse>(`/sessions${buildQuery({ agentId })}`);
}

export function getSession(
  agentId: string,
  sessionId: string,
  page?: SessionPageParams,
): Promise<SessionDetailResponse> {
  const encodedAgent = encodeURIComponent(agentId);
  const encodedSession = encodeURIComponent(sessionId);
  const query = buildQuery({ offset: page?.offset, limit: page?.limit });
  return dashboard.get<SessionDetailResponse>(`/sessions/${encodedAgent}/${encodedSession}${query}`);
}

export function getRuntime(): Promise<RuntimeResponse> {
  return dashboard.get<RuntimeResponse>("/runtime");
}

export async function getTaskSessions(taskId: string): Promise<{ sessions: TaskSessionRecord[] }> {
  const payload = await dashboard.get<unknown>(`/sessions${buildQuery({ taskId })}`);

  if (payload && typeof payload === "object") {
    const direct = (payload as { sessions?: unknown }).sessions;
    if (Array.isArray(direct)) {
      return { sessions: direct as TaskSessionRecord[] };
    }

    // Fallback for sidecars that only support list-by-agent shape.
    const agents = (payload as { agents?: unknown }).agents;
    if (Array.isArray(agents)) {
      const sessions: TaskSessionRecord[] = [];
      for (const agentEntry of agents) {
        if (!agentEntry || typeof agentEntry !== "object") continue;
        const agentId = (agentEntry as { agentId?: unknown }).agentId;
        const rows = (agentEntry as { sessions?: unknown }).sessions;
        if (typeof agentId !== "string" || !Array.isArray(rows)) continue;
        for (const row of rows) {
          if (!row || typeof row !== "object") continue;
          const sessionId = (row as { sessionId?: unknown }).sessionId;
          if (typeof sessionId !== "string") continue;
          const modifiedAt = (row as { modifiedAt?: unknown }).modifiedAt;
          const parsedStartedAt = typeof modifiedAt === "string" ? Date.parse(modifiedAt) : Number.NaN;
          sessions.push({
            sessionId,
            agentId,
            startedAt: Number.isFinite(parsedStartedAt) ? parsedStartedAt : null,
            sizeBytes: (row as { sizeBytes?: unknown }).sizeBytes as number | undefined,
            path: ((row as { filePath?: unknown }).filePath as string | undefined) ?? null,
            source: (row as { source?: unknown }).source,
          });
        }
      }
      return { sessions };
    }
  }

  return { sessions: [] };
}

export function getIncidents(filters?: IncidentQueryParams): Promise<IncidentResponse> {
  return dashboard.get<IncidentResponse>(
    `/incidents${buildQuery({
      severity: filters?.severity,
      category: filters?.category,
      since: filters?.since,
      resolved: filters?.resolved,
      limit: filters?.limit,
    })}`,
  );
}

export function getIncidentStats(hours?: number): Promise<IncidentStatsResponse> {
  return dashboard.get<IncidentStatsResponse>(`/incidents/stats${buildQuery({ hours })}`);
}

export function getModelHealth(): Promise<ModelHealthResponse> {
  return dashboard.get<ModelHealthResponse>("/models");
}

export function getComms(): Promise<CommsData> {
  return dashboard.get<CommsData>("/comms");
}

export function getPrefs(): Promise<UserPrefs> {
  return dashboard.get<UserPrefs>("/prefs");
}

export function putPrefs(prefs: UserPrefs): Promise<void> {
  return dashboard.put<void>("/prefs", prefs);
}
