import { useMemo, useState } from "react";
import AttentionCard from "@/components/AttentionCard";
import type { AttentionKind } from "@/components/AttentionCard";
import type { AttentionData, AttentionTask } from "@/types/live";

interface AttentionPanelProps {
  attention: AttentionData | null;
  loading: boolean;
  error: string | null;
}

type SectionKey = AttentionKind;

const PREVIEW_LIMIT = 5;

const SECTION_LABEL: Record<SectionKey, string> = {
  blocked: "BLOCKED",
  failed: "FAILED",
  stalled: "STALLED",
};

const SECTION_ID: Record<SectionKey, string> = {
  blocked: "attention-blocked",
  failed: "attention-failed",
  stalled: "attention-stalled",
};

const DEFAULT_OPEN: Record<SectionKey, boolean> = {
  blocked: true,
  failed: false,
  stalled: true,
};

export default function AttentionPanel({ attention, loading, error }: AttentionPanelProps) {
  const [expanded, setExpanded] = useState<Record<SectionKey, boolean>>(DEFAULT_OPEN);

  const total = useMemo(() => {
    if (!attention) return 0;
    return attention.blocked + attention.failed + attention.stalled;
  }, [attention]);

  if (loading && !attention) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold text-slate-900">Attention</h2>
        <p className="mt-2 text-sm text-slate-600">Loading attention data...</p>
      </section>
    );
  }

  if (!attention && error) {
    return (
      <section className="rounded-lg border border-rose-300 bg-rose-50 p-4">
        <h2 className="text-lg font-semibold text-rose-900">Attention</h2>
        <p className="mt-2 text-sm text-rose-800">Failed to load attention tasks: {error}</p>
      </section>
    );
  }

  if (!attention) {
    return (
      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold text-slate-900">Attention</h2>
        <p className="mt-2 text-sm text-slate-600">No attention data yet.</p>
      </section>
    );
  }

  const renderSection = (kind: SectionKey, tasks: AttentionTask[]) => {
    const isExpanded = expanded[kind];
    const isFailedPreview = kind === "failed" && !isExpanded;
    const visibleTasks = isExpanded ? tasks : isFailedPreview ? tasks.slice(0, PREVIEW_LIMIT) : [];
    const canExpandPreview = isFailedPreview && tasks.length > PREVIEW_LIMIT;

    return (
      <div key={kind} id={SECTION_ID[kind]} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
        <button
          type="button"
          className="flex w-full items-center justify-between text-left"
          onClick={() => setExpanded((prev) => ({ ...prev, [kind]: !prev[kind] }))}
        >
          <span className="text-sm font-semibold text-slate-900">
            {SECTION_LABEL[kind]} ({tasks.length})
          </span>
          <span className="text-xs text-slate-600">{isExpanded ? "v" : ">"}</span>
        </button>

        <div className="mt-3 space-y-2">
          {visibleTasks.map((task) => (
            <AttentionCard key={`${kind}-${task.id}`} task={task} kind={kind} />
          ))}

          {isExpanded && tasks.length === 0 ? <p className="text-sm text-slate-500">No {kind} tasks.</p> : null}

          {canExpandPreview ? (
            <button
              type="button"
              className="text-sm font-medium text-sky-700 hover:underline"
              onClick={() => setExpanded((prev) => ({ ...prev, failed: true }))}
            >
              Show all {tasks.length}
            </button>
          ) : null}

          {kind === "failed" && isExpanded && tasks.length > PREVIEW_LIMIT ? (
            <button
              type="button"
              className="text-sm font-medium text-sky-700 hover:underline"
              onClick={() => setExpanded((prev) => ({ ...prev, failed: false }))}
            >
              Show top {PREVIEW_LIMIT}
            </button>
          ) : null}
        </div>
      </div>
    );
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-slate-900">Attention ({total} tasks)</h2>
      </div>

      {total === 0 ? (
        <p className="mt-3 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          All clear &mdash; no tasks need attention.
        </p>
      ) : (
        <div className="mt-3 space-y-3">
          {renderSection("blocked", attention.tasks.blocked)}
          {renderSection("failed", attention.tasks.failed)}
          {renderSection("stalled", attention.tasks.stalled)}
        </div>
      )}

      {(attention.blocked > 0 || attention.failed > 0) && total > 0 ? (
        <p className="mt-3 text-xs text-slate-500">
          Unblock/retry endpoints are not available in taskcore yet; view actions are shown for now.
        </p>
      ) : null}

      {error ? <p className="mt-3 text-xs text-amber-700">Last refresh warning: {error}</p> : null}
    </section>
  );
}
