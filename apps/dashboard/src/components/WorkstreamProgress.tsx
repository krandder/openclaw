import { useMemo, useState } from "react";
import ProgressBar from "@/components/ProgressBar";
import { formatNumber, truncateText } from "@/lib/format";
import type { Workstream } from "@/types/overview";

interface WorkstreamProgressProps {
  workstreams: Workstream[];
  loading: boolean;
  error: string | null;
  onDismiss?: (id: string) => void;
}

const PREVIEW_COUNT = 8;

export default function WorkstreamProgress({ workstreams, loading, error, onDismiss }: WorkstreamProgressProps) {
  const [expanded, setExpanded] = useState(false);

  const sorted = useMemo(() => {
    return [...workstreams].sort((a, b) => b.lastActivity - a.lastActivity);
  }, [workstreams]);

  if (loading && sorted.length === 0) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Workstream Progress</h2>
        <p className="mt-2 text-sm text-slate-600">Loading workstreams...</p>
      </section>
    );
  }

  if (!loading && sorted.length === 0 && error) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Workstream Progress</h2>
        <p className="mt-2 text-sm text-slate-600">Data unavailable.</p>
      </section>
    );
  }

  if (sorted.length === 0) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-base font-semibold text-slate-900">Workstream Progress</h2>
        <p className="mt-2 text-sm text-slate-600">No tasks in the system.</p>
      </section>
    );
  }

  const visible = expanded ? sorted : sorted.slice(0, PREVIEW_COUNT);
  const hiddenCount = Math.max(0, sorted.length - PREVIEW_COUNT);

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">Workstream Progress</h2>

      <div className="mt-3 space-y-3">
        {visible.map((workstream) => {
          const percentage = Math.round(workstream.progress * 100);

          return (
            <article key={workstream.id} className="rounded border border-slate-200 bg-slate-50 px-3 py-2">
              <div className="flex items-center justify-between gap-3 text-sm">
                <p className="font-medium text-slate-900">{truncateText(workstream.name, 52)}</p>
                <div className="flex items-center gap-2">
                  <p className="whitespace-nowrap text-xs text-slate-700">
                    {percentage}% ({formatNumber(workstream.done)}/{formatNumber(workstream.total)})
                  </p>
                  {onDismiss ? (
                    <button
                      type="button"
                      className="ml-1 rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                      title="Dismiss workstream"
                      onClick={() => onDismiss(workstream.id)}
                    >
                      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="currentColor" className="h-3.5 w-3.5">
                        <path d="M5.28 4.22a.75.75 0 0 0-1.06 1.06L6.94 8l-2.72 2.72a.75.75 0 1 0 1.06 1.06L8 9.06l2.72 2.72a.75.75 0 1 0 1.06-1.06L9.06 8l2.72-2.72a.75.75 0 0 0-1.06-1.06L8 6.94 5.28 4.22Z" />
                      </svg>
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="mt-2">
                <ProgressBar fraction={workstream.progress} variant="workstream" label={`${workstream.name} progress`} />
              </div>
            </article>
          );
        })}
      </div>

      {hiddenCount > 0 ? (
        <button
          type="button"
          className="mt-3 text-sm font-medium text-sky-700 hover:underline"
          onClick={() => setExpanded((prev) => !prev)}
        >
          {expanded ? "Show less" : `Show ${hiddenCount} more`}
        </button>
      ) : null}

      {error ? <p className="mt-2 text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </section>
  );
}
