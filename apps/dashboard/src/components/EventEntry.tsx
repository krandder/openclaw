import type { TaskEvent } from "@/types/events";
import { formatDate } from "@/lib/format";

interface EventEntryProps {
  event: TaskEvent;
}

interface EventStyle {
  dot: string;
  title: string;
}

const EVENT_STYLES: Record<string, EventStyle> = {
  TaskCreated: { dot: "bg-emerald-500", title: "TaskCreated" },
  LeaseGranted: { dot: "bg-blue-500", title: "LeaseGranted" },
  AgentStarted: { dot: "bg-blue-500", title: "AgentStarted" },
  AgentExited: { dot: "bg-blue-500", title: "AgentExited" },
  PhaseTransition: { dot: "bg-slate-500", title: "PhaseTransition" },
  RetryScheduled: { dot: "bg-amber-500", title: "RetryScheduled" },
  BackoffExpired: { dot: "bg-amber-500", title: "BackoffExpired" },
  ReviewVerdictSubmitted: { dot: "bg-violet-500", title: "ReviewVerdictSubmitted" },
  ReviewPolicyMet: { dot: "bg-violet-500", title: "ReviewPolicyMet" },
  TaskCompleted: { dot: "bg-emerald-500", title: "TaskCompleted" },
  TaskFailed: { dot: "bg-red-500", title: "TaskFailed" },
  TaskBlocked: { dot: "bg-red-500", title: "TaskBlocked" },
  TaskCanceled: { dot: "bg-slate-400", title: "TaskCanceled" },
  DecompositionCreated: { dot: "bg-orange-500", title: "DecompositionCreated" },
  WaitRequested: { dot: "bg-amber-500", title: "WaitRequested" },
  WaitResolved: { dot: "bg-amber-500", title: "WaitResolved" },
};

function readString(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function readNumber(value: unknown): number | null {
  return typeof value === "number" ? value : null;
}

function styleForEvent(event: TaskEvent): EventStyle {
  if (event.type === "AgentExited") {
    const exitCode = readNumber(event.exitCode);
    const dot = exitCode === 0 ? "bg-emerald-500" : exitCode !== null ? "bg-red-500" : "bg-blue-500";
    return { dot, title: "AgentExited" };
  }

  return EVENT_STYLES[event.type] ?? { dot: "bg-slate-400", title: event.type };
}

function linesFor(event: TaskEvent): string[] {
  switch (event.type) {
    case "TaskCreated": {
      const metadata = (event.metadata ?? {}) as Record<string, unknown>;
      const priority = readString(metadata.priority) ?? "medium";
      const assignee = readString(metadata.assignee) ?? "unassigned";
      return [`Title: ${readString(event.title) ?? "-"}`, `Priority: ${priority} | Assignee: ${assignee}`];
    }
    case "LeaseGranted":
      return [
        `Fence: ${readNumber(event.fenceToken) ?? "-"} | Agent: ${readString(event.agentId) ?? "-"}`,
        `Phase: ${readString(event.phase) ?? "-"} | Session: ${readString(event.sessionId) ?? "-"}`,
      ];
    case "AgentStarted": {
      const ctx = (event.agentContext ?? {}) as Record<string, unknown>;
      return [
        `Agent: ${readString(ctx.agentId) ?? "-"} | Session: ${readString(ctx.sessionId) ?? "-"}`,
        `Model: ${readString(ctx.modelId) ?? "-"}`,
      ];
    }
    case "AgentExited":
      return [`Exit code: ${readNumber(event.exitCode) ?? "-"} | Reported cost: ${readNumber(event.reportedCost) ?? "-"}`];
    case "PhaseTransition": {
      const from = (event.from ?? {}) as Record<string, unknown>;
      const to = (event.to ?? {}) as Record<string, unknown>;
      const lines = [
        `${readString(from.phase) ?? "-"}.${readString(from.condition) ?? "-"} -> ${readString(to.phase) ?? "-"}.${readString(to.condition) ?? "-"}`,
      ];
      const reasonCode = readString(event.reasonCode);
      if (reasonCode) {
        lines.push(`Code: ${reasonCode}`);
      }
      lines.push(`Reason: ${readString(event.reason) ?? "-"}`);
      return lines;
    }
    case "RetryScheduled":
      return [
        `Reason: ${readString(event.reason) ?? "-"} | Attempt: ${readNumber(event.attemptNumber) ?? "-"}`,
        `Retry after: ${readNumber(event.retryAfter) ? formatDate(event.retryAfter as number) : "-"}`,
      ];
    case "BackoffExpired":
      return [`Phase: ${readString(event.phase) ?? "-"}`];
    case "ReviewVerdictSubmitted":
      return [
        `Reviewer: ${readString(event.reviewer) ?? "-"} | Verdict: ${readString(event.verdict) ?? "-"}`,
        `Reason: ${readString(event.reasoning) ?? "-"}`,
      ];
    case "ReviewPolicyMet":
      return [`Outcome: ${readString(event.outcome) ?? "-"} | ${readString(event.summary) ?? "-"}`];
    case "TaskCompleted":
      return [`State ref: ${JSON.stringify(event.stateRef ?? {})}`];
    case "TaskFailed": {
      const summary = (event.summary ?? {}) as Record<string, unknown>;
      return [
        `Reason: ${readString(event.reason) ?? "-"} | Phase: ${readString(event.phase) ?? "-"}`,
        `What failed: ${readString(summary.whatFailed) ?? "-"}`,
      ];
    }
    case "TaskBlocked": {
      const lines = [`Reason: ${readString(event.reason) ?? "-"}`];
      const reasonCode = readString(event.reasonCode);
      if (reasonCode) {
        lines.push(`Code: ${reasonCode}`);
      }
      return lines;
    }
    case "TaskCanceled":
      return [`Reason: ${readString(event.reason) ?? "manual"}`];
    case "DecompositionCreated": {
      const children = Array.isArray(event.children) ? event.children.length : 0;
      return [`Version: ${readNumber(event.version) ?? "-"} | Children: ${children}`];
    }
    case "WaitRequested": {
      const dep = (event.dependency ?? {}) as Record<string, unknown>;
      return [`Dependency: ${readString(dep.type) ?? "-"} -> ${readString(dep.target) ?? "-"}`];
    }
    case "WaitResolved":
      return [`Resolution: ${readString(event.resolution) ?? "-"} | Action: ${readString(event.action) ?? "-"}`];
    default:
      return ["No formatter for this event type."];
  }
}

export default function EventEntry({ event }: EventEntryProps) {
  const style = styleForEvent(event);
  const lines = linesFor(event);

  return (
    <article className="relative pl-7">
      <span className={`absolute left-0 top-1.5 h-3 w-3 rounded-full ${style.dot}`} />
      <div className="rounded border border-slate-200 bg-white p-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <time className="font-mono text-slate-600">{formatDate(event.ts)}</time>
          <span className="font-semibold text-slate-900">{style.title}</span>
        </div>

        <div className="mt-2 space-y-1 text-sm text-slate-700">
          {lines.map((line, index) => (
            <p key={`${event.type}-${index}`}>{line}</p>
          ))}
        </div>

        <details className="mt-2">
          <summary className="cursor-pointer text-xs text-slate-500 hover:text-slate-700">Raw event JSON</summary>
          <pre className="mt-2 max-h-60 overflow-auto rounded bg-slate-900 p-2 text-xs text-slate-100">
            {JSON.stringify(event, null, 2)}
          </pre>
        </details>
      </div>
    </article>
  );
}
