import type { CostBudget } from "@/api/taskcore";
import { formatNumber } from "@/lib/format";

interface CostBudgetProps {
  cost: CostBudget;
}

function remaining(cost: CostBudget): number {
  return cost.allocated - cost.consumed - cost.childAllocated + cost.childRecovered;
}

function remainingTone(remainingValue: number, allocated: number): string {
  if (allocated <= 0) return "text-slate-700";
  const ratio = remainingValue / allocated;
  if (ratio <= 0.2) return "text-red-700";
  if (ratio <= 0.5) return "text-amber-700";
  return "text-emerald-700";
}

function consumedPercent(consumed: number, allocated: number): number {
  if (allocated <= 0) return 0;
  return Math.max(0, Math.min(100, (consumed / allocated) * 100));
}

export default function CostBudgetCard({ cost }: CostBudgetProps) {
  const remainingValue = remaining(cost);
  const consumedPct = consumedPercent(cost.consumed, cost.allocated);

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Cost Budget</h2>

      <dl className="space-y-2 text-sm">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-slate-500">Allocated</dt>
          <dd className="font-medium text-slate-800">{formatNumber(cost.allocated)}</dd>
        </div>

        <div className="space-y-1">
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-500">Consumed</dt>
            <dd className="font-medium text-slate-800">
              {formatNumber(cost.consumed)} ({Math.round(consumedPct)}%)
            </dd>
          </div>
          <div className="h-2 rounded bg-slate-100">
            <div className="h-2 rounded bg-slate-500" style={{ width: `${consumedPct}%` }} />
          </div>
        </div>

        <div className="flex items-center justify-between gap-3">
          <dt className="text-slate-500">Child allocated</dt>
          <dd className="font-medium text-slate-800">{formatNumber(cost.childAllocated)}</dd>
        </div>

        <div className="flex items-center justify-between gap-3">
          <dt className="text-slate-500">Child recovered</dt>
          <dd className="font-medium text-slate-800">{formatNumber(cost.childRecovered)}</dd>
        </div>

        <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-2">
          <dt className="text-slate-600">Remaining</dt>
          <dd className={`font-semibold ${remainingTone(remainingValue, cost.allocated)}`}>{formatNumber(remainingValue)}</dd>
        </div>
      </dl>
    </section>
  );
}
