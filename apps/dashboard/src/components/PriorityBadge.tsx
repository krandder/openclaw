import { normalizePriority, type NormalizedPriority } from "@/lib/status";

interface PriorityBadgeProps {
  priority: string | null | undefined;
  compact?: boolean;
}

const PRIORITY_CLASS: Record<NormalizedPriority, string> = {
  critical: "bg-rose-100 text-rose-900 border-rose-300 font-semibold",
  high: "bg-orange-100 text-orange-900 border-orange-300",
  medium: "bg-slate-100 text-slate-700 border-slate-200",
  low: "bg-slate-50 text-slate-500 border-slate-200",
  backlog: "bg-slate-50 text-slate-400 border-slate-200",
};

const PRIORITY_ABBR: Record<NormalizedPriority, string> = {
  critical: "CRIT",
  high: "HIGH",
  medium: "MED",
  low: "LOW",
  backlog: "BKL",
};

export default function PriorityBadge({ priority, compact = false }: PriorityBadgeProps) {
  const normalized = normalizePriority(priority);
  const styles = PRIORITY_CLASS[normalized] ?? PRIORITY_CLASS.medium;
  const label = compact ? (PRIORITY_ABBR[normalized] ?? normalized.toUpperCase()) : normalized;

  return (
    <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs ${styles}`}>
      {label}
    </span>
  );
}
