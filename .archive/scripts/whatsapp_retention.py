#!/usr/bin/env python3
"""T18 — WhatsApp retention controls.

- Purge old messages from SQLite DB based on privacy policy.
- Optionally prune raw inbox.jsonl (best-effort).

This is intended to run as a periodic job (daily/weekly) once T18 is accepted.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from whatsapp_privacy import load_privacy_policy

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "whatsapp" / "whatsapp.db"
DEFAULT_INBOX = ROOT / "data" / "whatsapp" / "inbox.jsonl"


def iso_cutoff(days: int) -> str:
  dt = datetime.now(timezone.utc) - timedelta(days=days)
  return dt.isoformat().replace("+00:00", "Z")


def purge_db(db_path: Path, days: int, *, dry_run: bool) -> dict:
  cutoff = iso_cutoff(days)
  conn = sqlite3.connect(str(db_path))
  try:
    cur = conn.execute("SELECT COUNT(*) FROM messages WHERE ts < ?", (cutoff,))
    (n_old,) = cur.fetchone()

    if not dry_run:
      conn.execute("DELETE FROM messages WHERE ts < ?", (cutoff,))
      # Followups referencing deleted messages should remain but detach message_id.
      conn.execute(
        "UPDATE followups SET message_id=NULL, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE message_id NOT IN (SELECT message_id FROM messages)"
      )
      conn.commit()

    return {"cutoff": cutoff, "messages_to_delete": int(n_old), "dry_run": dry_run}
  finally:
    conn.close()


def prune_jsonl(inbox_path: Path, days: int, *, dry_run: bool) -> dict:
  cutoff = iso_cutoff(days)
  if not inbox_path.exists():
    return {"cutoff": cutoff, "lines_total": 0, "lines_kept": 0, "lines_pruned": 0, "dry_run": dry_run}

  total = 0
  kept_lines: list[str] = []
  for ln in inbox_path.read_text(encoding="utf-8").splitlines():
    if not ln.strip():
      continue
    total += 1
    try:
      obj = json.loads(ln)
      ts = obj.get("ts")
      if ts and ts < cutoff:
        continue
    except Exception:
      # If a line is malformed, keep it (safer than accidental deletion).
      pass
    kept_lines.append(ln)

  if not dry_run:
    tmp = inbox_path.with_suffix(inbox_path.suffix + ".tmp")
    tmp.write_text("\n".join(kept_lines) + ("\n" if kept_lines else ""), encoding="utf-8")
    tmp.replace(inbox_path)

  return {
    "cutoff": cutoff,
    "lines_total": total,
    "lines_kept": len(kept_lines),
    "lines_pruned": total - len(kept_lines),
    "dry_run": dry_run,
  }


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB))
  ap.add_argument("--inbox", default=os.environ.get("WHATSAPP_INBOX_PATH") or str(DEFAULT_INBOX))
  ap.add_argument("--dry-run", action="store_true")
  ap.add_argument("--messages-days", type=int, default=None, help="Override policy retention_days_messages")
  ap.add_argument("--raw-days", type=int, default=None, help="Override policy retention_days_raw_jsonl")
  args = ap.parse_args()

  policy = load_privacy_policy()
  db_path = Path(args.db).expanduser().resolve()
  inbox_path = Path(args.inbox).expanduser().resolve()

  out: dict = {"ok": True, "db": str(db_path), "inbox": str(inbox_path), "dry_run": bool(args.dry_run)}

  msg_days = args.messages_days if args.messages_days is not None else policy.retention_days_messages
  raw_days = args.raw_days if args.raw_days is not None else policy.retention_days_raw_jsonl

  if msg_days is not None:
    out["db_purge"] = purge_db(db_path, int(msg_days), dry_run=bool(args.dry_run))
  else:
    out["db_purge"] = None

  if raw_days is not None:
    out["jsonl_prune"] = prune_jsonl(inbox_path, int(raw_days), dry_run=bool(args.dry_run))
  else:
    out["jsonl_prune"] = None

  print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
  main()
