import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import {
  getIncidents,
  getIncidentStats,
  type Incident,
  type IncidentResponse,
  type IncidentStatsResponse,
} from "@/api/dashboard";
import CategoryBreakdown from "@/components/CategoryBreakdown";
import IncidentCard from "@/components/IncidentCard";
import IncidentSummaryCards from "@/components/IncidentSummaryCards";
import Spinner from "@/components/Spinner";
import TimeAgo from "@/components/TimeAgo";
import { usePolling } from "@/hooks/usePolling";
import { formatNumber } from "@/lib/format";

const PAGE_SIZE = 50;
const DEFAULT_HOURS = 24;

const SEVERITIES = ["critical", "error", "warning", "info"] as const;
const HOURS_OPTIONS = [1, 6, 24, 168, 720];

const KNOWN_CATEGORIES = [
  "agent-crash",
  "agent-timeout",
  "agent-error",
  "tool-failure",
  "task-blocked",
  "retry-exhausted",
  "rate-limit",
  "context-overflow",
  "deploy-failure",
  "health-check-fail",
  "connectivity",
  "pairing-failure",
  "data-inconsistency",
  "performance",
  "security",
  "config-error",
  "resource-exhaustion",
  "delivery-failure",
  "unexpected-behavior",
] as const;

function toErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function isSidecarUnavailable(message: string): boolean {
  const normalized = message.toLowerCase();
  return normalized.includes("failed to fetch") || normalized.includes("network") || normalized.includes("econnrefused");
}

function isDatabaseUnavailable(message: string): boolean {
  return message.toLowerCase().includes("database");
}

function parseSeverityCsv(raw: string | null): string[] {
  if (!raw) return [];
  return raw
    .split(",")
    .map((value) => value.trim().toLowerCase())
    .filter((value) => SEVERITIES.includes(value as (typeof SEVERITIES)[number]));
}

function parseHours(raw: string | null): number {
  if (!raw) return DEFAULT_HOURS;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed <= 0) return DEFAULT_HOURS;
  return parsed;
}

function parseResolved(raw: string | null): boolean | null {
  if (raw === "true") return true;
  if (raw === "false") return false;
  return null;
}

function normalizeIncident(incident: Incident): Incident {
  return {
    ...incident,
    source: incident.source ?? null,
    detection: incident.detection ?? null,
    detail: incident.detail ?? null,
    context: incident.context ?? null,
    tags: incident.tags ?? [],
    chain_id: incident.chain_id ?? null,
    parent_id: incident.parent_id ?? null,
    resolved: Boolean(incident.resolved),
    resolved_at: incident.resolved_at ?? null,
    resolved_by: incident.resolved_by ?? null,
  };
}

function sinceFromHours(hours: number): string {
  return new Date(Date.now() - hours * 60 * 60 * 1000).toISOString();
}

function defaultStats(hours: number): IncidentStatsResponse {
  return {
    ok: true,
    total: 0,
    hours,
    by_severity: {
      critical: 0,
      error: 0,
      warning: 0,
      info: 0,
    },
    by_category: {},
  };
}

