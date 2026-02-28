import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { listSessions, type SessionListAgent, type SessionListResponse } from "@/api/dashboard";
import AgentBadge from "@/components/AgentBadge";
import Spinner from "@/components/Spinner";
import TimeAgo from "@/components/TimeAgo";
import { usePolling } from "@/hooks/usePolling";
import { formatNumber } from "@/lib/format";

const POLL_MS = 60_000;
const MB = 1024 * 1024;
const KNOWN_AGENTS = ["hermes", "coder", "analyst", "coder-lite", "orchestrator", "ceo", "decomposer"];

function toErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function parseMinSize(value: string | null): number {
  if (!value) return 0;
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed) || parsed <= 0) return 0;
  return parsed;
}

function formatBytes(sizeBytes: number): string {
  if (sizeBytes < 1024) {
    return `${formatNumber(sizeBytes)} B`;
  }
  if (sizeBytes < MB) {
    return `${(sizeBytes / 1024).toFixed(1)} KB`;
  }
  return `${(sizeBytes / MB).toFixed(1)} MB`;
}

function sizeTone(sizeBytes: number): string {
  if (sizeBytes < MB) {
    return "text-emerald-700";
  }
  if (sizeBytes <= 5 * MB) {
    return "text-amber-700";
  }
  return "text-rose-700";
}

