import { formatNumber } from "@/lib/format";

interface CategoryBreakdownProps {
  byCategory: Record<string, number>;
  activeCategory: string | null;
  onSelectCategory: (category: string | null) => void;
}

export default function CategoryBreakdown({ byCategory, activeCategory, onSelectCategory }: CategoryBreakdownProps) {
  const entries = Object.entries(byCategory)
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1]);

  const maxCount = entries[0]?.[1] ?? 0;

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-3">
      <header className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900">Category Breakdown</h2>
        <button
          type="button"
          onClick={() => onSelectCategory(null)}
          className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
        >
          Clear
        </button>
      </header>

      {entries.length === 0 ? (
        <p className="text-sm text-slate-500">No categories with incidents in this time window.</p>
      ) : (
        <div className="space-y-2">
          {entries.map(([category, count]) => {
            const ratio = maxCount > 0 ? count / maxCount : 0;
            const active = activeCategory === category;

            return (
              <button
                key={category}
                type="button"
                onClick={() => onSelectCategory(active ? null : category)}
                className={`grid w-full grid-cols-[160px_1fr_50px] items-center gap-2 rounded border px-2 py-1 text-left text-sm ${
                  active ? "border-blue-300 bg-blue-50" : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <span className="truncate font-mono text-xs text-slate-700">{category}</span>
                <span className="h-2 overflow-hidden rounded bg-slate-100">
                  <span className="block h-full rounded bg-blue-500" style={{ width: `${Math.max(6, Math.round(ratio * 100))}%` }} />
                </span>
                <span className="text-right text-xs font-semibold text-slate-700">{formatNumber(count)}</span>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
