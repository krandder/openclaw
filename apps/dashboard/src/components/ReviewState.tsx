import type { ReviewConfig, ReviewState } from "@/api/taskcore";

interface ReviewStateProps {
  reviewState: ReviewState | null;
  reviewConfig: ReviewConfig | null;
}

function verdictTone(verdict: string): string {
  if (verdict === "approve") return "text-emerald-700";
  if (verdict === "changes_requested") return "text-amber-700";
  if (verdict === "reject") return "text-red-700";
  return "text-slate-700";
}

export default function ReviewStateCard({ reviewState, reviewConfig }: ReviewStateProps) {
  if (!reviewState && !reviewConfig) {
    return null;
  }

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Review State</h2>

      {reviewState ? (
        <div className="space-y-2 text-sm">
          <div className="flex items-center justify-between gap-3">
            <span className="text-slate-500">Round</span>
            <span className="font-medium text-slate-800">{reviewState.round}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-slate-500">Status</span>
            <span className="font-medium text-slate-800">{reviewState.status}</span>
          </div>

          <div className="space-y-1 border-t border-slate-100 pt-2">
            <p className="text-slate-500">Verdicts</p>
            {reviewState.verdicts.length === 0 ? (
              <p className="text-slate-600">No verdicts yet.</p>
            ) : (
              <ul className="space-y-1">
                {reviewState.verdicts.map((verdict, index) => (
                  <li key={`${verdict.reviewer}-${verdict.round}-${index}`} className="rounded bg-slate-50 p-2">
                    <p className="text-sm font-medium text-slate-800">
                      {verdict.reviewer} · round {verdict.round} · <span className={verdictTone(verdict.verdict)}>{verdict.verdict}</span>
                    </p>
                    <p className="text-sm text-slate-600">{verdict.reasoning}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}

      {reviewConfig ? (
        <div className="space-y-1 border-t border-slate-100 pt-2 text-sm">
          <p className="text-slate-500">Config</p>
          <p className="text-slate-700">Required: {reviewConfig.required ? "yes" : "no"}</p>
          <p className="text-slate-700">Attempt budget: {reviewConfig.attemptBudget}</p>
        </div>
      ) : null}
    </section>
  );
}
