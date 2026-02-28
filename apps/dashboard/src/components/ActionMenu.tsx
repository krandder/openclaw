import { useEffect, useMemo, useRef, useState } from "react";
import type { StatusUpdate, Task } from "@/api/taskcore";

export interface ActionRequest {
  body: StatusUpdate;
  label: string;
}

interface ActionMenuProps {
  task: Task;
  busy?: boolean;
  onSelect: (request: ActionRequest) => Promise<void>;
}

interface ActionOption {
  id: "block" | "review" | "approve" | "changes" | "cancel" | "unblock";
  label: string;
}

function availableActions(task: Task): ActionOption[] {
  if (task.terminal === "blocked") {
    return [{ id: "unblock", label: "Unblock" }];
  }

  if (task.terminal) {
    return [];
  }

  const out: ActionOption[] = [{ id: "block", label: "Block" }];

  if (task.phase === "execution" && task.condition === "active") {
    out.push({ id: "review", label: "Send to review" });
  }

  if (task.phase === "review" && task.condition === "active") {
    out.push({ id: "approve", label: "Approve" });
    out.push({ id: "changes", label: "Request changes" });
  }

  out.push({ id: "cancel", label: "Cancel" });
  return out;
}

export default function ActionMenu({ task, busy = false, onSelect }: ActionMenuProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }

    function onPointerDown(event: MouseEvent): void {
      if (!rootRef.current) return;
      if (rootRef.current.contains(event.target as Node)) return;
      setOpen(false);
    }

    window.addEventListener("mousedown", onPointerDown);
    return () => window.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  const actions = useMemo(() => availableActions(task), [task]);

  async function handleClick(action: ActionOption): Promise<void> {
    let request: ActionRequest | null = null;

    switch (action.id) {
      case "unblock":
        request = { label: action.label, body: { status: "execute" } };
        break;
      case "block": {
        const reason = window.prompt("Reason for blocking this task:", "Blocked by operator")?.trim();
        if (!reason) return;
        request = { label: action.label, body: { status: "blocked", blocker: reason, evidence: reason } };
        break;
      }
      case "review":
        request = { label: action.label, body: { status: "review" } };
        break;
      case "approve":
        request = { label: action.label, body: { status: "done" } };
        break;
      case "changes":
        request = { label: action.label, body: { status: "pending" } };
        break;
      case "cancel": {
        const confirmed = window.confirm("Cancel this task? This marks it terminal.");
        if (!confirmed) return;
        const reason = window.prompt("Cancellation reason:", "Canceled by operator")?.trim() ?? "";
        request = {
          label: action.label,
          body: { status: "cancel", evidence: reason.length > 0 ? reason : "Canceled by operator" },
        };
        break;
      }
      default:
        return;
    }

    setOpen(false);
    await onSelect(request);
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        disabled={busy || actions.length === 0}
        className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
      >
        Actions
      </button>
      {open ? (
        <div className="absolute right-0 z-20 mt-1 min-w-44 rounded border border-slate-200 bg-white p-1 shadow-lg">
          {actions.map((action) => (
            <button
              key={action.id}
              type="button"
              disabled={busy}
              onClick={() => {
                void handleClick(action);
              }}
              className="block w-full rounded px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {action.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
