#!/usr/bin/env python3
"""Privacy & retention controls for the local WhatsApp datastore (T18).

Goals:
- Allow/deny storage rules by thread/contact
- Redaction (remove message text but keep metadata/summaries)
- Retention purges for old messages/summaries/followups

This is intentionally dependency-free (Python stdlib only).

Config
------
Reads `data/whatsapp/privacy.json` by default, e.g.:

{
  "retention": {
    "purge_messages_older_than_days": 90,
    "purge_summaries_older_than_days": 365,
    "purge_done_followups_older_than_days": 30
  },
  "deny": {
    "threads": ["<thread_id>"]
  },
  "allow": {
    "threads": []
  },
  "redaction": {
    "threads": ["<thread_id>"],
    "reason": "policy",
    "patterns": ["\\bcpf\\b", "\\bseed phrase\\b"]
  }
}

Rules:
- deny.threads always wins (no text should remain stored).
- allow.threads is a hint for future expansion; currently used only for reporting.

Integration points
------------------
This module is used in two ways:
1) *Ingest-time storage policy* (T18): `whatsapp_ingest.py` calls `load_privacy_policy()` +
   `apply_storage_policy(entry, policy)` to prevent storing message text for deny/redact rules.
2) *DB-time enforcement* (T18): `whatsapp_privacy.py apply` can retroactively redact/purge.

"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / "data" / "whatsapp" / "whatsapp.db"
DEFAULT_CFG_PATH = ROOT / "data" / "whatsapp" / "privacy.json"


def utcnow() -> datetime:
  return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
  return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class PrivacyConfig:
  purge_messages_older_than_days: int | None
  purge_summaries_older_than_days: int | None
  purge_done_followups_older_than_days: int | None

  deny_threads: set[str]
  allow_threads: set[str]

  redact_threads: set[str]
  redact_reason: str
  redact_patterns: list[re.Pattern[str]]


# Light-weight ingest-time policy object (avoid coupling ingest to DB helpers).
@dataclass
class StoragePolicy:
  deny_threads: set[str]
  redact_threads: set[str]
  redact_patterns: list[re.Pattern[str]]


def _compile_patterns(patterns: Iterable[str]) -> list[re.Pattern[str]]:
  out: list[re.Pattern[str]] = []
  for p in patterns:
    try:
      out.append(re.compile(p, flags=re.IGNORECASE))
    except re.error as e:
      raise SystemExit(f"Invalid regex in config: {p!r} ({e})")
  return out


def load_config(path: Path) -> PrivacyConfig:
  if not path.exists():
    # Safe default: do nothing.
    data: dict[str, Any] = {}
  else:
    data = json.loads(path.read_text(encoding="utf-8"))

  retention = (data.get("retention") or {})
  deny = (data.get("deny") or {})
  allow = (data.get("allow") or {})
  redaction = (data.get("redaction") or {})

  return PrivacyConfig(
    purge_messages_older_than_days=retention.get("purge_messages_older_than_days"),
    purge_summaries_older_than_days=retention.get("purge_summaries_older_than_days"),
    purge_done_followups_older_than_days=retention.get("purge_done_followups_older_than_days"),
    deny_threads=set(deny.get("threads") or []),
    allow_threads=set(allow.get("threads") or []),
    redact_threads=set(redaction.get("threads") or []),
    redact_reason=str(redaction.get("reason") or "policy"),
    redact_patterns=_compile_patterns(list(redaction.get("patterns") or [])),
  )


def load_privacy_policy(cfg_path: Path | None = None) -> StoragePolicy:
  """Load storage policy for ingest/digest.

  This intentionally ignores retention settings.
  """
  cfg = load_config(cfg_path or DEFAULT_CFG_PATH)
  return StoragePolicy(
    deny_threads=set(cfg.deny_threads),
    redact_threads=set(cfg.redact_threads),
    redact_patterns=list(cfg.redact_patterns),
  )


def apply_storage_policy(entry: dict[str, Any], policy: StoragePolicy) -> tuple[str, dict[str, Any]]:
  """Apply deny/redaction rules before persisting an inbox entry.

  Returns:
    ("store", mutated_entry) or ("drop", original_entry)

  Current behavior:
  - deny.threads: keep metadata but clear text (redacted=1, reason=denylist)
  - redaction.threads: keep metadata but clear text (redacted=1, reason=policy)
  - redaction.patterns: if text matches, clear text (redacted=1, reason=pattern)

  We do not drop by default because message_id/ts are still useful for dedupe,
  follow-up state, and summary stats.
  """
  e2 = dict(entry)
  thread_id = e2.get("chatId")
  txt = e2.get("text")

  def _redact(reason: str) -> None:
    e2["text"] = None
    e2["redacted"] = True
    e2["redaction_reason"] = reason

  if thread_id and thread_id in policy.deny_threads:
    _redact("denylist")
    return "store", e2

  if thread_id and thread_id in policy.redact_threads:
    _redact("policy")
    return "store", e2

  if txt and policy.redact_patterns and any(p.search(txt) for p in policy.redact_patterns):
    _redact("pattern")
    return "store", e2

  return "store", e2


def connect(db_path: Path) -> sqlite3.Connection:
  conn = sqlite3.connect(str(db_path))
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys=ON")
  return conn


def ensure_privacy_columns(conn: sqlite3.Connection) -> None:
  # Ensure `messages.redacted` and `messages.redaction_reason` exist (migration 002_privacy).
  cols = {r[1] for r in conn.execute("PRAGMA table_info(messages)").fetchall()}
  if "redacted" not in cols:
    conn.execute("ALTER TABLE messages ADD COLUMN redacted INTEGER NOT NULL DEFAULT 0")
  if "redaction_reason" not in cols:
    conn.execute("ALTER TABLE messages ADD COLUMN redaction_reason TEXT")


def redact_thread(conn: sqlite3.Connection, thread_id: str, reason: str) -> int:
  cur = conn.execute(
    """
    UPDATE messages
       SET text=NULL,
           redacted=1,
           redaction_reason=?
     WHERE thread_id=?
       AND (text IS NOT NULL OR redacted=0)
    """,
    (reason, thread_id),
  )
  return cur.rowcount


def redact_by_patterns(conn: sqlite3.Connection, patterns: list[re.Pattern[str]], reason: str) -> int:
  if not patterns:
    return 0

  # Fetch candidate rows with non-null text; filter in python to avoid SQLite regex deps.
  rows = conn.execute(
    "SELECT message_id, text FROM messages WHERE text IS NOT NULL AND (redacted IS NULL OR redacted=0)"
  ).fetchall()

  to_redact: list[str] = []
  for r in rows:
    txt = r["text"] or ""
    if any(p.search(txt) for p in patterns):
      to_redact.append(r["message_id"])

  if not to_redact:
    return 0

  # Chunk to avoid SQLite variable limits.
  total = 0
  chunk_size = 800
  for i in range(0, len(to_redact), chunk_size):
    chunk = to_redact[i : i + chunk_size]
    placeholders = ",".join(["?"] * len(chunk))
    cur = conn.execute(
      f"""
      UPDATE messages
         SET text=NULL,
             redacted=1,
             redaction_reason=?
       WHERE message_id IN ({placeholders})
      """,
      [reason, *chunk],
    )
    total += cur.rowcount
  return total


def purge_older_than(conn: sqlite3.Connection, table: str, ts_column: str, cutoff_iso: str) -> int:
  cur = conn.execute(f"DELETE FROM {table} WHERE {ts_column} < ?", (cutoff_iso,))
  return cur.rowcount


def purge_done_followups(conn: sqlite3.Connection, cutoff_iso: str) -> int:
  cur = conn.execute(
    "DELETE FROM followups WHERE state='done' AND (resolved_at IS NOT NULL AND resolved_at < ?)",
    (cutoff_iso,),
  )
  return cur.rowcount


def purge_summaries(conn: sqlite3.Connection, cutoff_iso: str) -> int:
  # thread_summaries only has updated_at, use it.
  cur = conn.execute("DELETE FROM thread_summaries WHERE updated_at < ?", (cutoff_iso,))
  return cur.rowcount


def cmd_apply(db_path: Path, cfg_path: Path, dry_run: bool) -> dict[str, Any]:
  cfg = load_config(cfg_path)

  result: dict[str, Any] = {
    "db": str(db_path),
    "config": str(cfg_path),
    "dry_run": dry_run,
    "redacted": {"threads": {}, "pattern": 0},
    "purged": {"messages": 0, "thread_summaries": 0, "followups_done": 0},
  }

  conn = connect(db_path)
  try:
    ensure_privacy_columns(conn)

    # 1) Redact all deny-listed threads (strongest rule).
    for tid in sorted(cfg.deny_threads):
      if dry_run:
        n = conn.execute("SELECT COUNT(1) FROM messages WHERE thread_id=? AND text IS NOT NULL", (tid,)).fetchone()[0]
      else:
        n = redact_thread(conn, tid, reason="denylist")
      result["redacted"]["threads"][tid] = int(n)

    # 2) Redact explicitly configured threads.
    for tid in sorted(cfg.redact_threads - cfg.deny_threads):
      if dry_run:
        n = conn.execute("SELECT COUNT(1) FROM messages WHERE thread_id=? AND text IS NOT NULL", (tid,)).fetchone()[0]
      else:
        n = redact_thread(conn, tid, reason=cfg.redact_reason)
      result["redacted"]["threads"][tid] = int(n)

    # 3) Pattern-based redaction (best-effort).
    if not dry_run:
      result["redacted"]["pattern"] = int(redact_by_patterns(conn, cfg.redact_patterns, reason="pattern"))

    # 4) Retention purges.
    now = utcnow()

    if cfg.purge_messages_older_than_days is not None:
      cutoff = iso(now - timedelta(days=int(cfg.purge_messages_older_than_days)))
      if dry_run:
        result["purged"]["messages"] = int(
          conn.execute("SELECT COUNT(1) FROM messages WHERE ts < ?", (cutoff,)).fetchone()[0]
        )
      else:
        result["purged"]["messages"] = int(purge_older_than(conn, "messages", "ts", cutoff))

    if cfg.purge_summaries_older_than_days is not None:
      cutoff = iso(now - timedelta(days=int(cfg.purge_summaries_older_than_days)))
      if dry_run:
        result["purged"]["thread_summaries"] = int(
          conn.execute("SELECT COUNT(1) FROM thread_summaries WHERE updated_at < ?", (cutoff,)).fetchone()[0]
        )
      else:
        result["purged"]["thread_summaries"] = int(purge_summaries(conn, cutoff))

    if cfg.purge_done_followups_older_than_days is not None:
      cutoff = iso(now - timedelta(days=int(cfg.purge_done_followups_older_than_days)))
      if dry_run:
        result["purged"]["followups_done"] = int(
          conn.execute(
            "SELECT COUNT(1) FROM followups WHERE state='done' AND resolved_at IS NOT NULL AND resolved_at < ?",
            (cutoff,),
          ).fetchone()[0]
        )
      else:
        result["purged"]["followups_done"] = int(purge_done_followups(conn, cutoff))

    if dry_run:
      conn.rollback()
    else:
      conn.commit()

    return result
  finally:
    conn.close()


def main() -> None:
  ap = argparse.ArgumentParser(description="WhatsApp privacy & retention controls")
  ap.add_argument("command", choices=["apply", "show-config", "init-config"])
  ap.add_argument("--db", default=os.environ.get("WHATSAPP_DB_PATH") or str(DEFAULT_DB_PATH))
  ap.add_argument("--config", default=os.environ.get("WHATSAPP_PRIVACY_CONFIG") or str(DEFAULT_CFG_PATH))
  ap.add_argument("--dry-run", action="store_true")

  args = ap.parse_args()
  db_path = Path(args.db).expanduser().resolve()
  cfg_path = Path(args.config).expanduser().resolve()

  if args.command == "init-config":
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    if cfg_path.exists():
      raise SystemExit(f"Config already exists: {cfg_path}")
    cfg_path.write_text(
      json.dumps(
        {
          "retention": {
            "purge_messages_older_than_days": 90,
            "purge_summaries_older_than_days": 365,
            "purge_done_followups_older_than_days": 30,
          },
          "deny": {"threads": []},
          "allow": {"threads": []},
          "redaction": {"threads": [], "reason": "policy", "patterns": []},
        },
        indent=2,
        ensure_ascii=False,
      )
      + "\n",
      encoding="utf-8",
    )
    print(f"OK: wrote {cfg_path}")
    return

  if args.command == "show-config":
    cfg = load_config(cfg_path)
    print(
      json.dumps(
        {
          "retention": {
            "purge_messages_older_than_days": cfg.purge_messages_older_than_days,
            "purge_summaries_older_than_days": cfg.purge_summaries_older_than_days,
            "purge_done_followups_older_than_days": cfg.purge_done_followups_older_than_days,
          },
          "deny_threads": sorted(cfg.deny_threads),
          "allow_threads": sorted(cfg.allow_threads),
          "redaction": {
            "threads": sorted(cfg.redact_threads),
            "reason": cfg.redact_reason,
            "patterns": [p.pattern for p in cfg.redact_patterns],
          },
        },
        indent=2,
        ensure_ascii=False,
      )
    )
    return

  if args.command == "apply":
    res = cmd_apply(db_path, cfg_path, dry_run=bool(args.dry_run))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return


if __name__ == "__main__":
  main()
