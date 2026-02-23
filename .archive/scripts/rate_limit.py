#!/usr/bin/env python3
"""File-based rate limiter for cron/message emitters.

Design goals:
- Zero dependencies (stdlib only)
- Safe under concurrent processes (fcntl locking)
- Works as a small gate in cron payloads before sending messages

Algorithm:
- Fixed-window counter per key.
- Window bucket = floor(now / per_seconds).
- Allow if count < max_events.

Exit codes:
- 0: allowed
- 10: denied (rate limited)
- 2: invalid usage

Prints:
- "ALLOW" or "DENY" (plus minimal metadata when --verbose)
"""

from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import dataclass
from typing import Dict, Any


STATE_DEFAULT = "/tmp/openclaw_rate_limit.json"


@dataclass
class Decision:
    allowed: bool
    key: str
    bucket: int
    count: int
    max_events: int
    per_seconds: int


def _lock_file(path: str):
    # Lazy import so unit tests can run on platforms without fcntl.
    import fcntl  # type: ignore

    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def _read_state(fd: int) -> Dict[str, Any]:
    os.lseek(fd, 0, os.SEEK_SET)
    raw = os.read(fd, 10_000_000)
    if not raw:
        return {"v": 1, "keys": {}}
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        # Corrupt state: start fresh but keep file.
        return {"v": 1, "keys": {}}


def _write_state(fd: int, state: Dict[str, Any]) -> None:
    b = json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    os.ftruncate(fd, 0)
    os.lseek(fd, 0, os.SEEK_SET)
    os.write(fd, b)
    os.fsync(fd)


def check_and_increment(*, state_path: str, key: str, max_events: int, per_seconds: int, now: float | None = None) -> Decision:
    if max_events <= 0:
        raise ValueError("max_events must be > 0")
    if per_seconds <= 0:
        raise ValueError("per_seconds must be > 0")

    now = time.time() if now is None else now
    bucket = int(now // per_seconds)

    fd = _lock_file(state_path)
    try:
        state = _read_state(fd)
        keys = state.setdefault("keys", {})
        rec = keys.get(key)
        if not rec or rec.get("bucket") != bucket:
            rec = {"bucket": bucket, "count": 0, "updated": int(now)}
        count = int(rec.get("count", 0))

        allowed = count < max_events
        if allowed:
            count += 1
            rec["count"] = count
            rec["updated"] = int(now)
            rec["bucket"] = bucket
            keys[key] = rec
            _write_state(fd, state)
        else:
            # still update timestamp to show activity
            rec["updated"] = int(now)
            keys[key] = rec
            _write_state(fd, state)

        return Decision(
            allowed=allowed,
            key=key,
            bucket=bucket,
            count=count,
            max_events=max_events,
            per_seconds=per_seconds,
        )
    finally:
        os.close(fd)


def _record_recurrence(*, component: str, signature: str, details: str) -> None:
    """Best-effort recurrence recording.

    Used to auto-open a 5-Whys incident when the same signature repeats twice
    consecutively (via scripts/recurrence_guard.py).

    This must never fail the rate limiter.
    """
    try:
        import subprocess
        import sys
        from pathlib import Path

        ws = Path(__file__).resolve().parents[1]
        rg = ws / "scripts" / "recurrence_guard.py"
        if not rg.exists():
            return
        subprocess.run(
            [
                sys.executable,
                str(rg),
                "--component",
                component,
                "--signature",
                signature,
                "--details",
                details,
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=STATE_DEFAULT)
    ap.add_argument("--key", required=True)
    ap.add_argument("--max", type=int, required=True, dest="max_events")
    ap.add_argument("--per-seconds", type=int, required=True, dest="per_seconds")
    ap.add_argument("--verbose", action="store_true")

    ap.add_argument(
        "--recurrence-component",
        default=None,
        help="If set and a DENY occurs, record recurrence via scripts/recurrence_guard.py",
    )

    args = ap.parse_args()

    try:
        d = check_and_increment(
            state_path=args.state,
            key=args.key,
            max_events=args.max_events,
            per_seconds=args.per_seconds,
        )
    except Exception as e:
        print(f"ERROR: {e}")
        return 2

    if d.allowed:
        if args.verbose:
            print(f"ALLOW key={d.key} bucket={d.bucket} count={d.count}/{d.max_events} per={d.per_seconds}s")
        else:
            print("ALLOW")
        return 0
    else:
        # Optional recurrence recording (cross-subsystem 5-Whys auto-trigger)
        if args.recurrence_component:
            _record_recurrence(
                component=args.recurrence_component,
                signature=f"rate_limited:{d.key}",
                details=f"rate_limit DENY key={d.key} count={d.count}/{d.max_events} per={d.per_seconds}s bucket={d.bucket}",
            )

        if args.verbose:
            print(f"DENY key={d.key} bucket={d.bucket} count={d.count}/{d.max_events} per={d.per_seconds}s")
        else:
            print("DENY")
        return 10


if __name__ == "__main__":
    raise SystemExit(main())
