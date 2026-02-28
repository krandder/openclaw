import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import type { CommsData } from "@/api/dashboard";
import { getComms } from "@/api/dashboard";
import AllowlistTable from "@/components/AllowlistTable";
import ContactCard from "@/components/ContactCard";
import GroupCard from "@/components/GroupCard";
import PendingPairings from "@/components/PendingPairings";
import Spinner from "@/components/Spinner";
import { usePolling } from "@/hooks/usePolling";
import { formatTimeAgo, toDate } from "@/lib/format";
import type { AllowlistRow, CommsTab, CommsTabOption } from "@/types/comms";

const TAB_OPTIONS: CommsTabOption[] = [
  { key: "direct", label: "Direct Messages" },
  { key: "groups", label: "Groups" },
  { key: "allowlist", label: "Allowlist" },
  { key: "pairings", label: "Pairings" },
];

function isCommsTab(value: string | null): value is CommsTab {
  return value === "direct" || value === "groups" || value === "allowlist" || value === "pairings";
}

function displayName(contactName: string): string {
  const trimmed = contactName.trim();
  return trimmed.length > 0 ? trimmed : "Unknown User";
}

function toActivityTimestamp(value: string | null): number | null {
  const parsed = toDate(value);
  return parsed ? parsed.getTime() : null;
}

function sortContacts(a: CommsData["dms"][number], b: CommsData["dms"][number]): number {
  const aTs = toActivityTimestamp(a.lastActivity);
  const bTs = toActivityTimestamp(b.lastActivity);

  const aActive = aTs !== null;
  const bActive = bTs !== null;

  if (aActive !== bActive) {
    return aActive ? -1 : 1;
  }

  if (aTs !== null && bTs !== null && aTs !== bTs) {
    return bTs - aTs;
  }

  return displayName(a.contactName).localeCompare(displayName(b.contactName), "en", { sensitivity: "base" });
}

function normalizeCommsData(data: CommsData): CommsData {
  return {
    ok: Boolean(data.ok),
    dms: Array.isArray(data.dms) ? data.dms : [],
    groups: Array.isArray(data.groups) ? data.groups : [],
    allowlist: Array.isArray(data.allowlist) ? data.allowlist : [],
    pendingPairings: Array.isArray(data.pendingPairings) ? data.pendingPairings : [],
  };
}

export default function Comms() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [comms, setComms] = useState<CommsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);

  const tabParam = searchParams.get("tab");
  const activeTab: CommsTab = isCommsTab(tabParam) ? tabParam : "direct";

  useEffect(() => {
    if (tabParam === null || isCommsTab(tabParam)) {
      return;
    }

    const next = new URLSearchParams(searchParams);
    next.delete("tab");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams, tabParam]);

  const fetchComms = useCallback(async () => {
    try {
      const data = await getComms();
      setComms(normalizeCommsData(data));
      setError(null);
      setLastSuccessAt(Date.now());
    } catch (fetchError) {
      if (fetchError instanceof Error) {
        setError(fetchError.message);
      } else {
        setError(String(fetchError));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  usePolling(fetchComms, 30_000, true);

  const contacts = useMemo(() => {
    const rows = comms?.dms ?? [];
    return [...rows].sort(sortContacts);
  }, [comms]);

  const groups = comms?.groups ?? [];
  const pendingPairings = comms?.pendingPairings ?? [];

  const allowlistRows = useMemo<AllowlistRow[]>(() => {
    const contactsById = new Map((comms?.dms ?? []).map((contact) => [contact.userId, contact]));

    return (comms?.allowlist ?? []).map((id) => {
      const contact = contactsById.get(id);
      const hasSessionActivity = Boolean(contact && (contact.sessionCount > 0 || toActivityTimestamp(contact.lastActivity) !== null));

      return {
        id,
        name: contact ? displayName(contact.contactName) : "Unknown User",
        username: contact?.username ?? null,
        status: hasSessionActivity ? "Active" : "Inactive",
      };
    });
  }, [comms]);

  const setActiveTab = (tab: CommsTab) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "direct") {
      next.delete("tab");
    } else {
      next.set("tab", tab);
    }
    setSearchParams(next);
  };

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Communications</h1>
          <p className="mt-1 text-sm text-slate-600">Telegram chats, allowlist entries, and pairing requests.</p>
        </div>
        <p className="text-sm text-slate-500">{lastSuccessAt ? `Updated ${formatTimeAgo(lastSuccessAt)}` : "Updated never"}</p>
      </header>

      {error ? (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p>Communications data requires the dashboard sidecar API.</p>
          <p className="mt-1 text-xs text-amber-700">Last refresh warning: {error}</p>
        </div>
      ) : null}

      <section className="rounded-lg border border-slate-200 bg-slate-50 p-3">
        <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
          {TAB_OPTIONS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={[
                "rounded-md px-3 py-1.5 text-sm font-medium transition",
                activeTab === tab.key ? "bg-slate-900 text-white" : "bg-white text-slate-700 hover:bg-slate-100",
              ].join(" ")}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="mt-4">
          {loading && !comms ? <Spinner label="Loading communications..." /> : null}

          {!loading && activeTab === "direct" ? (
            contacts.length > 0 ? (
              <div className="space-y-3">
                {contacts.map((contact) => (
                  <ContactCard key={contact.userId} contact={contact} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-600">No direct message conversations found.</p>
            )
          ) : null}

          {!loading && activeTab === "groups" ? (
            groups.length > 0 ? (
              <div className="space-y-3">
                {groups.map((group) => (
                  <GroupCard key={group.groupId} group={group} />
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-600">No group chats found.</p>
            )
          ) : null}

          {!loading && activeTab === "allowlist" ? <AllowlistTable rows={allowlistRows} /> : null}

          {!loading && activeTab === "pairings" ? <PendingPairings requests={pendingPairings} /> : null}
        </div>
      </section>
    </div>
  );
}
