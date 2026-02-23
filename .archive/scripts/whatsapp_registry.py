#!/usr/bin/env python3
"""T14 — Contact & thread registry (CRM layer)

This provides a small, dependency-free CLI for editing and querying the WhatsApp
SQLite DB registry fields introduced in T12:
- contacts: tags/notes/priority/display_name/phone_e164/kind
- threads:  tags/notes/priority/title/muted/is_group/owner_contact_id

It intentionally avoids interactive UIs and external deps.

Examples:
  # List most recent threads
  ./scripts/whatsapp_registry.py threads list --limit 20

  # Set tags + priority on a thread
  ./scripts/whatsapp_registry.py threads set --thread-id "12345@s.whatsapp.net" \
    --tags client,investor --priority 5 --notes "High priority" 

  # Set contact info
  ./scripts/whatsapp_registry.py contacts set --contact-id "5511999999999@s.whatsapp.net" \
    --display-name "Alice" --phone-e164 +5511999999999 --tags friend \
    --notes "Met at XYZ" --priority 3

  # Search by tag substring
  ./scripts/whatsapp_registry.py threads list --tag investor
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "whatsapp" / "whatsapp.db"


def connect_db(db_path: Path) -> sqlite3.Connection:
  conn = sqlite3.connect(str(db_path))
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys=ON")
  return conn


def parse_tags_csv(s: str | None) -> list[str] | None:
  if s is None:
    return None
  s = s.strip()
  if not s:
    return []
  # allow comma-separated tags; strip whitespace
  return [t.strip() for t in s.split(",") if t.strip()]


def json_dumps(v: Any) -> str:
  return json.dumps(v, ensure_ascii=False)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
  return {k: row[k] for k in row.keys()}


def contacts_list(conn: sqlite3.Connection, *, limit: int, tag: str | None, q: str | None) -> list[dict[str, Any]]:
  sql = "SELECT * FROM contacts"
  where = []
  params: list[Any] = []
  if tag:
    where.append("COALESCE(tags,'') LIKE ?")
    params.append(f"%{tag}%")
  if q:
    where.append("(COALESCE(display_name,'') LIKE ? OR COALESCE(push_name,'') LIKE ? OR contact_id LIKE ? OR COALESCE(phone_e164,'') LIKE ?)")
    params.extend([f"%{q}%"] * 4)
  if where:
    sql += " WHERE " + " AND ".join(where)
  sql += " ORDER BY priority DESC, updated_at DESC LIMIT ?"
  params.append(limit)
  cur = conn.execute(sql, params)
  return [row_to_dict(r) for r in cur.fetchall()]


def threads_list(conn: sqlite3.Connection, *, limit: int, tag: str | None, q: str | None) -> list[dict[str, Any]]:
  sql = "SELECT * FROM threads"
  where = []
  params: list[Any] = []
  if tag:
    where.append("COALESCE(tags,'') LIKE ?")
    params.append(f"%{tag}%")
  if q:
    where.append("(COALESCE(title,'') LIKE ? OR thread_id LIKE ? OR COALESCE(notes,'') LIKE ?)")
    params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
  if where:
    sql += " WHERE " + " AND ".join(where)
  sql += " ORDER BY priority DESC, COALESCE(last_message_at,'') DESC, updated_at DESC LIMIT ?"
  params.append(limit)
  cur = conn.execute(sql, params)
  return [row_to_dict(r) for r in cur.fetchall()]


def contacts_set(
  conn: sqlite3.Connection,
  *,
  contact_id: str,
  display_name: str | None,
  push_name: str | None,
  phone_e164: str | None,
  kind: str | None,
  tags: list[str] | None,
  notes: str | None,
  priority: int | None,
) -> None:
  # upsert with COALESCE to avoid overwriting with NULL unless explicitly provided
  conn.execute(
    """
    INSERT INTO contacts(contact_id, display_name, push_name, phone_e164, kind, tags, notes, priority, updated_at)
    VALUES (?, ?, ?, ?, COALESCE(?, 'unknown'), ?, ?, COALESCE(?, 0), strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    ON CONFLICT(contact_id) DO UPDATE SET
      display_name=COALESCE(excluded.display_name, contacts.display_name),
      push_name=COALESCE(excluded.push_name, contacts.push_name),
      phone_e164=COALESCE(excluded.phone_e164, contacts.phone_e164),
      kind=COALESCE(excluded.kind, contacts.kind),
      tags=COALESCE(excluded.tags, contacts.tags),
      notes=COALESCE(excluded.notes, contacts.notes),
      priority=COALESCE(excluded.priority, contacts.priority),
      updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    """,
    (
      contact_id,
      display_name,
      push_name,
      phone_e164,
      kind,
      None if tags is None else json_dumps(tags),
      notes,
      priority,
    ),
  )


def threads_set(
  conn: sqlite3.Connection,
  *,
  thread_id: str,
  title: str | None,
  owner_contact_id: str | None,
  tags: list[str] | None,
  notes: str | None,
  priority: int | None,
  muted: int | None,
) -> None:
  conn.execute(
    """
    INSERT INTO threads(thread_id, title, owner_contact_id, tags, notes, priority, muted, updated_at)
    VALUES (?, ?, ?, ?, ?, COALESCE(?, 0), COALESCE(?, 0), strftime('%Y-%m-%dT%H:%M:%fZ','now'))
    ON CONFLICT(thread_id) DO UPDATE SET
      title=COALESCE(excluded.title, threads.title),
      owner_contact_id=COALESCE(excluded.owner_contact_id, threads.owner_contact_id),
      tags=COALESCE(excluded.tags, threads.tags),
      notes=COALESCE(excluded.notes, threads.notes),
      priority=COALESCE(excluded.priority, threads.priority),
      muted=COALESCE(excluded.muted, threads.muted),
      updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    """,
    (
      thread_id,
      title,
      owner_contact_id,
      None if tags is None else json_dumps(tags),
      notes,
      priority,
      muted,
    ),
  )


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB))

  sub = ap.add_subparsers(dest="entity", required=True)

  # contacts
  ap_c = sub.add_parser("contacts")
  sub_c = ap_c.add_subparsers(dest="action", required=True)

  ap_c_list = sub_c.add_parser("list")
  ap_c_list.add_argument("--limit", type=int, default=50)
  ap_c_list.add_argument("--tag", default=None)
  ap_c_list.add_argument("--q", default=None)

  ap_c_set = sub_c.add_parser("set")
  ap_c_set.add_argument("--contact-id", required=True)
  ap_c_set.add_argument("--display-name")
  ap_c_set.add_argument("--push-name")
  ap_c_set.add_argument("--phone-e164")
  ap_c_set.add_argument("--kind", choices=["unknown", "person", "group", "business"], default=None)
  ap_c_set.add_argument("--tags", default=None, help="Comma-separated list. Use empty string to clear.")
  ap_c_set.add_argument("--notes", default=None)
  ap_c_set.add_argument("--priority", type=int, default=None)

  # threads
  ap_t = sub.add_parser("threads")
  sub_t = ap_t.add_subparsers(dest="action", required=True)

  ap_t_list = sub_t.add_parser("list")
  ap_t_list.add_argument("--limit", type=int, default=50)
  ap_t_list.add_argument("--tag", default=None)
  ap_t_list.add_argument("--q", default=None)

  ap_t_set = sub_t.add_parser("set")
  ap_t_set.add_argument("--thread-id", required=True)
  ap_t_set.add_argument("--title", default=None)
  ap_t_set.add_argument("--owner-contact-id", default=None)
  ap_t_set.add_argument("--tags", default=None, help="Comma-separated list. Use empty string to clear.")
  ap_t_set.add_argument("--notes", default=None)
  ap_t_set.add_argument("--priority", type=int, default=None)
  ap_t_set.add_argument("--muted", type=int, choices=[0, 1], default=None)

  args = ap.parse_args()
  db = Path(args.db).expanduser().resolve()

  conn = connect_db(db)
  try:
    if args.entity == "contacts" and args.action == "list":
      out = contacts_list(conn, limit=args.limit, tag=args.tag, q=args.q)
      print(json.dumps({"ok": True, "contacts": out}, ensure_ascii=False, indent=2))
      return

    if args.entity == "threads" and args.action == "list":
      out = threads_list(conn, limit=args.limit, tag=args.tag, q=args.q)
      print(json.dumps({"ok": True, "threads": out}, ensure_ascii=False, indent=2))
      return

    if args.entity == "contacts" and args.action == "set":
      tags = parse_tags_csv(args.tags)
      contacts_set(
        conn,
        contact_id=args.contact_id,
        display_name=args.display_name,
        push_name=args.push_name,
        phone_e164=args.phone_e164,
        kind=args.kind,
        tags=tags,
        notes=args.notes,
        priority=args.priority,
      )
      conn.commit()
      print(json.dumps({"ok": True, "updated": {"contact_id": args.contact_id}}, ensure_ascii=False))
      return

    if args.entity == "threads" and args.action == "set":
      tags = parse_tags_csv(args.tags)
      threads_set(
        conn,
        thread_id=args.thread_id,
        title=args.title,
        owner_contact_id=args.owner_contact_id,
        tags=tags,
        notes=args.notes,
        priority=args.priority,
        muted=args.muted,
      )
      conn.commit()
      print(json.dumps({"ok": True, "updated": {"thread_id": args.thread_id}}, ensure_ascii=False))
      return

    raise SystemExit("unhandled command")
  finally:
    conn.close()


if __name__ == "__main__":
  main()
