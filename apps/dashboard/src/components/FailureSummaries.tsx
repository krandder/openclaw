import { type ReactNode } from "react";
import { Link } from "react-router";
import type { FailureSummary } from "@/api/taskcore";

interface FailureSummariesProps {
  terminalSummary: FailureSummary | null;
  summaries: FailureSummary[];
}

function SummaryRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="grid grid-cols-[120px,1fr] gap-2 text-sm">
      <span className="text-slate-500">{label}</span>
      <span className="text-slate-700">{value}</span>
    </div>
  );
}

function renderChild(childId: string | null): ReactNode {
  if (!childId) {
    return "-";
  }

  return (
    <Link className="text-blue-600 hover:text-blue-800" to={`/tasks/${childId}`}>
      T{childId}
    </Link>
  );
}

export default function FailureSummaries({ terminalSummary, summaries }: FailureSummariesProps) {
  const ordered = [...summaries].reverse();

  if (!terminalSummary && ordered.length === 0) {
    return null;
  }

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Failure Summaries</h2>

      {terminalSummary ? (
        <div className="space-y-1 rounded border border-red-200 bg-red-50 p-3">
          <p className="text-sm font-semibold text-red-800">Terminal Summary</p>
          <SummaryRow label="Approach" value={terminalSummary.approach} />
          <SummaryRow label="Failed" value={terminalSummary.whatFailed} />
          <SummaryRow label="Learned" value={terminalSummary.whatWasLearned || "-"} />
          <SummaryRow label="Child" value={renderChild(terminalSummary.childId)} />
        </div>
      ) : null}

      {ordered.map((summary, index) => (
        <div key={`${summary.approach}-${index}`} className="space-y-1 rounded border border-slate-200 bg-slate-50 p-3">
          <p className="text-sm font-semibold text-slate-800">Attempt {ordered.length - index}</p>
          <SummaryRow label="Approach" value={summary.approach} />
          <SummaryRow label="Failed" value={summary.whatFailed} />
          <SummaryRow label="Learned" value={summary.whatWasLearned || "-"} />
          <SummaryRow label="Child" value={renderChild(summary.childId)} />
        </div>
      ))}
    </section>
  );
}