export default function Incidents() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [stats, setStats] = useState<IncidentStatsResponse>(defaultStats(DEFAULT_HOURS));
  const [statsLoading, setStatsLoading] = useState(true);
  const [statsError, setStatsError] = useState<string | null>(null);

  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [expandedById, setExpandedById] = useState<Record<string, boolean>>({});
  const [listLimit, setListLimit] = useState(PAGE_SIZE);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<number | null>(null);

  const initializedResolvedRef = useRef(false);

  const selectedSeverities = parseSeverityCsv(searchParams.get("severity"));
  const categoryFilter = searchParams.get("category");
  const resolvedFilter = parseResolved(searchParams.get("resolved"));
  const hours = parseHours(searchParams.get("hours"));
  const searchFilter = (searchParams.get("q") ?? "").trim();

  const summaryActiveSeverity = selectedSeverities.length === 1 ? selectedSeverities[0] : null;

  const setParams = (mutator: (next: URLSearchParams) => void, replace = false) => {
    const next = new URLSearchParams(searchParams);
    mutator(next);
    setSearchParams(next, { replace });
  };

  useEffect(() => {
    if (initializedResolvedRef.current) {
      return;
    }
    initializedResolvedRef.current = true;

    if (searchParams.get("resolved") === null) {
      setParams((next) => {
        next.set("resolved", "false");
      }, true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const serverFilterKey = `${selectedSeverities.join(",")}|${categoryFilter ?? ""}|${resolvedFilter ?? "all"}|${hours}`;

  useEffect(() => {
    setListLimit(PAGE_SIZE);
    setExpandedById({});
  }, [serverFilterKey]);

  const fetchStats = useCallback(async () => {
    try {
      const response = await getIncidentStats(hours);
      setStats(response);
      setStatsError(null);
      setStatsLoading(false);
      setLastUpdatedAt(Date.now());
    } catch (error) {
      setStatsError(toErrorMessage(error));
      setStatsLoading(false);
    }
  }, [hours]);

  const fetchIncidents = useCallback(async () => {
    try {
      const apiSeverity = selectedSeverities.length === 1 ? selectedSeverities[0] : undefined;

      const response: IncidentResponse = await getIncidents({
        severity: apiSeverity,
        category: categoryFilter ?? undefined,
        since: sinceFromHours(hours),
        resolved: resolvedFilter === null ? undefined : String(resolvedFilter),
        limit: listLimit,
      });

      setIncidents(response.incidents.map(normalizeIncident));
      setListError(null);
      setListLoading(false);
      setLastUpdatedAt(Date.now());
    } catch (error) {
      setListError(toErrorMessage(error));
      setListLoading(false);
    }
  }, [categoryFilter, hours, listLimit, resolvedFilter, selectedSeverities]);

  useEffect(() => {
    void fetchStats();
  }, [fetchStats]);

  useEffect(() => {
    void fetchIncidents();
  }, [fetchIncidents]);

  usePolling(fetchStats, 60_000, true);
  usePolling(fetchIncidents, 30_000, true);

  const categoryOptions = useMemo(() => {
    const options = new Set<string>(KNOWN_CATEGORIES);
    for (const key of Object.keys(stats.by_category ?? {})) {
      options.add(key);
    }
    for (const incident of incidents) {
      options.add(incident.category);
    }
    return Array.from(options).sort((a, b) => a.localeCompare(b));
  }, [incidents, stats.by_category]);

  const visibleIncidents = useMemo(() => {
    const q = searchFilter.toLowerCase();

    return [...incidents]
      .filter((incident) => {
        if (selectedSeverities.length > 0 && !selectedSeverities.includes(incident.severity)) {
          return false;
        }

        if (q.length > 0 && !incident.summary.toLowerCase().includes(q)) {
          return false;
        }

        return true;
      })
      .sort((a, b) => Date.parse(b.ts) - Date.parse(a.ts));
  }, [incidents, searchFilter, selectedSeverities]);

  const hasMore = incidents.length >= listLimit && incidents.length > 0;

  const sidecarDown = (statsError && isSidecarUnavailable(statsError)) || (listError && isSidecarUnavailable(listError));
  const databaseDown = (statsError && isDatabaseUnavailable(statsError)) || (listError && isDatabaseUnavailable(listError));

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Incidents</h1>
          <p className="mt-1 text-sm text-slate-600">
            {formatNumber(visibleIncidents.length)} shown
            {lastUpdatedAt ? (
              <>
                {" · Updated "}
                <TimeAgo value={lastUpdatedAt} />
              </>
            ) : null}
          </p>
        </div>
        {(statsLoading || listLoading) && incidents.length === 0 ? <Spinner label="Loading incidents" /> : null}
      </header>

      {sidecarDown ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Incident data requires the dashboard sidecar API.
        </div>
      ) : null}

      {databaseDown ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Incident database is not available.
        </div>
      ) : null}

      {!sidecarDown && !databaseDown && (statsError || listError) ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Last refresh warning: {listError ?? statsError}
        </div>
      ) : null}

      <IncidentSummaryCards
        bySeverity={stats.by_severity}
        total={stats.total}
        activeSeverity={summaryActiveSeverity}
        hours={hours}
        onSelectSeverity={(severity) => {
          setParams((next) => {
            if (!severity) {
              next.delete("severity");
            } else {
              next.set("severity", severity);
            }
          });
        }}
      />

      <CategoryBreakdown
        byCategory={stats.by_category}
        activeCategory={categoryFilter}
        onSelectCategory={(category) => {
          setParams((next) => {
            if (!category) next.delete("category");
            else next.set("category", category);
          });
        }}
      />

      <section className="rounded-lg border border-slate-200 bg-white p-3">
        <div className="grid gap-3 md:grid-cols-5">
          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Severity
            <select
              multiple
              value={selectedSeverities}
              onChange={(event) => {
                const selected = Array.from(event.currentTarget.selectedOptions).map((option) => option.value);
                setParams((next) => {
                  if (selected.length === 0) next.delete("severity");
                  else next.set("severity", selected.join(","));
                });
              }}
              className="mt-1 h-28 w-full rounded border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              {SEVERITIES.map((severity) => (
                <option key={severity} value={severity}>
                  {severity}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Category
            <select
              value={categoryFilter ?? "all"}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value === "all") next.delete("category");
                  else next.set("category", value);
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm"
            >
              <option value="all">All</option>
              {categoryOptions.map((category) => (
                <option key={category} value={category}>
                  {category}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Status
            <select
              value={resolvedFilter === null ? "all" : resolvedFilter ? "resolved" : "unresolved"}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value === "all") next.delete("resolved");
                  else if (value === "resolved") next.set("resolved", "true");
                  else next.set("resolved", "false");
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm"
            >
              <option value="all">All</option>
              <option value="unresolved">Unresolved</option>
              <option value="resolved">Resolved</option>
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Time range
            <select
              value={String(hours)}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value === String(DEFAULT_HOURS)) next.delete("hours");
                  else next.set("hours", value);
                });
              }}
              className="mt-1 h-9 w-full rounded border border-slate-300 bg-white px-2 text-sm"
            >
              {HOURS_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option >= 24 ? `${option / 24}d` : `${option}h`}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Search
            <input
              value={searchFilter}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setParams((next) => {
                  if (value.trim().length === 0) next.delete("q");
                  else next.set("q", value);
                }, true);
              }}
              placeholder="Search summary..."
              className="mt-1 h-9 w-full rounded border border-slate-300 px-3 text-sm font-normal normal-case"
            />
          </label>
        </div>
      </section>

      <section className="space-y-3">
        {visibleIncidents.length === 0 && !listLoading ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-8 text-center text-sm text-emerald-800">
            ✓ No incidents in the selected time range.
          </div>
        ) : (
          visibleIncidents.map((incident) => (
            <IncidentCard
              key={incident.id}
              incident={incident}
              expanded={Boolean(expandedById[incident.id])}
              onToggle={() => {
                setExpandedById((current) => ({
                  ...current,
                  [incident.id]: !current[incident.id],
                }));
              }}
            />
          ))
        )}
      </section>

      {hasMore ? (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setListLimit((current) => current + PAGE_SIZE)}
            disabled={listLoading}
            className="rounded border border-slate-300 bg-white px-4 py-2 text-sm text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {listLoading ? "Loading..." : "Load more"}
          </button>
        </div>
      ) : null}
    </div>
  );
}
