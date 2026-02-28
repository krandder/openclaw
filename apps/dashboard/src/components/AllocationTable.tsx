import AgentBadge from "@/components/AgentBadge";
import { truncateText } from "@/lib/format";
import type { AllocationDecision } from "@/types/models";

interface AllocationTableProps {
  decisions: Record<string, AllocationDecision>;
}

export default function AllocationTable({ decisions }: AllocationTableProps) {
  const rows = Object.entries(decisions).sort(([a], [b]) => a.localeCompare(b));

  if (rows.length === 0) {
    return <p className="text-sm text-slate-600">Allocation data not available.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-2 py-2">Agent</th>
            <th className="px-2 py-2">Provider</th>
            <th className="px-2 py-2">Model</th>
            <th className="px-2 py-2">Decision</th>
            <th className="px-2 py-2">Reason</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([agent, decision]) => {
            const verdict = (decision.decision ?? "deny").toLowerCase();
            const reason = decision.reason || "-";
            return (
              <tr key={agent} className="border-t border-slate-200">
                <td className="px-2 py-2">
                  <AgentBadge agent={agent} />
                </td>
                <td className="px-2 py-2 text-slate-800">{decision.provider || "-"}</td>
                <td className="px-2 py-2 text-slate-800" title={decision.model || ""}>
                  {truncateText(decision.model || "-", 44)}
                </td>
                <td className="px-2 py-2">
                  <span
                    className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${
                      verdict === "allow"
                        ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                        : "border-rose-300 bg-rose-50 text-rose-800"
                    }`}
                  >
                    {verdict}
                  </span>
                </td>
                <td className="px-2 py-2 text-slate-700" title={reason}>
                  {truncateText(reason, 56)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
