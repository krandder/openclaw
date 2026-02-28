import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { getSession, type SessionMessage as SessionMessageModel } from "@/api/dashboard";
import AgentBadge from "@/components/AgentBadge";
import SessionMessage from "@/components/SessionMessage";
import SessionStats from "@/components/SessionStats";
import Spinner from "@/components/Spinner";
import { formatDate, formatNumber, toDate } from "@/lib/format";
import type { SessionStats as SessionStatsModel } from "@/types/session";

const PAGE_SIZE = 200;

function toErrorMessage(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return String(error);
}

function computeStats(messages: SessionMessageModel[], totalMessages: number): SessionStatsModel {
  let inputTokens = 0;
  let outputTokens = 0;
  let estimatedCost = 0;
  let minTs: number | null = null;
  let maxTs: number | null = null;

  for (const message of messages) {
    const usage = message.usage;
    if (usage) {
      inputTokens += usage.inputTokens;
      outputTokens += usage.outputTokens;
      estimatedCost += usage.cost;
    }

    const parsed = toDate(message.timestamp);
    if (!parsed) continue;
    const ts = parsed.getTime();
    if (minTs === null || ts < minTs) minTs = ts;
    if (maxTs === null || ts > maxTs) maxTs = ts;
  }

  const durationMs = minTs !== null && maxTs !== null && maxTs >= minTs ? maxTs - minTs : 0;

  return {
    totalMessages,
    inputTokens,
    outputTokens,
    estimatedCost,
    durationMs,
  };
}

function uniqueMessages(messages: SessionMessageModel[]): SessionMessageModel[] {
  const seen = new Set<string>();
  const output: SessionMessageModel[] = [];

  for (const message of messages) {
    const key = `${message.id}:${message.role}:${message.timestamp}`;
    if (seen.has(key)) continue;
    seen.add(key);
    output.push(message);
  }

  return output;
}

