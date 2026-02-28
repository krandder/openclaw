import { useState, type ReactNode } from "react";
import type { Task } from "@/api/taskcore";
import StatusBadge from "@/components/StatusBadge";
import { formatDate } from "@/lib/format";

interface StateMachineCardProps {
  task: Task;
}

interface RowProps {
  label: string;
  value: ReactNode;
}

function Row({ label, value }: RowProps) {
  return (
    <div className="grid grid-cols-[120px,1fr] gap-3 text-sm">
      <span className="text-slate-500">{label}</span>
      <span className="text-slate-800">{value}</span>
    </div>
  );
}

function shortId(value: string): string {
  if (value.length <= 14) return value;
  return `${value.slice(0, 6)}...${value.slice(-6)}`;
}

export default function StateMachineCard({ task }: StateMachineCardProps) {
  const [copied, setCopied] = useState(false);

  async function copySessionId(): Promise<void> {
    if (!task.currentSessionId) return;
    try {
      await navigator.clipboard.writeText(task.currentSessionId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <h2 className="text-base font-semibold text-slate-900">State Machine</h2>

      <div className="space-y-2">
        <Row label="Phase" value={task.phase ?? "-"} />
        <Row label="Condition" value={task.condition ?? "-"} />
        <Row label="Terminal" value={task.terminal ?? "-"} />
        <Row label="Status" value={<StatusBadge terminal={task.terminal} phase={task.phase} condition={task.condition} />} />
        <Row label="Fence token" value={task.currentFenceToken} />
        <Row label="Leased to" value={task.leasedTo ?? "-"} />
        <Row
          label="Session"
          value={
            task.currentSessionId ? (
              <span className="inline-flex items-center gap-2">
                <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{shortId(task.currentSessionId)}</code>
                <button
                  type="button"
                  onClick={() => {
                    void copySessionId();
                  }}
                  className="text-xs text-slate-600 hover:text-slate-900"
                >
                  {copied ? "Copied" : "Copy"}
                </button>
              </span>
            ) : (
              "-"
            )
          }
        />
        <Row label="Retry after" value={task.retryAfter ? formatDate(task.retryAfter) : "-"} />
      </div>
    </section>
  );
}
