#!/usr/bin/env python3
"""Generate rolling per-thread summaries + key facts (T16).

This is v1 and intentionally dependency-free (stdlib only).

Behavior:
- For each thread (or a single thread_id), pull the last N messages.
- Create a compact, deterministic summary (heuristic).
- Extract simple key facts (URLs, emails, phone numbers, currency/amounts).
- Upsert into thread_summaries(thread_id, summary, key_facts, updated_at).

Later iterations can swap the summarizer with an LLM-backed engine while
keeping the same storage contract.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "data" / "whatsapp" / "whatsapp.db"

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
AMOUNT_RE = re.compile(r"(?:R\$|\$|€|£)\s?\d+(?:[\.,]\d{2})?|\b\d+(?:[\.,]\d{2})\b")


def utc_now_iso() -> str:
  return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Msg:
  ts: str
  direction: str
  sender: Optional[str]
  text: str


def connect(db_path: Path) -> sqlite3.Connection:
  conn = sqlite3.connect(str(db_path))
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys=ON")
  return conn


def fetch_threads(conn: sqlite3.Connection, only_thread_id: Optional[str] = None) -> list[sqlite3.Row]:
  if only_thread_id:
    rows = conn.execute(
      "SELECT thread_id, is_group, COALESCE(title, thread_id) AS title FROM threads WHERE thread_id=?",
      (only_thread_id,),
    ).fetchall()
    return list(rows)
  rows = conn.execute(
    "SELECT thread_id, is_group, COALESCE(title, thread_id) AS title FROM threads ORDER BY last_message_at DESC NULLS LAST"
  ).fetchall()
  return list(rows)


def fetch_last_messages(conn: sqlite3.Connection, thread_id: str, limit: int) -> list[Msg]:
  rows = conn.execute(
    """
    SELECT ts, direction, sender_contact_id, COALESCE(text,'') AS text
    FROM messages
    WHERE thread_id=?
    ORDER BY ts DESC
    LIMIT ?
    """,
    (thread_id, limit),
  ).fetchall()
  msgs = [Msg(r["ts"], r["direction"], r["sender_contact_id"], r["text"].strip()) for r in rows]
  msgs.reverse()  # chronological
  return msgs


def fetch_followup_state(conn: sqlite3.Connection, thread_id: str) -> tuple[int, Optional[str]]:
  row = conn.execute(
    """
    SELECT COUNT(*) AS n, MIN(state) AS any_state
    FROM followups
    WHERE thread_id=? AND state='needs_reply'
    """,
    (thread_id,),
  ).fetchone()
  if not row:
    return (0, None)
  return (int(row["n"]), row["any_state"])


def extract_key_facts(texts: Iterable[str], max_items: int = 12) -> list[str]:
  found: list[str] = []
  for t in texts:
    found.extend(URL_RE.findall(t))
    found.extend(EMAIL_RE.findall(t))
    found.extend([m.group(0) for m in PHONE_RE.finditer(t)])
    found.extend([m.group(0) for m in AMOUNT_RE.finditer(t)])

  # normalize
  norm = []
  for x in found:
    x = x.strip().rstrip(".,;:)]}")
    if x:
      norm.append(x)

  # stable order by frequency then first occurrence
  counts = Counter(norm)
  seen = set()
  ordered = []
  for x, _ in counts.most_common():
    if x not in seen:
      ordered.append(x)
      seen.add(x)
  return ordered[:max_items]


def summarize(thread_title: str, is_group: int, msgs: list[Msg], needs_reply_count: int) -> tuple[str, list[str]]:
  if not msgs:
    summary = f"{thread_title}: (no messages ingested yet)."
    return summary, []

  total = len(msgs)
  incoming = sum(1 for m in msgs if m.direction == "incoming")
  outgoing = total - incoming

  last = msgs[-1]
  last_preview = (last.text or "").replace("\n", " ").strip()
  if len(last_preview) > 160:
    last_preview = last_preview[:157] + "…"

  # participants (approx): sender ids seen in window
  senders = [m.sender for m in msgs if m.sender]
  top_senders = [s for s, _ in Counter(senders).most_common(3)]

  bullets = []
  bullets.append(f"Window: last {total} msgs ({incoming} in / {outgoing} out).")
  if is_group:
    if top_senders:
      bullets.append(f"Top senders: {', '.join(top_senders)}")
  else:
    if top_senders:
      bullets.append(f"Counterpart: {top_senders[0]}")

  if needs_reply_count:
    bullets.append(f"Followups: {needs_reply_count} message(s) currently marked needs_reply.")

  bullets.append(f"Last msg ({last.ts}, {last.direction}): {last_preview or '(non-text)'}")

  # detect open questions in recent incoming messages
  recent_in = [m for m in msgs[-10:] if m.direction == "incoming" and m.text]
  questions = [m.text for m in recent_in if "?" in m.text]
  if questions:
    q = questions[-1].replace("\n", " ")
    if len(q) > 140:
      q = q[:137] + "…"
    bullets.append(f"Recent question: {q}")

  header = f"Thread: {thread_title}"
  summary = header + "\n- " + "\n- ".join(bullets)

  key_facts = extract_key_facts([m.text for m in msgs if m.text])
  return summary, key_facts


def upsert_summary(conn: sqlite3.Connection, thread_id: str, summary: str, key_facts: list[str]) -> None:
  conn.execute(
    """
    INSERT INTO thread_summaries(thread_id, summary, key_facts, updated_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(thread_id) DO UPDATE SET
      summary=excluded.summary,
      key_facts=excluded.key_facts,
      updated_at=excluded.updated_at
    """,
    (thread_id, summary, json.dumps(key_facts, ensure_ascii=False), utc_now_iso()),
  )


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB_PATH))
  ap.add_argument("--thread-id", help="Summarize only this thread_id (remoteJid)")
  ap.add_argument("--limit", type=int, default=50, help="Number of last messages to summarize per thread")
  ap.add_argument("--max-threads", type=int, default=0, help="If >0, only summarize this many most-recent threads")
  ap.add_argument("--json", action="store_true", help="Print a JSON report of updated threads")
  args = ap.parse_args()

  db_path = Path(args.db).expanduser().resolve()
  if not db_path.exists():
    raise SystemExit(f"DB not found: {db_path} (run scripts/whatsapp_db_init.py and ingester first)")

  conn = connect(db_path)
  updated = []
  try:
    threads = fetch_threads(conn, args.thread_id)
    if args.max_threads and not args.thread_id:
      threads = threads[: args.max_threads]

    for tr in threads:
      tid = tr["thread_id"]
      msgs = fetch_last_messages(conn, tid, args.limit)
      needs_reply_count, _ = fetch_followup_state(conn, tid)
      summary, key_facts = summarize(tr["title"], int(tr["is_group"]), msgs, needs_reply_count)
      upsert_summary(conn, tid, summary, key_facts)
      updated.append({"thread_id": tid, "title": tr["title"], "n_msgs": len(msgs), "n_key_facts": len(key_facts)})

    conn.commit()
  finally:
    conn.close()

  if args.json:
    print(json.dumps({"updated": updated}, indent=2, ensure_ascii=False))
  else:
    print(f"OK: updated {len(updated)} thread_summaries")


if __name__ == "__main__":
  main()