export default function SessionView() {
  const { agentId, sessionId } = useParams();

  const [startedAt, setStartedAt] = useState<string>("");
  const [messageCount, setMessageCount] = useState(0);
  const [messages, setMessages] = useState<SessionMessageModel[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<SessionStatsModel>({
    totalMessages: 0,
    inputTokens: 0,
    outputTokens: 0,
    estimatedCost: 0,
    durationMs: 0,
  });
  const [statsLoading, setStatsLoading] = useState(false);

  const [collapseTools, setCollapseTools] = useState(false);
  const [rawMode, setRawMode] = useState(false);

  const fetchInitial = useCallback(async () => {
    if (!agentId || !sessionId) {
      return;
    }

    setLoading(true);
    setError(null);
    setStartedAt("");
    setMessageCount(0);
    setMessages([]);

    try {
      const payload = await getSession(agentId, sessionId, { offset: 0, limit: PAGE_SIZE });
      setStartedAt(payload.startedAt);
      setMessageCount(payload.messageCount);
      setMessages(payload.messages);
    } catch (fetchError) {
      setError(toErrorMessage(fetchError));
    } finally {
      setLoading(false);
    }
  }, [agentId, sessionId]);

  useEffect(() => {
    void fetchInitial();
  }, [fetchInitial]);

  useEffect(() => {
    if (!agentId || !sessionId) {
      return;
    }

    const seedMessages = uniqueMessages(messages);
    setStats(computeStats(seedMessages, messageCount));

    if (messageCount === 0 || seedMessages.length >= messageCount) {
      setStatsLoading(false);
      return;
    }

    let cancelled = false;
    setStatsLoading(true);

    const hydrateStats = async () => {
      let allMessages = [...seedMessages];
      let offset = seedMessages.length;

      while (offset < messageCount) {
        const payload = await getSession(agentId, sessionId, { offset, limit: 500 });
        if (cancelled) return;

        if (payload.messages.length === 0) {
          break;
        }

        allMessages = uniqueMessages([...allMessages, ...payload.messages]);
        offset += payload.messages.length;
      }

      if (cancelled) return;
      setStats(computeStats(allMessages, messageCount));
      setStatsLoading(false);
    };

    void hydrateStats().catch(() => {
      if (!cancelled) {
        setStatsLoading(false);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [agentId, messageCount, messages, sessionId]);

  const loadMore = useCallback(async () => {
    if (!agentId || !sessionId) return;
    if (loadingMore) return;
    if (messages.length >= messageCount) return;

    setLoadingMore(true);
    setError(null);

    try {
      const payload = await getSession(agentId, sessionId, {
        offset: messages.length,
        limit: PAGE_SIZE,
      });

      setMessageCount(payload.messageCount);
      setStartedAt((current) => current || payload.startedAt);
      setMessages((current) => uniqueMessages([...current, ...payload.messages]));
    } catch (fetchError) {
      setError(toErrorMessage(fetchError));
    } finally {
      setLoadingMore(false);
    }
  }, [agentId, loadingMore, messageCount, messages.length, sessionId]);

  const visibleMessages = useMemo(
    () => (collapseTools ? messages.filter((message) => message.role !== "tool") : messages),
    [collapseTools, messages],
  );

  const hasMore = messages.length < messageCount;
  const startedLabel = startedAt ? formatDate(startedAt) : "Unknown";

  if (!agentId || !sessionId) {
    return <p className="text-sm text-rose-700">Missing agent or session ID in route.</p>;
  }

  if (loading) {
    return <Spinner label={`Loading session ${sessionId}`} />;
  }

  if (error && messages.length === 0) {
    const lower = error.toLowerCase();
    const isNotFound = lower.includes("not found");
    const sidecarDown = lower.includes("failed to fetch") || lower.includes("network");

    return (
      <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-6">
        <h1 className="text-xl font-semibold text-slate-900">{isNotFound ? "Session not found" : "Failed to load session"}</h1>
        <p className="text-sm text-slate-600">
          {isNotFound
            ? "Session not found. It may have been deleted or the session ID is incorrect."
            : sidecarDown
              ? "Cannot reach the dashboard sidecar API."
              : error}
        </p>
        <Link to="/sessions" className="inline-flex rounded border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
          Back to Sessions
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Link to="/sessions" className="inline-flex text-sm text-blue-700 hover:text-blue-900 hover:underline">
        ← Back to Sessions
      </Link>

      <section className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="font-mono text-lg font-semibold text-slate-900">Session {sessionId}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-slate-600">
              <AgentBadge agent={agentId} />
              <span>Started: {startedLabel}</span>
              <span>Messages: {formatNumber(messageCount)}</span>
            </div>
          </div>

          <button
            type="button"
            className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
            onClick={() => {
              void navigator.clipboard?.writeText(sessionId);
            }}
          >
            Copy ID
          </button>
        </div>
      </section>

      <SessionStats stats={stats} />
      {statsLoading ? <p className="text-xs text-slate-500">Computing full session totals...</p> : null}

      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
          <h2 className="text-lg font-semibold text-slate-900">Conversation</h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setCollapseTools((current) => !current)}
              className={`rounded border px-2 py-1 text-xs ${
                collapseTools
                  ? "border-blue-300 bg-blue-100 text-blue-800"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              Collapse tools
            </button>
            <button
              type="button"
              onClick={() => setRawMode((current) => !current)}
              className={`rounded border px-2 py-1 text-xs ${
                rawMode
                  ? "border-violet-300 bg-violet-100 text-violet-800"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              Raw
            </button>
          </div>
        </header>

        <div className="space-y-3 px-4 py-3">
          {error ? (
            <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-800">Last refresh warning: {error}</div>
          ) : null}

          {visibleMessages.length === 0 ? (
            <p className="text-sm text-slate-600">No messages to display.</p>
          ) : (
            visibleMessages.map((message, index) => (
              <SessionMessage key={`${message.id}-${index}`} message={message} raw={rawMode} />
            ))
          )}
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
          <p>
            Showing {formatNumber(messages.length)} of {formatNumber(messageCount)} messages
          </p>

          {hasMore ? (
            <button
              type="button"
              onClick={() => {
                void loadMore();
              }}
              disabled={loadingMore}
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingMore ? "Loading..." : "Load more"}
            </button>
          ) : null}
        </footer>
      </section>
    </div>
  );
}
