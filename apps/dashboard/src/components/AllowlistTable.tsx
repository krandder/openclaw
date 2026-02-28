import type { AllowlistRow } from "@/types/comms";

interface AllowlistTableProps {
  rows: AllowlistRow[];
}

function usernameLabel(username: string | null): string {
  return username ? `@${username}` : "—";
}

export default function AllowlistTable({ rows }: AllowlistTableProps) {
  if (rows.length === 0) {
    return <p className="text-sm text-slate-600">No allowlist entries found.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="min-w-full divide-y divide-slate-200 text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-600">
          <tr>
            <th className="px-3 py-2 font-semibold">ID</th>
            <th className="px-3 py-2 font-semibold">Name</th>
            <th className="px-3 py-2 font-semibold">Username</th>
            <th className="px-3 py-2 font-semibold">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 text-slate-700">
          {rows.map((row) => (
            <tr key={row.id}>
              <td className="px-3 py-2">
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-800">{row.id}</code>
              </td>
              <td className="px-3 py-2">{row.name}</td>
              <td className="px-3 py-2">{usernameLabel(row.username)}</td>
              <td className="px-3 py-2">
                <span
                  className={[
                    "inline-flex rounded-full px-2 py-0.5 text-xs font-medium",
                    row.status === "Active" ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700",
                  ].join(" ")}
                >
                  {row.status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
