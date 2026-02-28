import TimeAgo from "@/components/TimeAgo";
import type { CommsPendingRequest } from "@/types/comms";

interface PendingPairingsProps {
  requests: CommsPendingRequest[];
}

function clean(value: string | null | undefined): string | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function usernameLabel(username: string | null | undefined): string {
  const normalized = clean(username);
  return normalized ? `@${normalized}` : "—";
}

export default function PendingPairings({ requests }: PendingPairingsProps) {
  if (requests.length === 0) {
    return <p className="text-sm text-slate-600">No pending pairing requests.</p>;
  }

  return (
    <div className="space-y-3">
      {requests.map((request) => {
        const firstName = clean(request.meta?.firstName) ?? "—";

        return (
          <article key={request.id} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="grid gap-2 text-sm text-slate-700 sm:grid-cols-2">
              <p>
                Telegram ID:
                <code className="ml-1 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-800">{request.id}</code>
              </p>
              <p>Username: {usernameLabel(request.meta?.username)}</p>
              <p>First name: {firstName}</p>
              <p>
                Pairing code:
                <code className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs text-amber-900">{request.code}</code>
              </p>
              <p className="sm:col-span-2 flex flex-wrap items-center gap-1 text-slate-600">
                <span>Requested:</span>
                <TimeAgo value={request.createdAt} />
              </p>
            </div>
          </article>
        );
      })}
    </div>
  );
}
