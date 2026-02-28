import type { AttemptBudgets } from "@/api/taskcore";

interface AttemptBudgetsProps {
  attempts: AttemptBudgets;
}

interface BarTone {
  track: string;
  fill: string;
}

function toneFor(ratio: number): BarTone {
  if (ratio >= 1) {
    return { track: "bg-red-100", fill: "bg-red-500" };
  }
  if (ratio > 0.8) {
    return { track: "bg-red-100", fill: "bg-red-400" };
  }
  if (ratio >= 0.5) {
    return { track: "bg-amber-100", fill: "bg-amber-400" };
  }
  return { track: "bg-emerald-100", fill: "bg-emerald-400" };
}

function percent(used: number, max: number): number {
  if (max <= 0) return 0;
  const value = (used / max) * 100;
  return Math.max(0, Math.min(100, value));
}

export default function AttemptBudgets({ attempts }: AttemptBudgetsProps) {
  const rows = [
    { key: "analysis", label: "analysis", value: attempts.analysis },
    { key: "execution", label: "execution", value: attempts.execution },
    { key: "review", label: "review", value: attempts.review },
    { key: "decomposition", label: "decomposition", value: attempts.decomposition },
  ];

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Attempt Budgets</h2>

      <div className="space-y-3">
        {rows.map((row) => {
          const ratio = row.value.max > 0 ? row.value.used / row.value.max : 0;
          const tone = toneFor(ratio);
          return (
            <div key={row.key} className="space-y-1">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-slate-700">{row.label}</span>
                <span className="text-slate-600">
                  {row.value.used}/{row.value.max}
                </span>
              </div>
              <div className={`h-2 rounded ${tone.track}`}>
                <div
                  className={`h-2 rounded ${tone.fill}`}
                  style={{ width: `${percent(row.value.used, row.value.max)}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
