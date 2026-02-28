import { useCallback, useMemo, useState } from "react";
import AllocationTable from "@/components/AllocationTable";
import HealthBanner from "@/components/HealthBanner";
import ModelSuccessTable from "@/components/ModelSuccessTable";
import ProviderCard from "@/components/ProviderCard";
import Spinner from "@/components/Spinner";
import { getModelHealth } from "@/api/dashboard";
import { usePolling } from "@/hooks/usePolling";
import { formatTimeAgo } from "@/lib/format";
import { isModelHealthData } from "@/lib/models";
import type { ModelHealthData, ModelHealthResponse, ProviderHealth } from "@/types/models";

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return String(error);
}

function isSidecarUnavailableError(message: string): boolean {
  const normalized = message.toLowerCase();
  return normalized.includes("failed to fetch") || normalized.includes("network") || normalized.includes("ecconnrefused");
}

function providerKeys(data: ModelHealthData): string[] {
  const keys = new Set<string>();

  for (const key of Object.keys(data.modelHealth.providers || {})) {
    keys.add(key);
  }

  for (const key of Object.keys(data.modelHealth.providerSuccess15m || {})) {
    keys.add(key);
  }

  for (const decision of Object.values(data.allocationHealth.decisions || {})) {
    if (decision.provider && decision.provider.trim().length > 0) {
      keys.add(decision.provider);
    }
  }

  return Array.from(keys).sort((a, b) => a.localeCompare(b));
}

export default function Models() {
  const [data, setData] = useState<ModelHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);

  const fetchModelHealth = useCallback(async () => {
    try {
      const payload = await getModelHealth();
      setData(payload);
      setError(null);
      setLoading(false);
      setLastSuccessAt(Date.now());
    } catch (err) {
      setError(errorMessage(err));
      setLoading(false);
    }
  }, []);

  usePolling(fetchModelHealth, 30_000, true);

  const modelData = useMemo(() => (isModelHealthData(data) ? data : null), [data]);

  const providerList = useMemo(() => {
    if (!modelData) return [];

    return providerKeys(modelData).map((provider) => {
      const health = (modelData.modelHealth.providers[provider] ?? null) as ProviderHealth | null;
      const providerSuccess = modelData.modelHealth.providerSuccess15m[provider] ?? null;

      return {
        provider,
        health,
        providerSuccess,
      };
    });
  }, [modelData]);

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Models & Providers</h1>
          <p className="mt-1 text-sm text-slate-600">Provider health, allocation decisions, and 15-minute model success.</p>
        </div>
        <p className="text-sm text-slate-500">{lastSuccessAt ? `Updated ${formatTimeAgo(lastSuccessAt)}` : "Updated never"}</p>
      </header>

      {loading && !data ? (
        <section className="rounded-lg border border-slate-200 bg-white p-4">
          <Spinner label="Loading model health" />
        </section>
      ) : null}

      {error && !data ? (
        <section className="rounded-lg border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
          {isSidecarUnavailableError(error)
            ? "Model data requires the dashboard sidecar API."
            : `Model health data not available. The model health tracker may not be running. (${error})`}
        </section>
      ) : null}

      {!loading && !error && data && !modelData ? (
        <section className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          Model health data not available. The model health tracker may not be running.
        </section>
      ) : null}

      {modelData ? (
        <>
          <HealthBanner data={modelData} />

          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-lg font-semibold text-slate-900">Provider Cards</h2>
            {providerList.length === 0 ? (
              <p className="mt-3 text-sm text-slate-600">No provider data available.</p>
            ) : (
              <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {providerList.map((row) => (
                  <ProviderCard
                    key={row.provider}
                    provider={row.provider}
                    health={row.health}
                    providerSuccess={row.providerSuccess}
                  />
                ))}
              </div>
            )}
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-lg font-semibold text-slate-900">Agent Allocations</h2>
            <div className="mt-3">
              <AllocationTable decisions={modelData.allocationHealth.decisions || {}} />
            </div>
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-4">
            <h2 className="text-lg font-semibold text-slate-900">Model Success Rates (15m)</h2>
            <div className="mt-3">
              <ModelSuccessTable rates={modelData.modelHealth.providerModelSuccess15m || {}} />
            </div>
          </section>
        </>
      ) : null}

      {error && modelData ? <p className="text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </div>
  );
}
