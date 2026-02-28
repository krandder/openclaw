import { useMemo, useState } from "react";
import type { SessionMessage as SessionMessageModel } from "@/api/dashboard";
import ToolCallBlock from "@/components/ToolCallBlock";
import { formatDate, formatNumber, truncateText } from "@/lib/format";

interface SessionMessageProps {
  message: SessionMessageModel;
  raw?: boolean;
}

function roleStyle(role: SessionMessageModel["role"]): string {
  if (role === "user") {
    return "border-sky-200 bg-sky-50";
  }
  if (role === "assistant") {
    return "border-violet-200 bg-violet-50";
  }
  return "ml-6 border-slate-200 bg-slate-50 text-sm";
}

export default function SessionMessage({ message, raw = false }: SessionMessageProps) {
  const [toolExpanded, setToolExpanded] = useState(false);

  const timestampLabel = useMemo(() => {
    if (!message.timestamp) return "Unknown time";
    return formatDate(message.timestamp);
  }, [message.timestamp]);

  if (raw) {
    return (
      <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-3 text-xs text-slate-100">
        {JSON.stringify(message, null, 2)}
      </pre>
    );
  }

  const usage = message.usage;
  const totalTokens = usage ? usage.inputTokens + usage.outputTokens : 0;

  const toolContent = message.content ?? "";
  const toolTruncated = truncateText(toolContent, 200);
  const canExpandTool = toolContent.length > 200;

  return (
    <article className={`rounded-lg border p-3 ${roleStyle(message.role)}`}>
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="rounded bg-white/80 px-1.5 py-0.5 text-xs font-semibold uppercase text-slate-700">{message.role}</span>
          {message.role === "tool" && message.toolName ? (
            <span className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs font-mono text-slate-700">
              {message.toolName}
            </span>
          ) : null}
        </div>

        <div className="text-right text-xs text-slate-500">
          <p>{timestampLabel}</p>
          {message.role === "assistant" && usage ? (
            <p className="font-mono text-[11px] text-slate-600">
              ${usage.cost.toFixed(3)} | {formatNumber(totalTokens)} tok
            </p>
          ) : null}
        </div>
      </header>

      {message.role === "tool" ? (
        <div className="mt-2 space-y-2">
          <pre className="whitespace-pre-wrap break-words text-xs text-slate-700">{toolExpanded ? toolContent : toolTruncated || "(empty)"}</pre>
          {canExpandTool ? (
            <button
              type="button"
              onClick={() => setToolExpanded((current) => !current)}
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700 hover:bg-slate-100"
            >
              {toolExpanded ? "Collapse" : "Expand"}
            </button>
          ) : null}
        </div>
      ) : (
        <pre className="mt-2 whitespace-pre-wrap break-words text-sm text-slate-800">{message.content || "(empty)"}</pre>
      )}

      {message.role === "assistant" && message.toolCalls && message.toolCalls.length > 0 ? (
        <div className="mt-2 space-y-1.5">
          {message.toolCalls.map((call, index) => (
            <ToolCallBlock key={`${message.id}-tool-${index}`} call={call} />
          ))}
        </div>
      ) : null}
    </article>
  );
}