export default function Sessions() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [index, setIndex] = useState<SessionListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);
  const [collapsedByAgent, setCollapsedByAgent] = useState<Record<string, boolean>>({});

  const agentFilter = searchParams.get("agent") ?? "all";
  const minSize = parseMinSize(searchParams.get("minSize"));
  const searchFilter = (searchParams.get("q") ?? "").trim();
  const searchFilterLower = searchFilter.toLowerCase();

  const setParam = (mutator: (next: URLSearchParams) => void, replace = false) => {
    const next = new URLSearchParams(searchParams);
    mutator(next);
    setSearchParams(next, { replace });
  };

  const fetchSessions = useCallback(async () => {
    try {
      const selectedAgent = agentFilter === "all" ? undefined : agentFilter;
      const payload = await listSessions(selectedAgent);
      setIndex(payload);
      setError(null);
      setLoading(false);
      setLastUpdatedAt(Date.now());
    } catch (fetchError) {
      setError(toErrorMessage(fetchError));
      setLoading(false);
    }
  }, [agentFilter]);

  usePolling(fetchSessions, POLL_MS, true);

  useEffect(() => {
    const groups = index?.agents ?? [];
    if (groups.length === 0) {
      return;
    }

    setCollapsedByAgent((current) => {
      const next: Record<string, boolean> = {};
      for (const group of groups) {
        next[group.agentId] = current[group.agentId] ?? false;
      }
      return next;
    });
  }, [index]);

  const agentOptions = useMemo(() => {
    const merged = new Set<string>();
    for (const known of KNOWN_AGENTS) {
      merged.add(known);
    }
    for (const group of index?.agents ?? []) {
      merged.add(group.agentId);
    }
    return ["all", ...Array.from(merged)];
  }, [index]);

  const filteredGroups = useMemo(() => {
    const groups = index?.agents ?? [];
    const output: SessionListAgent[] = [];

    for (const group of groups) {
      const sessions = group.sessions
        .filter((session) => session.sizeBytes >= minSize)
        .filter((session) => {
          if (searchFilterLower.length === 0) return true;
          return session.sessionId.toLowerCase().includes(searchFilterLower);
        })
        .sort((a, b) => Date.parse(b.modifiedAt) - Date.parse(a.modifiedAt));

      if (sessions.length === 0) continue;
      output.push({ ...group, sessions });
    }

    return output;
  }, [index, minSize, searchFilterLower]);

  const totalVisible = useMemo(
    () => filteredGroups.reduce((sum, group) => sum + group.sessions.length, 0),
    [filteredGroups],
  );

  const sidecarUnavailable = Boolean(error) && !index;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Sessions</h1>
          <p className="mt-1 text-sm text-slate-600">
            {formatNumber(totalVisible)} visible sessions
            {lastUpdatedAt ? (
              <>
                {" · Updated "}
                <TimeAgo value={lastUpdatedAt} />
              </>
            ) : null}
          </p>
        </div>
        {loading && !index ? <Spinner label="Loading sessions" /> : null}
      </header>

      {sidecarUnavailable ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Session data requires the dashboard sidecar API. Start it with <code>systemctl --user start dashboard-api</code>.
        </div>
      ) : null}

      {error && !sidecarUnavailable ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Last refresh warning: {error}
        </div>
      ) : null}

      <section className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="grid gap-3 md:grid-cols-3">
          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Agent
            <select
              value={agentFilter}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParam((next) => {
                  if (value === "all") next.delete("agent");
                  else next.set("agent", value);
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm text-slate-800"
            >
              {agentOptions.map((option) => (
                <option key={option} value={option}>
                  {option === "all" ? "All" : option}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Size
            <select
              value={minSize > 0 ? String(minSize) : "all"}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParam((next) => {
                  if (value === "all") next.delete("minSize");
                  else next.set("minSize", value);
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm text-slate-800"
            >
              <option value="all">All</option>
              <option value={String(MB)}>&gt; 1 MB</option>
              <option value={String(5 * MB)}>&gt; 5 MB</option>
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Search
            <input
              value={searchFilter}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParam((next) => {
                  if (value.trim().length === 0) next.delete("q");
                  else next.set("q", value);
                }, true);
              }}
              placeholder="Search session IDs..."
              className="mt-1 h-9 w-full rounded border border-slate-300 px-3 text-sm font-normal normal-case"
            />
          </label>
        </div>
      </section>

      {filteredGroups.length === 0 && !loading ? (
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-8 text-center text-sm text-slate-600">No sessions found.</div>
      ) : null}

      <div className="space-y-3">
        {filteredGroups.map((group) => {
          const collapsed = collapsedByAgent[group.agentId] ?? false;

          return (
            <section key={group.agentId} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
              <button
                type="button"
                onClick={() => {
                  setCollapsedByAgent((current) => ({
                    ...current,
                    [group.agentId]: !collapsed,
                  }));
                }}
                className="flex w-full items-center justify-between border-b border-slate-200 px-3 py-2 text-left hover:bg-slate-50"
              >
                <div className="flex items-center gap-2">
                  <span className="text-slate-500">{collapsed ? "▶" : "▼"}</span>
                  <AgentBadge agent={group.agentId} />
                  <span className="text-sm text-slate-600">({formatNumber(group.sessionCount)} sessions)</span>
                </div>
              </button>

              {!collapsed ? (
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="w-[200px] px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                          Session ID
                        </th>
                        <th className="w-[120px] px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                          Modified
                        </th>
                        <th className="w-[90px] px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                          Size
                        </th>
                        <th className="w-[90px] px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
                          Source
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {group.sessions.map((session) => (
                        <tr key={`${group.agentId}-${session.sessionId}`} className="hover:bg-slate-50">
                          <td className="px-3 py-2 text-sm">
                            <Link
                              to={`/sessions/${group.agentId}/${session.sessionId}`}
                              title={session.sessionId}
                              className="font-mono text-blue-700 hover:text-blue-900 hover:underline"
                            >
                              {session.sessionId.slice(0, 8)}...
                            </Link>
                          </td>
                          <td className="px-3 py-2">
                            <TimeAgo value={session.modifiedAt} />
                          </td>
                          <td className={`px-3 py-2 text-sm font-medium ${sizeTone(session.sizeBytes)}`}>
                            {formatBytes(session.sizeBytes)}
                          </td>
                          <td className="px-3 py-2 text-sm">
                            <span className="inline-flex rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                              {session.source}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
            </section>
          );
        })}
      </div>
    </div>
  );
}
