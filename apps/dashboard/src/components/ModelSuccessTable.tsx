import ProgressBar from "@/components/ProgressBar";
import { formatPercent, normalizeSuccessMetric } from "@/lib/models";
import type { ModelSuccessRow, SuccessRateValue } from "@/types/models";

interface ModelSuccessTableProps {
  rates: Record<string, SuccessRateValue>;
}

function buildRows(rates: Record<string, SuccessRateValue>): ModelSuccessRow[] {
  return Object.entries(rates)
    .map(([model, value]) => {
      const normalized = normalizeSuccessMetric(value);
      return {
        model,
        rate: normalized.rate,
        success: normalized.success,
        total: normalized.total,
      };
    })
    .sort((a, b) => {
      const left = a.rate === null ? Number.POSITIVE_INFINITY : a.rate;
      const right = b.rate === null ? Number.POSITIVE_INFINITY : b.rate;
      return left - right;
    });
}

export default function ModelSuccessTable({ rates }: ModelSuccessTableProps) {
  const rows = buildRows(rates);

  if (rows.length === 0) {
    return <p className="text-sm text-slate-600">No model success data available.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-2 py-2">Model</th>
            <th className="px-2 py-2">Rate</th>
            <th className="px-2 py-2">Bar</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.model} className="border-t border-slate-200">
              <td className="px-2 py-2 text-slate-800">{row.model}</td>
              <td className="px-2 py-2 text-slate-700">
                {formatPercent(row.rate)}
                {row.success !== null && row.total !== null ? ` (${row.success}/${row.total})` : ""}
              </td>
              <td className="px-2 py-2">
                <ProgressBar
                  fraction={row.rate === null ? 0 : row.rate / 100}
                  variant="success"
                  label={`Success rate for ${row.model}`}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
