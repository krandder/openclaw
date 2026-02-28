import type {
  ModelHealthData,
  ModelHealthResponse,
  Outcomes15m,
  ProviderHealth,
  SuccessRateValue,
} from "@/types/models";

export type Tone = "green" | "yellow" | "red" | "gray";

export interface NormalizedRate {
  rate: number | null;
  success: number | null;
  failure: number | null;
  total: number | null;
}

export function isModelHealthData(value: ModelHealthResponse | null): value is ModelHealthData {
  if (!value || typeof value !== "object") return false;
  if (!("modelHealth" in value) || !("allocationHealth" in value)) return false;
  return true;
}

function toFiniteNumber(value: unknown): number | null {
  if (typeof value !== "number") return null;
  return Number.isFinite(value) ? value : null;
}

function asOutcomes(value: unknown): Outcomes15m | null {
  if (!value || typeof value !== "object") return null;
  const row = value as Record<string, unknown>;
  const success = toFiniteNumber(row.success);
  const failure = toFiniteNumber(row.failure);
  const total = toFiniteNumber(row.total);
  const successRate = toFiniteNumber(row.successRate);

  if (success === null || failure === null || total === null || successRate === null) {
    return null;
  }

  return {
    success,
    failure,
    total,
    successRate,
  };
}

export function normalizeSuccessMetric(value: SuccessRateValue | null | undefined): NormalizedRate {
  if (typeof value === "number" && Number.isFinite(value)) {
    return {
      rate: Math.max(0, Math.min(100, value)),
      success: null,
      failure: null,
      total: null,
    };
  }

  const outcomes = asOutcomes(value);
  if (!outcomes) {
    return { rate: null, success: null, failure: null, total: null };
  }

  return {
    rate: Math.max(0, Math.min(100, outcomes.successRate)),
    success: outcomes.success,
    failure: outcomes.failure,
    total: outcomes.total,
  };
}

export function formatPercent(rate: number | null): string {
  if (rate === null) return "n/a";
  const rounded = Math.round(rate * 10) / 10;
  if (Number.isInteger(rounded)) {
    return `${rounded.toFixed(0)}%`;
  }
  return `${rounded.toFixed(1)}%`;
}

export function providerTone(provider: ProviderHealth | null | undefined): Tone {
  if (!provider) return "gray";

  const status = (provider.status ?? "").toLowerCase();
  if (status.includes("degrad") || status.includes("warn")) return "yellow";
  if (status.includes("down") || status.includes("error") || status.includes("critical") || status.includes("fail")) {
    return "red";
  }

  if (provider.healthy === true) return "green";
  if (provider.healthy === false) return "red";
  return "gray";
}

export function severityTone(severity: string | null | undefined): Tone {
  const normalized = (severity ?? "").toLowerCase();
  if (normalized === "ok") return "green";
  if (normalized === "warn") return "yellow";
  if (normalized === "critical") return "red";
  return "red";
}
