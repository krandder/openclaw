#!/usr/bin/env python3
"""T13 — Ingest pipeline: inbox.jsonl -> SQLite DB

Reads `data/whatsapp/inbox.jsonl` (JSONL entries produced by scripts/wa_personal.mjs)
and inserts normalized rows into the SQLite DB defined in scripts/whatsapp_db_init.py.

Goals (v1):
- Incremental ingest with checkpoint (byte offset)
- Dedupe by message_id (PRIMARY KEY in messages)
- Upsert threads + contacts minimally
- Update threads.last_message_at

This script is intentionally dependency-free (Python stdlib only).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from whatsapp_privacy import apply_storage_policy, load_privacy_policy

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INBOX = ROOT / "data" / "whatsapp" / "inbox.jsonl"
DEFAULT_DB = ROOT / "data" / "whatsapp" / "whatsapp.db"
DEFAULT_STATE = ROOT / "data" / "whatsapp" / "ingest_state.json"


@dataclass
class IngestResult:
  lines_read: int = 0
  messages_inserted: int = 0
  messages_ignored: int = 0
  threads_upserted: int = 0
  contacts_upserted: int = 0


def iso_now_utc() -> str:
  # Avoid importing datetime for speed? (not critical)
  from datetime import datetime, timezone

  return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def load_state(state_path: Path) -> dict[str, Any]:
  if not state_path.exists():
    return {"offset": 0, "updated_at": None}
  try:
    return json.loads(state_path.read_text())
  except Exception:
    # Corrupt state shouldn't kill ingest; start from 0 and overwrite.
    return {"offset": 0, "updated_at": None, "state_corrupt": True}


def save_state(state_path: Path, offset: int) -> None:
  state_path.parent.mkdir(parents=True, exist_ok=True)
  state_path.write_text(json.dumps({"offset": offset, "updated_at": iso_now_utc()}, indent=2) + "\n")


def connect_db(db_path: Path) -> sqlite3.Connection:
  conn = sqlite3.connect(str(db_path))
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys=ON")
  return conn


def upsert_contact(conn: sqlite3.Connection, contact_id: str | None, display_name: str | None, push_name: str | None) -> bool:
  if not contact_id:
    return False
  conn.execute(
    """
    INSERT INTO contacts(contact_id, display_name, push_name, kind, updated_at)
    VALUES (?, ?, ?, 'unknown', strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    ON CONFLICT(contact_id) DO UPDATE SET
      display_name=COALESCE(excluded.display_name, contacts.display_name),
      push_name=COALESCE(excluded.push_name, contacts.push_name),
      updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    """,
    (contact_id, display_name, push_name),
  )
  return True


def upsert_thread(conn: sqlite3.Connection, thread_id: str, is_group: bool, title: str | None) -> bool:
  conn.execute(
    """
    INSERT INTO threads(thread_id, is_group, title, updated_at)
    VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    ON CONFLICT(thread_id) DO UPDATE SET
      is_group=excluded.is_group,
      title=COALESCE(excluded.title, threads.title),
      updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    """,
    (thread_id, 1 if is_group else 0, title),
  )
  return True


def insert_message(conn: sqlite3.Connection, entry: dict[str, Any]) -> str:
  # Map inbox.jsonl fields -> DB columns
  message_id = entry.get("messageId")
  thread_id = entry.get("chatId")
  sender = entry.get("from")
  direction = entry.get("direction") or "incoming"
  ts = entry.get("ts")
  text = entry.get("text")
  raw_type = entry.get("rawType")
  push_name = entry.get("pushName")

  redacted = 1 if entry.get("redacted") else 0
  redaction_reason = entry.get("redaction_reason")

  if not message_id or not thread_id or not ts:
    raise ValueError("missing required fields (messageId/chatId/ts)")

  cur = conn.execute(
    """
    INSERT OR IGNORE INTO messages(
      message_id, thread_id, sender_contact_id, direction, ts, text, raw_type, push_name, metadata,
      redacted, redaction_reason
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
    (
      message_id,
      thread_id,
      sender,
      direction,
      ts,
      text,
      raw_type,
      push_name,
      json.dumps(entry, ensure_ascii=False),
      redacted,
      redaction_reason,
    ),
  )

  # sqlite3 rowcount for INSERT OR IGNORE is 1 when inserted, 0 when ignored.
  return "inserted" if cur.rowcount == 1 else "ignored"


def ingest(inbox_path: Path, db_path: Path, state_path: Path, *, max_lines: int | None) -> IngestResult:
  res = IngestResult()
  policy = load_privacy_policy()

  if not inbox_path.exists():
    raise FileNotFoundError(f"inbox not found: {inbox_path}")

  state = load_state(state_path)
  offset = int(state.get("offset") or 0)

  conn = connect_db(db_path)
  try:
    with inbox_path.open("rb") as f:
      f.seek(offset)
      while True:
        if max_lines is not None and res.lines_read >= max_lines:
          break
        line = f.readline()
        if not line:
          break
        new_offset = f.tell()

        res.lines_read += 1
        try:
          entry = json.loads(line.decode("utf-8"))

          action, entry2 = apply_storage_policy(entry, policy)
          if action == "drop":
            # We still advance the offset (we read the line), but we don't store it.
            offset = new_offset
            continue

          thread_id = entry2.get("chatId")
          is_group = bool(entry2.get("isGroup"))
          # title is unknown from our listener today; leave None.
          if thread_id:
            upsert_thread(conn, thread_id, is_group=is_group, title=None)
            res.threads_upserted += 1

          # Upsert sender contact. For DMs sender==thread_id; for groups sender is participant jid.
          if upsert_contact(conn, entry2.get("from"), display_name=None, push_name=entry2.get("pushName")):
            res.contacts_upserted += 1

          outcome = insert_message(conn, entry2)
          if outcome == "inserted":
            res.messages_inserted += 1
            # Update last_message_at when we actually inserted (avoid bumping on duplicates).
            conn.execute(
              "UPDATE threads SET last_message_at=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE thread_id=?",
              (entry.get("ts"), thread_id),
            )
          else:
            res.messages_ignored += 1

          offset = new_offset
        except Exception as e:
          # Don't advance checkpoint on parse/validation failures; fail fast to preserve data.
          raise RuntimeError(f"ingest failed at offset={offset} line={res.lines_read}: {e}") from e

    conn.commit()
  finally:
    conn.close()

  save_state(state_path, offset)
  return res


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--inbox", default=os.environ.get("WHATSAPP_INBOX_PATH") or str(DEFAULT_INBOX))
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB))
  ap.add_argument("--state", default=os.environ.get("WHATSAPP_INGEST_STATE") or str(DEFAULT_STATE))
  ap.add_argument("--max-lines", type=int, default=None, help="Process at most N new lines (for testing).")
  args = ap.parse_args()

  inbox = Path(args.inbox).expanduser().resolve()
  db = Path(args.db).expanduser().resolve()
  state = Path(args.state).expanduser().resolve()

  res = ingest(inbox, db, state, max_lines=args.max_lines)
  print(
    json.dumps(
      {
        "ok": True,
        "inbox": str(inbox),
        "db": str(db),
        "state": str(state),
        "lines_read": res.lines_read,
        "messages_inserted": res.messages_inserted,
        "messages_ignored": res.messages_ignored,
        "threads_upserted": res.threads_upserted,
        "contacts_upserted": res.contacts_upserted,
      },
      indent=2,
      ensure_ascii=False,
    )
  )


if __name__ == "__main__":
  main()
