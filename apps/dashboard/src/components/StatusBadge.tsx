import type { DisplayStatus } from "@/types/task";
import { getStatusDisplay } from "@/lib/status";

interface StatusBadgeProps {
  status?: DisplayStatus;
  terminal?: string | null;
  phase?: string | null;
  condition?: string | null;
  isActiveDispatch?: boolean;
}

const TONE_CLASSES: Record<string, string> = {
  green: "bg-emerald-100 text-emerald-800 border-emerald-200",
  red: "bg-rose-100 text-rose-800 border-rose-200",
  slate: "bg-slate-100 text-slate-700 border-slate-200",
  violet: "bg-violet-100 text-violet-800 border-violet-200",
  blue: "bg-blue-100 text-blue-800 border-blue-200",
  yellow: "bg-amber-100 text-amber-900 border-amber-200",
  cyan: "bg-cyan-100 text-cyan-900 border-cyan-200",
  orange: "bg-orange-100 text-orange-900 border-orange-200",
};

export default function StatusBadge({ status, terminal, phase, condition, isActiveDispatch = false }: StatusBadgeProps) {
  const display = getStatusDisplay({ status, terminal, phase, condition });
  const toneClass = TONE_CLASSES[display.tone] ?? TONE_CLASSES.slate;

  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${toneClass}`}>
      {isActiveDispatch && display.key === "running" ? (
        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-600" aria-hidden />
      ) : null}
      {display.label}
    </span>
  );
}
