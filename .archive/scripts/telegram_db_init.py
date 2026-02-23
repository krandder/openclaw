#!/usr/bin/env python3
"""Initialize SQLite schema for Telegram inbox intelligence.

This mirrors the WhatsApp pipeline structure (contacts/threads/messages/followups/summaries)
so we can reuse reporting and dashboard patterns.

DB path default: data/telegram/telegram.db
"""

from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

SCHEMA = r"""
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL DEFAULT 'telegram',
  tg_user_id INTEGER,
  username TEXT,
  first_name TEXT,
  last_name TEXT,
  display_name TEXT,
  is_bot INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, tg_user_id)
);

CREATE TABLE IF NOT EXISTS threads (
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL DEFAULT 'telegram',
  tg_chat_id INTEGER NOT NULL,
  chat_type TEXT,
  title TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, tg_chat_id)
);

CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL DEFAULT 'telegram',
  tg_chat_id INTEGER NOT NULL,
  tg_message_id INTEGER NOT NULL,
  sender_user_id INTEGER,
  from_me INTEGER NOT NULL DEFAULT 0,
  ts TEXT NOT NULL,
  text TEXT,
  raw_json TEXT,
  reply_to_message_id INTEGER,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, tg_chat_id, tg_message_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_chat_ts ON messages(tg_chat_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_sender ON messages(sender_user_id);

CREATE TABLE IF NOT EXISTS followups (
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL DEFAULT 'telegram',
  tg_chat_id INTEGER NOT NULL,
  last_inbound_ts TEXT,
  last_outbound_ts TEXT,
  needs_reply INTEGER NOT NULL DEFAULT 0,
  reason TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, tg_chat_id)
);

CREATE INDEX IF NOT EXISTS idx_followups_needs ON followups(needs_reply, updated_at);

CREATE TABLE IF NOT EXISTS thread_summaries (
  id INTEGER PRIMARY KEY,
  platform TEXT NOT NULL DEFAULT 'telegram',
  tg_chat_id INTEGER NOT NULL,
  summary TEXT,
  key_facts_json TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(platform, tg_chat_id)
);

"""


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=os.environ.get('TELEGRAM_DB_PATH', 'data/telegram/telegram.db'))
    args = ap.parse_args()
    db_path = Path(args.db)
    init_db(db_path)
    print(f"OK telegram db initialized: {db_path}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
