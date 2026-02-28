export interface Outcomes15m {
  success: number;
  failure: number;
  total: number;
  successRate: number;
}

export type SuccessRateValue = number | Outcomes15m;

export interface ProviderHealth {
  healthy: boolean | null;
  status: string;
  reason: string;
  source: string;
  outcomes15m?: Outcomes15m | null;
}

export interface AllocationDecision {
  provider: string | null;
  model: string | null;
  decision: "allow" | "deny" | string;
  reason: string;
  cooldownSeconds?: number;
}

export interface AllocationHealth {
  checkedAt: string | null;
  decision: "allow" | "deny" | string;
  healthyProviders: string[];
  decisions: Record<string, AllocationDecision>;
  reason?: string;
}

export interface ModelHealthData {
  generatedAt: string;
  refreshSeconds: number;
  source: string;
  modelHealth: {
    severity: "ok" | "warn" | "critical" | string;
    providers: Record<string, ProviderHealth>;
    providerSuccess15m: Record<string, SuccessRateValue>;
    providerModelSuccess15m: Record<string, SuccessRateValue>;
    greenConsecutiveWindows: number;
  };
  allocationHealth: AllocationHealth;
}

export interface ModelHealthUnavailable {
  error: string;
  generatedAt: null;
}

export type ModelHealthResponse = ModelHealthData | ModelHealthUnavailable;

export interface ModelSuccessRow {
  model: string;
  rate: number | null;
  total: number | null;
  success: number | null;
}
