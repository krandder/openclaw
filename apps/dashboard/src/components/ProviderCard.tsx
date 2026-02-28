import ProgressBar from "@/components/ProgressBar";
import { formatPercent, normalizeSuccessMetric, providerTone } from "@/lib/models";
import type { ProviderHealth, SuccessRateValue } from "@/types/models";

interface ProviderCardProps {
  provider: string;
  health: ProviderHealth | null;
  providerSuccess: SuccessRateValue | null;
}

const BORDER_CLASS: Record<string, string> = {
  green: "border-emerald-300",
  yellow: "border-amber-300",
  red: "border-rose-300",
  gray: "border-slate-300",
};

const DOT_CLASS: Record<string, string> = {
  green: "bg-emerald-500",
  yellow: "bg-amber-500",
  red: "bg-rose-500",
  gray: "bg-slate-400",
};

function statusLabel(health: ProviderHealth | null): string {
  if (!health) return "No data";
  if (health.status.trim().length === 0) return "Unknown";
  return health.status;
}

export default function ProviderCard({ provider, health, providerSuccess }: ProviderCardProps) {
  const tone = providerTone(health);
  const normalized = normalizeSuccessMetric(health?.outcomes15m ?? providerSuccess);

  return (
    <article className={`rounded-lg border bg-white p-4 ${BORDER_CLASS[tone] ?? BORDER_CLASS.gray}`}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{provider}</h3>
        <span className="inline-flex items-center gap-1 text-xs text-slate-700">
          <span className={`h-2.5 w-2.5 rounded-full ${DOT_CLASS[tone] ?? DOT_CLASS.gray}`} />
          {statusLabel(health)}
        </span>
      </div>

      <div className="mt-3 space-y-2 text-sm text-slate-700">
        {normalized.rate === null ? (
          <p>No recent data</p>
        ) : (
          <>
            <p>
              Success: {formatPercent(normalized.rate)}
              {normalized.success !== null && normalized.total !== null ? ` (${normalized.success}/${normalized.total})` : ""}
            </p>
            <ProgressBar fraction={normalized.rate / 100} variant="success" label={`Success rate for ${provider}`} />
          </>
        )}

        <p className="text-xs text-slate-600">Source: {health?.source || "unknown"}</p>
        <p className="text-xs text-slate-600">Reason: {health?.reason || "No reason available"}</p>
      </div>
    </article>
  );
}
