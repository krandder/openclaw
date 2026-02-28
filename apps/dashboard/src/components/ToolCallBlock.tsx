import { useMemo, useState } from "react";
import type { ToolCall } from "@/api/dashboard";
import { truncateText } from "@/lib/format";

interface ToolCallBlockProps {
  call: ToolCall;
}

function toArgumentText(value: unknown): string {
  if (value === null || value === undefined) {
    return "{}";
  }

  if (typeof value === "string") {
    return value;
  }

  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export default function ToolCallBlock({ call }: ToolCallBlockProps) {
  const [expanded, setExpanded] = useState(false);

  const argumentText = useMemo(() => toArgumentText(call.arguments), [call.arguments]);
  const preview = useMemo(() => truncateText(argumentText.replace(/\s+/g, " "), 120), [argumentText]);

  return (
    <div className="rounded border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700">
      <button
        type="button"
        className="inline-flex items-center gap-1 font-mono text-slate-700 hover:text-slate-900"
        onClick={() => setExpanded((current) => !current)}
      >
        <span>{expanded ? "▼" : "▶"}</span>
        <span>Tool: {call.name}</span>
      </button>

      {expanded ? (
        <pre className="mt-1 overflow-x-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-[11px] text-slate-700">
          {argumentText}
        </pre>
      ) : (
        <p className="mt-1 font-mono text-[11px] text-slate-500">{preview}</p>
      )}
    </div>
  );
}
