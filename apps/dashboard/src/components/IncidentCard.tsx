import { Link } from "react-router";
import type { Incident } from "@/api/dashboard";
import ContextViewer from "@/components/ContextViewer";
import TimeAgo from "@/components/TimeAgo";
import { formatDate } from "@/lib/format";

interface IncidentCardProps {
  incident: Incident;
  expanded: boolean;
  onToggle: () => void;
}

function severityStyle(severity: Incident["severity"]): { icon: string; badge: string; border: string } {
  if (severity === "critical") {
    return { icon: "🔴", badge: "bg-rose-100 text-rose-900 border-rose-300", border: "border-l-rose-500" };
  }
  if (severity === "error") {
    return { icon: "🔴", badge: "bg-orange-100 text-orange-900 border-orange-300", border: "border-l-orange-500" };
  }
  if (severity === "warning") {
    return { icon: "🟡", badge: "bg-amber-100 text-amber-900 border-amber-300", border: "border-l-amber-500" };
  }
  return { icon: "⚪", badge: "bg-slate-100 text-slate-800 border-slate-300", border: "border-l-slate-400" };
}

function normalizeTags(tags: Incident["tags"]): string[] {
  if (Array.isArray(tags)) {
    return tags.map((tag) => String(tag));
  }

  if (typeof tags === "string") {
    try {
      const parsed = JSON.parse(tags);
      if (Array.isArray(parsed)) {
        return parsed.map((tag) => String(tag));
      }
    } catch {
      return tags
        .split(",")
        .map((tag) => tag.trim())
        .filter((tag) => tag.length > 0);
    }
  }

  return [];
}

function formatClock(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "--:--";

  return new Intl.DateTimeFormat("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(parsed);
}

export default function IncidentCard({ incident, expanded, onToggle }: IncidentCardProps) {
  const styles = severityStyle(incident.severity);
  const tags = normalizeTags(incident.tags);

  return (
    <article className={`rounded-lg border border-slate-200 border-l-4 bg-white ${styles.border}`}>
      <button
        type="button"
        onClick={onToggle}
        className="w-full px-3 py-3 text-left hover:bg-slate-50"
      >
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span>{styles.icon}</span>
          <time title={formatDate(incident.ts)} className="font-mono text-xs text-slate-600">
            {formatClock(incident.ts)}
          </time>
          <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${styles.badge}`}>
            {incident.category}
          </span>
          {incident.resolved ? <span className="text-xs text-emerald-700">✓ resolved</span> : null}
        </div>

        <p className="mt-1 text-sm font-medium text-slate-900">{incident.summary}</p>

        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span>Source: {incident.source ?? "unknown"}</span>
          {tags.length > 0 ? (
            <span className="flex flex-wrap items-center gap-1">
              {tags.map((tag) => (
                <span key={tag} className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700">
                  {tag}
                </span>
              ))}
            </span>
          ) : null}
        </div>
      </button>

      {expanded ? (
        <div className="space-y-3 border-t border-slate-200 px-3 py-3 text-sm text-slate-700">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-mono text-slate-700">{incident.id}</span>
            <button
              type="button"
              className="rounded border border-slate-300 px-2 py-0.5 text-xs text-slate-700 hover:bg-slate-50"
              onClick={() => {
                void navigator.clipboard?.writeText(incident.id);
              }}
            >
              Copy ID
            </button>
            <span title={formatDate(incident.ts)} className="text-slate-500">
              <TimeAgo value={incident.ts} />
            </span>
          </div>

          {incident.detail ? (
            <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-700">{incident.detail}</pre>
          ) : null}

          <div>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Context</p>
            <ContextViewer context={incident.context} />
          </div>

          <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
            <p>
              <span className="font-semibold text-slate-800">Detection:</span> {incident.detection ?? "unknown"}
            </p>
            {incident.chain_id ? (
              <p>
                <span className="font-semibold text-slate-800">Chain ID:</span> {incident.chain_id}
              </p>
            ) : null}
            {incident.parent_id ? (
              <p>
                <span className="font-semibold text-slate-800">Parent:</span>{" "}
                <Link to={`/incidents?q=${encodeURIComponent(incident.parent_id)}`} className="font-mono text-blue-700 hover:text-blue-900 hover:underline">
                  {incident.parent_id}
                </Link>
              </p>
            ) : null}
            {incident.resolved_at ? (
              <p>
                <span className="font-semibold text-slate-800">Resolved at:</span> {formatDate(incident.resolved_at)}
              </p>
            ) : null}
            {incident.resolved_by ? (
              <p>
                <span className="font-semibold text-slate-800">Resolved by:</span> {incident.resolved_by}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </article>
  );
}
