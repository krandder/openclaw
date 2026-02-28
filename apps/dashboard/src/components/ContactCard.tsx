import { useState } from "react";
import { Link } from "react-router";
import TimeAgo from "@/components/TimeAgo";
import { formatNumber } from "@/lib/format";
import type { CommsContact } from "@/types/comms";

interface ContactCardProps {
  contact: CommsContact;
}

function clean(value: string | null | undefined): string | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function displayName(contact: CommsContact): string {
  return clean(contact.contactName) ?? "Unknown User";
}

function displaySubtitle(contact: CommsContact): string {
  const role = clean(contact.role);
  const relation = clean(contact.relation);

  if (role && relation) {
    return `${role} · ${relation}`;
  }

  if (role) {
    return role;
  }

  if (relation) {
    return relation;
  }

  return "(not in directory)";
}

function usernameLabel(username: string | null | undefined): string {
  const normalized = clean(username);
  return normalized ? `@${normalized}` : "—";
}

export default function ContactCard({ contact }: ContactCardProps) {
  const [copied, setCopied] = useState(false);

  const allowlisted = Boolean(contact.onAllowlist);

  async function copyUserId(): Promise<void> {
    try {
      await navigator.clipboard.writeText(contact.userId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1_200);
    } catch {
      setCopied(false);
    }
  }

  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-base font-semibold text-slate-900">{displayName(contact)}</h3>
        <span
          className={[
            "rounded-full px-2 py-0.5 text-xs font-medium",
            allowlisted ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800",
          ].join(" ")}
        >
          {allowlisted ? "Allowlisted ✅" : "Not allowlisted ❌"}
        </span>
      </div>

      <p className="mt-1 text-sm text-slate-600">
        {usernameLabel(contact.username)} · {displaySubtitle(contact)}
      </p>

      <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-700">
        <span>ID:</span>
        <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-800">{contact.userId}</code>
        <button
          type="button"
          onClick={() => {
            void copyUserId();
          }}
          className="text-xs text-slate-500 hover:text-slate-900"
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </p>

      <p className="mt-2 flex flex-wrap items-center gap-1 text-sm text-slate-600">
        <span>Last active:</span>
        <TimeAgo value={contact.lastActivity} />
        <span>·</span>
        <span>{formatNumber(contact.sessionCount)} sessions</span>
      </p>

      {contact.pendingPairing ? (
        <p className="mt-2 text-sm text-amber-700">
          Pending pairing:
          <code className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs text-amber-900">{contact.pendingPairing.code}</code>
        </p>
      ) : null}

      <Link to="/sessions?agent=hermes" className="mt-3 inline-flex text-sm font-medium text-sky-700 hover:text-sky-900">
        View sessions →
      </Link>
    </article>
  );
}
