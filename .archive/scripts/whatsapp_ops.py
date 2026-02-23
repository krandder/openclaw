#!/usr/bin/env python3
"""WhatsApp pipeline ops & observability helpers.

Focus: quick, safe, read-only introspection for:
- Listener health (systemd --user service)
- Inbox capture freshness
- Ingest freshness + approximate backlog
- DB stats and followups needing reply

This is intentionally dependency-light (stdlib only).
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple


WORKSPACE = Path(__file__).resolve().parents[1]
DATA_DIR = WORKSPACE / "data" / "whatsapp"
DB_PATH = DATA_DIR / "whatsapp.db"
INBOX_JSONL = DATA_DIR / "inbox.jsonl"
INGEST_STATE = DATA_DIR / "ingest_state.json"
SERVICE_NAME_DEFAULT = "whatsapp-personal-listener.service"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(cmd: list[str], timeout: int = 10) -> Tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def systemd_user_is_active(service: str) -> Tuple[Optional[bool], str]:
    try:
        code, out, err = run(["systemctl", "--user", "is-active", service], timeout=5)
        if code == 0 and out == "active":
            return True, out
        if out in {"inactive", "failed", "activating", "deactivating"}:
            return False, out
        return None, out or err
    except Exception as e:
        return None, f"systemctl_error: {e}"


def systemd_user_status_excerpt(service: str) -> str:
    try:
        code, out, err = run(["systemctl", "--user", "status", service, "--no-pager", "--full"], timeout=10)
        text = out if out else err
        # keep it short-ish
        lines = text.splitlines()
        return "\n".join(lines[:30]).strip()
    except Exception as e:
        return f"systemctl_status_error: {e}"


def tail_last_json(inbox_path: Path) -> Optional[dict]:
    if not inbox_path.exists() or inbox_path.stat().st_size == 0:
        return None
    # Seek-from-end to find last line without reading whole file.
    with inbox_path.open("rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        # read last up to 64KB
        to_read = min(size, 65536)
        f.seek(-to_read, os.SEEK_END)
        chunk = f.read().decode("utf-8", errors="replace")
    lines = [ln for ln in chunk.splitlines() if ln.strip()]
    if not lines:
        return None
    last = lines[-1]
    try:
        return json.loads(last)
    except Exception:
        return {"_parse_error": True, "_raw": last[:2000]}


def file_mtime_iso(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_ingest_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except Exception:
        return {"_parse_error": True}


@dataclass
class DbStats:
    contacts: int
    threads: int
    messages: int
    followups_open: int


def db_stats(db_path: Path) -> Optional[DbStats]:
    if not db_path.exists():
        return None
    con = sqlite3.connect(str(db_path))
    try:
        cur = con.cursor()
        def q1(sql: str) -> int:
            cur.execute(sql)
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else 0

        contacts = q1("SELECT COUNT(*) FROM contacts")
        threads = q1("SELECT COUNT(*) FROM threads")
        messages = q1("SELECT COUNT(*) FROM messages")
        # followups table: status=open/needs_reply/resolved? Be defensive.
        try:
            followups_open = q1("SELECT COUNT(*) FROM followups WHERE COALESCE(status,'') IN ('open','needs_reply')")
        except sqlite3.OperationalError:
            followups_open = 0
        return DbStats(contacts=contacts, threads=threads, messages=messages, followups_open=followups_open)
    finally:
        con.close()


def estimate_backlog(inbox_path: Path, ingest_state_path: Path) -> Optional[int]:
    """Approximate backlog as (total lines - ingested_lines) when state has a line counter."""
    st = load_ingest_state(ingest_state_path)
    ingested = st.get("line_offset") or st.get("lines") or st.get("line")
    if ingested is None:
        return None
    try:
        ingested = int(ingested)
    except Exception:
        return None

    if not inbox_path.exists():
        return 0

    # Counting lines can be heavy; OK for moderate sizes. Use wc -l.
    try:
        code, out, _ = run(["wc", "-l", str(inbox_path)], timeout=10)
        if code != 0:
            return None
        total = int(out.strip().split()[0])
        return max(0, total - ingested)
    except Exception:
        return None


def estimate_backlog_bytes(inbox_path: Path, ingest_state_path: Path) -> Optional[int]:
    """Approx backlog as (file_size_bytes - ingested_offset_bytes) when state has byte offset."""
    st = load_ingest_state(ingest_state_path)
    off = st.get("offset") or st.get("byte_offset")
    if off is None:
        return None
    try:
        off = int(off)
    except Exception:
        return None
    if not inbox_path.exists():
        return 0
    try:
        size = inbox_path.stat().st_size
        return max(0, int(size) - off)
    except Exception:
        return None


def cmd_status(args: argparse.Namespace) -> int:
    service = args.service

    active, state = systemd_user_is_active(service)
    last_msg = tail_last_json(INBOX_JSONL)
    st = load_ingest_state(INGEST_STATE)
    stats = db_stats(DB_PATH)
    backlog = estimate_backlog(INBOX_JSONL, INGEST_STATE)
    backlog_bytes = estimate_backlog_bytes(INBOX_JSONL, INGEST_STATE)

    print(f"whatsapp_ops status @ {utc_now_iso()}")
    print("-")
    print(f"service: {service}")
    print(f"service_active: {active} (state={state})")
    print(f"inbox_jsonl: {INBOX_JSONL}")
    print(f"inbox_mtime_utc: {file_mtime_iso(INBOX_JSONL)}")
    if isinstance(last_msg, dict):
        ts = last_msg.get("timestamp") or last_msg.get("t") or last_msg.get("time")
        msg_id = last_msg.get("id") or last_msg.get("messageId")
        frm = last_msg.get("from") or last_msg.get("remoteJid")
        print(f"inbox_last_message: id={msg_id} ts={ts} from={frm}")
    else:
        print("inbox_last_message: none")

    print(f"ingest_state: {INGEST_STATE}")
    print(f"ingest_state_mtime_utc: {file_mtime_iso(INGEST_STATE)}")
    if st:
        # show a small subset
        keys = [k for k in ("updated_at", "offset", "byte_offset", "last_mtime", "last_line", "line_offset", "checkpoint", "last_ingest_at") if k in st]
        print("ingest_state_keys: " + ", ".join(keys) if keys else "ingest_state_keys: (unrecognized)")
    else:
        print("ingest_state_keys: (missing)")

    if backlog is not None:
        print(f"estimated_backlog_lines: {backlog}")
    else:
        print("estimated_backlog_lines: unknown")

    if backlog_bytes is not None:
        print(f"estimated_backlog_bytes: {backlog_bytes}")
    else:
        print("estimated_backlog_bytes: unknown")

    print(f"db_path: {DB_PATH}")
    if stats is None:
        print("db_stats: missing")
    else:
        print(f"db_stats: contacts={stats.contacts} threads={stats.threads} messages={stats.messages} followups_open={stats.followups_open}")

    if args.verbose:
        print("-")
        print("systemd_status_excerpt:")
        print(systemd_user_status_excerpt(service))

    return 0


def cmd_listener_status(args: argparse.Namespace) -> int:
    print(systemd_user_status_excerpt(args.service))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="whatsapp_ops.py")
    p.add_argument("--service", default=SERVICE_NAME_DEFAULT, help="systemd --user service name")

    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("status", help="high-level health summary")
    s.add_argument("--verbose", action="store_true")
    s.set_defaults(func=cmd_status)

    ls = sub.add_parser("listener-status", help="systemctl --user status excerpt")
    ls.set_defaults(func=cmd_listener_status)

    return p


def main(argv: list[str]) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
