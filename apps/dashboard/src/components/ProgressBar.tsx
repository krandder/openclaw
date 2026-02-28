interface ProgressBarProps {
  fraction: number;
  variant?: "budget" | "success" | "workstream";
  label?: string;
}

function progressColor(fraction: number, variant: "budget" | "success" | "workstream"): string {
  if (variant === "success") {
    if (fraction >= 0.95) return "bg-emerald-500";
    if (fraction >= 0.8) return "bg-amber-500";
    return "bg-rose-500";
  }

  if (variant === "workstream") {
    if (fraction > 0.75) return "bg-emerald-500";
    if (fraction > 0.25) return "bg-amber-500";
    return "bg-sky-500";
  }

  if (fraction < 0.5) return "bg-emerald-500";
  if (fraction < 0.8) return "bg-amber-500";
  return "bg-rose-500";
}

export default function ProgressBar({ fraction, variant = "budget", label = "Progress" }: ProgressBarProps) {
  const clamped = Math.max(0, Math.min(1, fraction));
  const percentage = Math.round(clamped * 100);

  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percentage}
    >
      <div
        className={`h-full transition-all duration-300 ${progressColor(clamped, variant)}`}
        style={{ width: `${percentage}%` }}
      />
    </div>
  );
}
