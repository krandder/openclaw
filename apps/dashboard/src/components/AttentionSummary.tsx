import { Link } from "react-router";
import type { AttentionResponse } from "@/api/taskcore";

interface AttentionSummaryProps {
  attention: AttentionResponse | null;
  error: string | null;
}

function Row({ label, count, tone, href }: { label: string; count: number; tone: "red" | "yellow" | "green"; href: string }) {
  const dot = tone === "red" ? "bg-rose-500" : tone === "yellow" ? "bg-amber-500" : "bg-emerald-500";
  return (
    <Link to={href} className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-2 hover:bg-slate-100">
      <span className="inline-flex items-center gap-2 text-sm text-slate-800">
        <span className={`h-2.5 w-2.5 rounded-full ${dot}`} />
        {label}
      </span>
      <span className="text-sm font-semibold text-slate-900">{count}</span>
    </Link>
  );
}

export default function AttentionSummary({ attention, error }: AttentionSummaryProps) {
  if (!attention && error) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Attention</h2>
        <p className="mt-2 text-sm text-slate-600">Data unavailable.</p>
      </section>
    );
  }

  if (!attention) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Attention</h2>
        <p className="mt-2 text-sm text-slate-600">Loading attention...</p>
      </section>
    );
  }

  const total =
    (attention.blocked || 0) + (attention.failed || 0) + (attention.exhausted || 0) + (attention.stalled || 0);

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-slate-900">Attention</h2>
        <span className="text-xs text-slate-600">{total} tasks need attention</span>
      </div>

      {total === 0 ? (
        <p className="mt-3 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">All clear</p>
      ) : (
        <div className="mt-3 space-y-2">
          <Row label="Blocked" count={attention.blocked || 0} tone="red" href="/live#attention-blocked" />
          <Row label="Failed" count={attention.failed || 0} tone="red" href="/live#attention-failed" />
          <Row label="Exhausted" count={attention.exhausted || 0} tone="yellow" href="/live#attention-exhausted" />
          <Row label="Stalled" count={attention.stalled || 0} tone="yellow" href="/live#attention-stalled" />
        </div>
      )}

      <div className="mt-3">
        <Link to="/live" className="text-sm font-medium text-sky-700 hover:underline">
          View all -&gt;
        </Link>
      </div>
    </section>
  );
}
