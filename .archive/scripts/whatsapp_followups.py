#!/usr/bin/env python3
"""T15 — Follow-up detection (needs-reply classifier v1)

Heuristic follow-up detector for the local WhatsApp SQLite DB.

Core idea:
- A thread needs a reply when there are incoming messages *after* the last
  outgoing message from Kas (direction='outgoing').
- For DMs: default to needs-reply.
- For groups: only create needs-reply when the thread is explicitly opted-in
  OR message appears to mention Kas / ask a direct question.

This script is dependency-free (Python stdlib only).

Usage:
  # Apply detector (create/update followups)
  ./scripts/whatsapp_followups.py apply

  # Show open followups
  ./scripts/whatsapp_followups.py list --state needs_reply --limit 50

  # Mark a followup done
  ./scripts/whatsapp_followups.py resolve --followup-id 123

Env:
  WHATSAPP_DB_PATH=/path/to/whatsapp.db
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "whatsapp" / "whatsapp.db"


@dataclass
class ApplyResult:
  threads_scanned: int = 0
  followups_created: int = 0
  followups_resolved: int = 0
  followups_unchanged: int = 0


def connect_db(db_path: Path) -> sqlite3.Connection:
  conn = sqlite3.connect(str(db_path))
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys=ON")
  return conn


def parse_tags(tags_json: str | None) -> list[str]:
  if not tags_json:
    return []
  try:
    v = json.loads(tags_json)
    return [str(x) for x in v] if isinstance(v, list) else []
  except Exception:
    return []


def row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
  return {k: r[k] for k in r.keys()}


MENTION_TOKENS_DEFAULT = [
  "kas",
  "kelvin",
  "@kas",
  "@kelvin",
]

GROUP_KEYWORDS_DEFAULT = [
  "?",  # weak signal but useful alongside mention/opt-in
  "preciso",
  "pode",
  "consegue",
  "quando",
  "call",
  "meeting",
]


def is_group_opted_in(thread_tags: list[str], thread_priority: int) -> bool:
  # explicit tags win
  opted_tags = {"followup", "watch", "vip", "important"}
  if any(t.lower() in opted_tags for t in thread_tags):
    return True
  # priority > 0 means user cared enough to bump it
  return thread_priority > 0


def looks_like_direct_group_ping(text: str | None, *, mention_tokens: list[str], keywords: list[str]) -> bool:
  if not text:
    return False
  lt = text.lower()
  mention = any(tok in lt for tok in mention_tokens)
  keyword = any(kw in lt for kw in keywords)
  # group followup should be relatively conservative:
  # - mention alone is enough
  # - keyword alone is not enough
  # - mention+keyword is strong
  return bool(mention) or (mention and keyword)


def get_last_outgoing_ts(conn: sqlite3.Connection, thread_id: str) -> str | None:
  cur = conn.execute(
    "SELECT ts FROM messages WHERE thread_id=? AND direction='outgoing' ORDER BY ts DESC LIMIT 1",
    (thread_id,),
  )
  row = cur.fetchone()
  return row["ts"] if row else None


def get_last_incoming_after(conn: sqlite3.Connection, thread_id: str, after_ts: str | None) -> sqlite3.Row | None:
  if after_ts:
    cur = conn.execute(
      """
      SELECT * FROM messages
      WHERE thread_id=? AND direction='incoming' AND ts>?
      ORDER BY ts DESC
      LIMIT 1
      """,
      (thread_id, after_ts),
    )
  else:
    cur = conn.execute(
      """
      SELECT * FROM messages
      WHERE thread_id=? AND direction='incoming'
      ORDER BY ts DESC
      LIMIT 1
      """,
      (thread_id,),
    )
  return cur.fetchone()


def get_open_followup(conn: sqlite3.Connection, thread_id: str) -> sqlite3.Row | None:
  cur = conn.execute(
    """
    SELECT * FROM followups
    WHERE thread_id=? AND state IN ('needs_reply','snoozed')
    ORDER BY created_at DESC
    LIMIT 1
    """,
    (thread_id,),
  )
  return cur.fetchone()


def create_followup(conn: sqlite3.Connection, *, thread_id: str, message_id: str | None, reason: str, suggested_reply: str | None) -> None:
  conn.execute(
    """
    INSERT INTO followups(thread_id, message_id, state, reason, suggested_reply, due_at, created_at, updated_at)
    VALUES (?, ?, 'needs_reply', ?, ?, NULL, strftime('%Y-%m-%dT%H:%M:%fZ','now'), strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    """,
    (thread_id, message_id, reason, suggested_reply),
  )


def resolve_followup(conn: sqlite3.Connection, followup_id: int) -> None:
  conn.execute(
    """
    UPDATE followups
    SET state='done', resolved_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'), updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    WHERE followup_id=?
    """,
    (followup_id,),
  )


def apply_detector(
  conn: sqlite3.Connection,
  *,
  mention_tokens: list[str],
  group_keywords: list[str],
  limit_threads: int | None,
) -> ApplyResult:
  res = ApplyResult()

  sql = "SELECT thread_id, is_group, COALESCE(tags,'') AS tags, COALESCE(priority,0) AS priority FROM threads ORDER BY COALESCE(last_message_at,'') DESC"
  if limit_threads is not None:
    sql += f" LIMIT {int(limit_threads)}"

  for thr in conn.execute(sql):
    res.threads_scanned += 1
    thread_id = thr["thread_id"]

    # Ignore WhatsApp system/broadcast pseudo-threads.
    if thread_id in {"status@broadcast"}:
      res.followups_unchanged += 1
      continue

    is_group = bool(thr["is_group"])
    tags = parse_tags(thr["tags"])
    priority = int(thr["priority"] or 0)

    last_out_ts = get_last_outgoing_ts(conn, thread_id)
    last_in = get_last_incoming_after(conn, thread_id, last_out_ts)

    open_fu = get_open_followup(conn, thread_id)

    # If there is an open followup but Kas has replied after it, resolve it.
    if open_fu is not None:
      fu_msg_id = open_fu["message_id"]
      if fu_msg_id:
        cur = conn.execute("SELECT ts FROM messages WHERE message_id=?", (fu_msg_id,))
        fu_msg = cur.fetchone()
        fu_ts = fu_msg["ts"] if fu_msg else None
      else:
        fu_ts = None

      # If there is an outgoing message after fu_ts, resolve.
      if fu_ts:
        cur = conn.execute(
          "SELECT 1 FROM messages WHERE thread_id=? AND direction='outgoing' AND ts>? LIMIT 1",
          (thread_id, fu_ts),
        )
        if cur.fetchone() is not None:
          resolve_followup(conn, int(open_fu["followup_id"]))
          res.followups_resolved += 1
          open_fu = None
      else:
        # If followup isn't anchored, consider it resolved when any outgoing exists after its creation time.
        cur = conn.execute(
          "SELECT 1 FROM messages WHERE thread_id=? AND direction='outgoing' AND ts>? LIMIT 1",
          (thread_id, open_fu["created_at"]),
        )
        if cur.fetchone() is not None:
          resolve_followup(conn, int(open_fu["followup_id"]))
          res.followups_resolved += 1
          open_fu = None

    if last_in is None:
      # No incoming that needs action.
      res.followups_unchanged += 1
      continue

    # Decide if this incoming warrants a followup.
    if not is_group:
      reason = "dm_incoming_after_last_outgoing"
      should_create = True
    else:
      opted = is_group_opted_in(tags, priority)
      ping = looks_like_direct_group_ping(last_in["text"], mention_tokens=mention_tokens, keywords=group_keywords)
      should_create = bool(opted or ping)
      reason = "group_opted_in" if opted else ("group_direct_ping" if ping else "group_not_opted_in")

    if not should_create:
      res.followups_unchanged += 1
      continue

    if open_fu is not None:
      # Already tracking a pending followup for this thread.
      res.followups_unchanged += 1
      continue

    create_followup(
      conn,
      thread_id=thread_id,
      message_id=last_in["message_id"],
      reason=reason,
      suggested_reply=None,
    )
    res.followups_created += 1

  return res


def list_followups(conn: sqlite3.Connection, *, state: str | None, limit: int) -> list[dict[str, Any]]:
  sql = "SELECT * FROM followups"
  params: list[Any] = []
  if state:
    sql += " WHERE state=?"
    params.append(state)
  sql += " ORDER BY COALESCE(due_at,''), created_at DESC LIMIT ?"
  params.append(limit)
  cur = conn.execute(sql, params)
  return [row_to_dict(r) for r in cur.fetchall()]


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB))

  sub = ap.add_subparsers(dest="cmd", required=True)

  ap_apply = sub.add_parser("apply")
  ap_apply.add_argument("--limit-threads", type=int, default=None)
  ap_apply.add_argument("--mention", action="append", default=[], help="mention token (repeatable); default includes kas/kelvin")
  ap_apply.add_argument("--keyword", action="append", default=[], help="group keyword (repeatable)")

  ap_list = sub.add_parser("list")
  ap_list.add_argument("--state", default=None, choices=["needs_reply", "snoozed", "done", None])
  ap_list.add_argument("--limit", type=int, default=50)

  ap_resolve = sub.add_parser("resolve")
  ap_resolve.add_argument("--followup-id", type=int, required=True)

  args = ap.parse_args()
  db = Path(args.db).expanduser().resolve()

  conn = connect_db(db)
  try:
    if args.cmd == "apply":
      mention_tokens = MENTION_TOKENS_DEFAULT + [m.lower() for m in args.mention]
      keywords = GROUP_KEYWORDS_DEFAULT + [k.lower() for k in args.keyword]
      res = apply_detector(conn, mention_tokens=mention_tokens, group_keywords=keywords, limit_threads=args.limit_threads)
      conn.commit()
      print(json.dumps(res.__dict__, ensure_ascii=False, indent=2))
    elif args.cmd == "list":
      items = list_followups(conn, state=args.state, limit=args.limit)
      print(json.dumps(items, ensure_ascii=False, indent=2))
    elif args.cmd == "resolve":
      resolve_followup(conn, args.followup_id)
      conn.commit()
      print("OK")
  finally:
    conn.close()


if __name__ == "__main__":
  main()
