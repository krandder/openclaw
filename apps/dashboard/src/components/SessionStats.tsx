import { formatDuration, formatNumber } from "@/lib/format";
import type { SessionStats as SessionStatsModel } from "@/types/session";

interface SessionStatsProps {
  stats: SessionStatsModel;
}

export default function SessionStats({ stats }: SessionStatsProps) {
  const duration = Math.max(0, stats.durationMs);

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="grid gap-2 text-sm text-slate-700 sm:grid-cols-2 lg:grid-cols-5">
        <p>
          <span className="font-semibold text-slate-900">Messages:</span> {formatNumber(stats.totalMessages)}
        </p>
        <p>
          <span className="font-semibold text-slate-900">Input:</span> {formatNumber(stats.inputTokens)}
        </p>
        <p>
          <span className="font-semibold text-slate-900">Output:</span> {formatNumber(stats.outputTokens)}
        </p>
        <p>
          <span className="font-semibold text-slate-900">Est. cost:</span> ${stats.estimatedCost.toFixed(3)}
        </p>
        <p>
          <span className="font-semibold text-slate-900">Duration:</span> {formatDuration(duration)}
        </p>
      </div>
    </section>
  );
}
