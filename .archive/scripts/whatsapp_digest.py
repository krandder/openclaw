#!/usr/bin/env python3
"""Generate a WhatsApp followups digest from data/whatsapp/whatsapp.db.

Outputs plain text suitable for Telegram.

Usage:
  python3 scripts/whatsapp_digest.py --max 12
  python3 scripts/whatsapp_digest.py --include-suggested-replies
"""

import argparse
import os
import sqlite3
from datetime import datetime, timezone

from whatsapp_privacy import load_privacy_policy

DEFAULT_DB = os.path.join("data", "whatsapp", "whatsapp.db")


def utc_now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def q(conn, sql, params=()):
    conn.row_factory = sqlite3.Row
    cur = conn.execute(sql, params)
    return cur.fetchall()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--max", type=int, default=10)
    ap.add_argument("--include-suggested-replies", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print(f"ERROR: db not found: {args.db}")
        return 2

    conn = sqlite3.connect(args.db)

    policy = load_privacy_policy()

    # Schema (from T15/T16): followups + messages + contacts + threads + thread_summaries
    followups = q(
        conn,
        """
        SELECT
          f.followup_id,
          f.thread_id,
          f.message_id,
          f.state,
          f.reason,
          f.created_at,
          f.updated_at,
          m.ts AS msg_ts,
          m.text AS msg_text,
          t.title AS thread_title,
          t.is_group,
          COALESCE(c.display_name, c.push_name, c.phone_e164, 'Unknown') AS contact_name,
          c.phone_e164 AS contact_phone,
          s.summary AS thread_summary
        FROM followups f
        LEFT JOIN messages m ON m.message_id = f.message_id
        LEFT JOIN threads t ON t.thread_id = f.thread_id
        LEFT JOIN contacts c ON c.contact_id = COALESCE(m.sender_contact_id, t.owner_contact_id)
        LEFT JOIN thread_summaries s ON s.thread_id = f.thread_id
        WHERE f.state IN ('open','needs_reply')
        ORDER BY COALESCE(m.ts, f.created_at) DESC
        LIMIT ?
        """,
        (args.max,),
    )

    total_open = q(
        conn,
        "SELECT COUNT(*) AS n FROM followups WHERE state IN ('open','needs_reply')",
    )[0]["n"]

    header = f"WhatsApp digest — {utc_now_iso()}\nOpen followups: {total_open}"

    if total_open == 0:
        print(header + "\n\nNo pending WhatsApp followups right now.")
        return 0

    lines = [header, "", "Top pending:"]

    shown = 0
    for r in followups:
        # Hard privacy rule: do not surface deny-listed threads in digests.
        if r["thread_id"] in policy.deny_threads:
            continue

        shown += 1
        who = r["contact_name"]
        where = r["thread_title"] or ("Group" if r["is_group"] else "DM")
        reason = r["reason"] or r["state"] or "needs_reply"

        summary = (r["thread_summary"] or "").strip()
        if r["thread_id"] in policy.redact_threads:
            summary = ""

        if summary:
            summary = summary.replace("\n", " ")
            if len(summary) > 240:
                summary = summary[:237] + "..."

        lines.append(f"{shown}. {who} — {where} — {reason}")
        if summary:
            lines.append(f"   Summary: {summary}")

        if args.include_suggested_replies:
            # Heuristic placeholder: keep deterministic, no LLM call here.
            # (We’ll upgrade to model-backed suggestions later.)
            lines.append("   Suggested reply: (todo)" )

    lines.append("\nNext: reply in WhatsApp, then run followups apply to auto-resolve.")

    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
