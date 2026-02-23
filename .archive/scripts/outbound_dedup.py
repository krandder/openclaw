#!/usr/bin/env python3
"""File-based outbound message idempotency helper.

Goal: avoid duplicate Telegram updates caused by retries/timeouts or overlapping jobs.

This is intentionally simple and dependency-free.

State file format (json):
{
  "jobs": {
    "<jobId>": {
      "last_hash": "...",
      "last_text": "...",
      "last_sent_at": "2026-02-14T03:22:00Z"
    }
  }
}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

DEFAULT_STATE_PATH = "/home/ubuntu/.openclaw/workspace/data/outbound/dedup.json"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stable_hash(job_id: str, key: str, window_seconds: int) -> str:
    """Hash of (job_id + window_bucket + key).

    - job_id: stable job identifier (cron id)
    - window_bucket: collapses repeats within N seconds
    - key: *semantic* idempotency key (typically a delta, not the full message)

    Note: Many outbound messages include timestamps or counters; hashing the full
    text can defeat dedup. Prefer passing a normalized --delta when possible.
    """
    now = _utcnow()
    bucket = int(now.timestamp()) // max(1, window_seconds)
    payload = f"{job_id}\n{bucket}\n{key}".encode("utf-8", errors="replace")
    return hashlib.sha256(payload).hexdigest()


def load_state(path: str = DEFAULT_STATE_PATH) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"jobs": {}}


def save_state(state: Dict[str, Any], path: str = DEFAULT_STATE_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


@dataclass
class DedupDecision:
    should_send: bool
    reason: str
    hash: str


def decide(
    job_id: str,
    text: str,
    window_seconds: int = 300,
    state_path: str = DEFAULT_STATE_PATH,
    delta: Optional[str] = None,
) -> DedupDecision:
    """Return whether to send; update state only if should_send=True.

    If delta is provided, it is used as the semantic idempotency key instead of
    the full message text (recommended).
    """
    key = delta if (delta is not None) else text
    h = stable_hash(job_id, key, window_seconds)
    state = load_state(state_path)
    jobs = state.setdefault("jobs", {})
    prev = jobs.get(job_id) or {}
    if prev.get("last_hash") == h:
        return DedupDecision(False, f"duplicate_within_window({window_seconds}s)", h)

    # allow send
    jobs[job_id] = {
        "last_hash": h,
        "last_text": text[:2000],
        "last_sent_at": _iso(_utcnow()),
    }
    save_state(state, state_path)
    return DedupDecision(True, "new", h)


def main() -> int:
    ap = argparse.ArgumentParser(description="Outbound message dedup decision helper")
    ap.add_argument("--job", required=True, help="cron job id")
    ap.add_argument("--window-seconds", type=int, default=300)
    ap.add_argument("--state", default=DEFAULT_STATE_PATH)

    ap.add_argument("--text-file", help="path to file containing message text (utf-8)")
    ap.add_argument("--text", help="message text")

    ap.add_argument(
        "--delta-file",
        help="optional path to file containing a semantic delta/idempotency key (utf-8)",
    )
    ap.add_argument(
        "--delta",
        help="optional semantic delta/idempotency key (preferred over hashing full text)",
    )
    args = ap.parse_args()

    # message text
    if args.text_file:
        with open(args.text_file, "r", encoding="utf-8") as f:
            text = f.read()
    elif args.text is not None:
        text = args.text
    else:
        raise SystemExit("Provide --text or --text-file")

    # delta key (optional)
    delta: Optional[str] = None
    if args.delta_file:
        with open(args.delta_file, "r", encoding="utf-8") as f:
            delta = f.read()
    elif args.delta is not None:
        delta = args.delta

    d = decide(args.job, text, args.window_seconds, args.state, delta=delta)

    # Output is designed for LLM prompts too.
    if d.should_send:
        print("SEND")
        print(f"dedup_hash={d.hash}")
        return 0
    print("NO_SEND")
    print(f"reason={d.reason}")
    print(f"dedup_hash={d.hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
