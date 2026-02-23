#!/usr/bin/env python3
"""Safe-mode guard for cron/job payloads.

Usage patterns:

1) As a fast gate:
   python3 scripts/safe_mode_guard.py
   - prints NO_REPLY when safe-mode is active for the selected block level
   - prints CLEAR when safe-mode is clear

2) As a wrapper to skip heavy work when safe-mode is active:
   python3 scripts/safe_mode_guard.py -- <command> [args...]
   - if blocked: prints NO_REPLY and exits 0 (skips command)
   - else: execs the command and returns its exit code

Block level:
- --block-level warn (default): WARN and CRITICAL block.
- --block-level critical: only CRITICAL blocks; WARN is treated as clear.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
SAFE_MODE_PATH = WORKSPACE / "data" / "safe_mode.json"


def load_safe_mode() -> dict:
    try:
        return json.loads(SAFE_MODE_PATH.read_text())
    except Exception:
        # Default to not safe-mode if file missing/corrupt.
        return {"safeMode": False, "level": "UNKNOWN", "triggers": [], "updatedAt": None}


def _blocked(safe: dict, *, block_level: str) -> bool:
    safe_mode = bool(safe.get("safeMode"))
    level = str(safe.get("level") or "").strip().upper()
    mode = (block_level or "warn").strip().lower()
    if mode not in {"warn", "critical"}:
        mode = "warn"

    if mode == "warn":
        return safe_mode

    # critical mode: WARN should not hard-stop workers.
    if level == "CRITICAL":
        return True
    if level == "WARN":
        return False
    # If level is missing/unknown, fall back to safeMode flag.
    return safe_mode


def main() -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--quiet", action="store_true", help="When clear, print NO_REPLY instead of CLEAR")
    ap.add_argument(
        "--block-level",
        choices=["warn", "critical"],
        default=os.getenv("SAFE_MODE_BLOCK_LEVEL", "warn"),
        help="Safety threshold used to decide if execution should be blocked",
    )
    ap.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to run (must be preceded by --)")
    args = ap.parse_args()

    safe = load_safe_mode()
    blocked = _blocked(safe, block_level=args.block_level)

    # If wrapping a command, `cmd` will include the leading `--` if user passed it.
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]

    if blocked:
        # Skip heavy work.
        print("NO_REPLY")
        return 0

    if cmd:
        os.execvp(cmd[0], cmd)
        raise RuntimeError("execvp failed")

    if args.quiet:
        print("NO_REPLY")
    else:
        updated_at = safe.get("updatedAt")
        age_s = None
        if isinstance(updated_at, (int, float)):
            age_s = max(0.0, time.time() - float(updated_at))
        age_str = "" if age_s is None else f" age={age_s:.0f}s"
        print(f"CLEAR{age_str}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
