import TimeAgo from "@/components/TimeAgo";
import { severityTone } from "@/lib/models";
import { truncateText } from "@/lib/format";
import type { ModelHealthData } from "@/types/models";

interface HealthBannerProps {
  data: ModelHealthData;
}

const TONE_CLASS: Record<string, string> = {
  green: "border-emerald-300 bg-emerald-50 text-emerald-900",
  yellow: "border-amber-300 bg-amber-50 text-amber-900",
  red: "border-rose-300 bg-rose-50 text-rose-900",
  gray: "border-slate-300 bg-slate-50 text-slate-800",
};

function refreshLabel(seconds: number): string {
  if (seconds >= 60 && seconds % 60 === 0) {
    return `every ${Math.floor(seconds / 60)}m`;
  }
  return `every ${seconds}s`;
}

function severityLabel(severity: string): string {
  if (severity === "ok") return "OK";
  if (severity === "warn") return "DEGRADED";
  return "DOWN";
}

function healthyProviderLabel(providers: string[]): string {
  if (providers.length === 0) {
    return "none";
  }
  const sorted = [...providers].sort((a, b) => a.localeCompare(b));
  return truncateText(sorted.join(", "), 80);
}

export default function HealthBanner({ data }: HealthBannerProps) {
  const severity = (data.modelHealth.severity ?? "critical").toLowerCase();
  const allocationDecision = (data.allocationHealth.decision ?? "deny").toLowerCase();
  const tone = severityTone(severity);

  return (
    <section className={`rounded-lg border p-4 ${TONE_CLASS[tone] ?? TONE_CLASS.red}`}>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`h-2.5 w-2.5 rounded-full ${tone === "green" ? "bg-emerald-500" : tone === "yellow" ? "bg-amber-500" : "bg-rose-500"}`} />
        <h2 className="text-lg font-semibold">System: {severityLabel(severity)}</h2>
      </div>

      <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
        <p>{data.modelHealth.greenConsecutiveWindows} consecutive healthy windows</p>
        <p>
          Allocation: <span className={`font-semibold ${allocationDecision === "allow" ? "text-emerald-700" : "text-rose-700"}`}>{allocationDecision.toUpperCase()}</span>
        </p>
        <p>
          Last check: <TimeAgo value={data.allocationHealth.checkedAt} />
        </p>
        <p>Refresh: {refreshLabel(data.refreshSeconds)}</p>
        <p>Source: {data.source || "unknown"}</p>
        <p>Generated: <TimeAgo value={data.generatedAt} /></p>
      </div>

      <p className="mt-3 text-xs">
        Healthy providers: <span className="font-medium" title={(data.allocationHealth.healthyProviders || []).join(", ")}>{healthyProviderLabel(data.allocationHealth.healthyProviders || [])}</span>
      </p>

      {allocationDecision === "deny" ? (
        <p className="mt-3 rounded border border-rose-300 bg-rose-100 px-3 py-2 text-sm font-semibold text-rose-900">
          Allocation DENIED - no healthy providers available. Tasks will not be dispatched.
        </p>
      ) : null}
    </section>
  );
}
