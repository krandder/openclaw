import { Link } from "react-router";
import { formatNumber } from "@/lib/format";
import type { StatusCounts } from "@/types/overview";

interface StatusBreakdownProps {
  counts: StatusCounts;
  loading: boolean;
  error: string | null;
}

interface Row {
  key: string;
  label: string;
  count: number;
  status: string;
}

export default function StatusBreakdown({ counts, loading, error }: StatusBreakdownProps) {
  const rows: Row[] = [
    { key: "running", label: "Running", count: counts.running, status: "running" },
    { key: "ready", label: "Ready", count: counts.ready, status: "ready" },
    { key: "review", label: "Review", count: counts.review, status: "review" },
    { key: "blocked", label: "Blocked", count: counts.blocked, status: "blocked" },
    { key: "failed", label: "Failed", count: counts.failed, status: "failed" },
    { key: "done", label: "Done", count: counts.done, status: "done" },
  ];

  if (loading && counts.total === 0) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Status Breakdown</h2>
        <p className="mt-2 text-sm text-slate-600">Loading statuses...</p>
      </section>
    );
  }

  if (!loading && counts.total === 0 && error) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Status Breakdown</h2>
        <p className="mt-2 text-sm text-slate-600">Data unavailable.</p>
      </section>
    );
  }

  if (counts.total === 0) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Status Breakdown</h2>
        <p className="mt-2 text-sm text-slate-600">No tasks in the system.</p>
      </section>
    );
  }

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Status Breakdown</h2>

      <div className="mt-3 divide-y divide-slate-200 rounded border border-slate-200">
        {rows.map((row) => (
          <Link
            key={row.key}
            to={`/tasks?status=${encodeURIComponent(row.status)}`}
            className="flex items-center justify-between px-3 py-2 text-sm hover:bg-slate-50"
          >
            <span className="text-slate-700">{row.label}</span>
            <span className="font-semibold text-slate-900">{formatNumber(row.count)}</span>
          </Link>
        ))}
      </div>

      <div className="mt-3">
        <Link to="/tasks" className="text-sm font-medium text-sky-700 hover:underline">
          View all -&gt;
        </Link>
      </div>

      {error ? <p className="mt-2 text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </section>
  );
}
