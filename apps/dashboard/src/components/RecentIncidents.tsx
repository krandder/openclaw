import { Link } from "react-router";
import type { Incident } from "@/api/dashboard";
import { toDate, truncateText } from "@/lib/format";

interface RecentIncidentsProps {
  incidents: Incident[] | null;
  loading: boolean;
  error: string | null;
}

function severityIcon(severity: string): string {
  const normalized = severity.toLowerCase();
  if (normalized === "critical" || normalized === "error") return "🔴";
  if (normalized === "warning" || normalized === "warn") return "🟡";
  if (normalized === "info") return "ℹ️";
  return "•";
}

function formatClock(value: string): string {
  const date = toDate(value);
  if (!date) return "--:--";

  return new Intl.DateTimeFormat("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export default function RecentIncidents({ incidents, loading, error }: RecentIncidentsProps) {
  if (loading && !incidents) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Recent Incidents</h2>
        <p className="mt-2 text-sm text-slate-600">Loading incidents...</p>
      </section>
    );
  }

  if (!incidents && error) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Recent Incidents</h2>
        <p className="mt-2 text-sm text-slate-600">Data unavailable.</p>
      </section>
    );
  }

  const rows = incidents ?? [];

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Recent Incidents</h2>

      {rows.length === 0 ? (
        <p className="mt-3 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          No incidents in the last 24 hours.
        </p>
      ) : (
        <div className="mt-3 space-y-2">
          {rows.map((incident) => (
            <Link
              key={incident.id}
              to="/incidents"
              className="block rounded border border-slate-200 bg-slate-50 px-3 py-2 text-sm hover:bg-slate-100"
            >
              <p className="text-slate-800">
                <span>{severityIcon(incident.severity)}</span>{" "}
                <span className="font-mono text-xs text-slate-600">{formatClock(incident.ts)}</span>{" "}
                <span className="font-medium">{incident.category}</span>
                <span className="text-slate-600"> - {truncateText(incident.summary || "No summary", 60)}</span>
              </p>
            </Link>
          ))}
        </div>
      )}

      <div className="mt-3">
        <Link to="/incidents" className="text-sm font-medium text-sky-700 hover:underline">
          View all -&gt;
        </Link>
      </div>

      {error ? <p className="mt-2 text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </section>
  );
}
