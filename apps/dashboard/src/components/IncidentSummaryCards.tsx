import { formatNumber } from "@/lib/format";

interface IncidentSummaryCardsProps {
  bySeverity: Record<string, number>;
  total: number;
  activeSeverity: string | null;
  hours: number;
  onSelectSeverity: (severity: string | null) => void;
}

interface SeverityCard {
  key: "critical" | "error" | "warning" | "info";
  label: string;
  activeClass: string;
  idleClass: string;
}

const SEVERITY_CARDS: SeverityCard[] = [
  {
    key: "critical",
    label: "Critical",
    activeClass: "border-rose-400 bg-rose-100 text-rose-900",
    idleClass: "border-rose-200 bg-white text-rose-700",
  },
  {
    key: "error",
    label: "Error",
    activeClass: "border-orange-400 bg-orange-100 text-orange-900",
    idleClass: "border-orange-200 bg-white text-orange-700",
  },
  {
    key: "warning",
    label: "Warning",
    activeClass: "border-amber-400 bg-amber-100 text-amber-900",
    idleClass: "border-amber-200 bg-white text-amber-700",
  },
  {
    key: "info",
    label: "Info",
    activeClass: "border-slate-400 bg-slate-100 text-slate-900",
    idleClass: "border-slate-200 bg-white text-slate-700",
  },
];

export default function IncidentSummaryCards({
  bySeverity,
  total,
  activeSeverity,
  hours,
  onSelectSeverity,
}: IncidentSummaryCardsProps) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-3">
      <header className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900">Summary Cards</h2>
        <p className="text-xs text-slate-500">Last {hours}h</p>
      </header>

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {SEVERITY_CARDS.map((card) => {
          const count = bySeverity[card.key] ?? 0;
          const active = activeSeverity === card.key;

          return (
            <button
              key={card.key}
              type="button"
              onClick={() => onSelectSeverity(active ? null : card.key)}
              className={`rounded-lg border p-3 text-left ${active ? card.activeClass : card.idleClass}`}
            >
              <p className="text-xs font-semibold uppercase tracking-wide">{card.label}</p>
              <p className="mt-1 text-2xl font-semibold">{formatNumber(count)}</p>
            </button>
          );
        })}

        <button
          type="button"
          onClick={() => onSelectSeverity(null)}
          className={`rounded-lg border p-3 text-left ${
            activeSeverity === null
              ? "border-emerald-400 bg-emerald-100 text-emerald-900"
              : "border-slate-200 bg-white text-slate-700"
          }`}
        >
          <p className="text-xs font-semibold uppercase tracking-wide">Total</p>
          <p className="mt-1 text-2xl font-semibold">{formatNumber(total)}</p>
        </button>
      </div>
    </section>
  );
}
