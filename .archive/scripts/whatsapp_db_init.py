#!/usr/bin/env python3
"""Initialize the local WhatsApp SQLite DB used by T12+.

- Storage: SQLite (local file under data/whatsapp/whatsapp.db)
- Migrations: minimal schema_migrations table (idempotent init)

This is intentionally dependency-free: uses Python stdlib sqlite3.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "data" / "whatsapp" / "whatsapp.db"


SCHEMA_SQL = r"""
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
  id TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Contacts (DM counterpart or group participant identity)
CREATE TABLE IF NOT EXISTS contacts (
  contact_id TEXT PRIMARY KEY,           -- stable id (e.g., jid)
  display_name TEXT,
  push_name TEXT,
  phone_e164 TEXT,
  kind TEXT NOT NULL DEFAULT 'unknown',  -- unknown|person|group|business
  tags TEXT,                             -- JSON array (string) of tags
  notes TEXT,
  priority INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- Threads / chats
CREATE TABLE IF NOT EXISTS threads (
  thread_id TEXT PRIMARY KEY,            -- remoteJid
  is_group INTEGER NOT NULL DEFAULT 0,
  title TEXT,
  owner_contact_id TEXT,                 -- for groups, optional owner/admin
  tags TEXT,                             -- JSON array of tags
  notes TEXT,
  priority INTEGER NOT NULL DEFAULT 0,
  muted INTEGER NOT NULL DEFAULT 0,
  last_message_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  FOREIGN KEY(owner_contact_id) REFERENCES contacts(contact_id)
);

-- Messages (normalized from inbox.jsonl)
CREATE TABLE IF NOT EXISTS messages (
  message_id TEXT PRIMARY KEY,
  thread_id TEXT NOT NULL,
  sender_contact_id TEXT,
  direction TEXT NOT NULL CHECK(direction IN ('incoming','outgoing')),
  ts TEXT NOT NULL,                      -- ISO timestamp (UTC)
  text TEXT,
  raw_type TEXT,
  push_name TEXT,
  metadata TEXT,                         -- JSON blob (optional)
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  FOREIGN KEY(thread_id) REFERENCES threads(thread_id),
  FOREIGN KEY(sender_contact_id) REFERENCES contacts(contact_id)
);

-- Followups / needs-reply state
CREATE TABLE IF NOT EXISTS followups (
  followup_id INTEGER PRIMARY KEY AUTOINCREMENT,
  thread_id TEXT NOT NULL,
  message_id TEXT,
  state TEXT NOT NULL DEFAULT 'needs_reply', -- needs_reply|snoozed|done
  reason TEXT,
  suggested_reply TEXT,
  due_at TEXT,
  resolved_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  FOREIGN KEY(thread_id) REFERENCES threads(thread_id),
  FOREIGN KEY(message_id) REFERENCES messages(message_id)
);

-- Rolling per-thread summaries
CREATE TABLE IF NOT EXISTS thread_summaries (
  thread_id TEXT PRIMARY KEY,
  summary TEXT NOT NULL,
  key_facts TEXT,                        -- JSON array of strings
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  FOREIGN KEY(thread_id) REFERENCES threads(thread_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_thread_ts ON messages(thread_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_ts ON messages(ts);
CREATE INDEX IF NOT EXISTS idx_followups_state_due ON followups(state, due_at);
CREATE INDEX IF NOT EXISTS idx_threads_last_message_at ON threads(last_message_at);
"""


def _has_migration(conn: sqlite3.Connection, mid: str) -> bool:
  row = conn.execute("SELECT 1 FROM schema_migrations WHERE id=?", (mid,)).fetchone()
  return bool(row)


def init_db(db_path: Path) -> None:
  db_path.parent.mkdir(parents=True, exist_ok=True)
  conn = sqlite3.connect(str(db_path))
  try:
    conn.executescript(SCHEMA_SQL)
    conn.execute(
      "INSERT OR IGNORE INTO schema_migrations(id) VALUES (?)",
      ("001_init",),
    )

    # 002_privacy: add redaction markers to messages.
    if not _has_migration(conn, "002_privacy"):
      # SQLite doesn't support ADD COLUMN IF NOT EXISTS; tolerate duplicate errors.
      try:
        conn.execute("ALTER TABLE messages ADD COLUMN redacted INTEGER NOT NULL DEFAULT 0")
      except Exception:
        pass
      try:
        conn.execute("ALTER TABLE messages ADD COLUMN redaction_reason TEXT")
      except Exception:
        pass
      conn.execute("INSERT OR IGNORE INTO schema_migrations(id) VALUES (?)", ("002_privacy",))

    conn.commit()
  finally:
    conn.close()


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB_PATH))
  args = ap.parse_args()
  db_path = Path(args.db).expanduser().resolve()
  init_db(db_path)
  print(f"OK: initialized {db_path}")


if __name__ == "__main__":
  main()
