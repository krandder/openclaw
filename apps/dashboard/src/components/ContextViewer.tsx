import { Link } from "react-router";

interface ContextViewerProps {
  context: Record<string, unknown> | string | null;
}

function isTaskKey(key: string): boolean {
  const normalized = key.toLowerCase();
  return normalized === "taskid" || normalized === "task_id" || normalized.endsWith("taskid") || normalized.endsWith("task_id");
}

function isPrimitive(value: unknown): value is string | number | boolean {
  return typeof value === "string" || typeof value === "number" || typeof value === "boolean";
}

function renderValue(key: string, value: unknown) {
  if (value === null || value === undefined) {
    return <span className="text-slate-400">null</span>;
  }

  if (isTaskKey(key) && (typeof value === "string" || typeof value === "number")) {
    const taskId = String(value);
    return (
      <Link to={`/tasks/${taskId}`} className="font-mono text-blue-700 hover:text-blue-900 hover:underline">
        {taskId}
      </Link>
    );
  }

  if (isPrimitive(value)) {
    return <span className="font-mono text-slate-800">{String(value)}</span>;
  }

  return (
    <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-700">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export default function ContextViewer({ context }: ContextViewerProps) {
  if (context === null) {
    return <p className="text-xs text-slate-500">No context.</p>;
  }

  if (typeof context === "string") {
    return <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-slate-50 p-2 text-xs text-slate-700">{context}</pre>;
  }

  const entries = Object.entries(context);
  if (entries.length === 0) {
    return <p className="text-xs text-slate-500">No context.</p>;
  }

  return (
    <div className="space-y-1 rounded border border-slate-200 bg-white p-2">
      {entries.map(([key, value]) => (
        <div key={key} className="grid gap-2 border-b border-slate-100 py-1 text-xs last:border-b-0 sm:grid-cols-[140px_1fr]">
          <span className="font-semibold text-slate-600">{key}</span>
          <div>{renderValue(key, value)}</div>
        </div>
      ))}
    </div>
  );
}
