#!/usr/bin/env python3
"""Soft-trim an OpenClaw session JSONL transcript (deterministic).

Why:
  Large session JSONLs can cause token burn and slow probes. Context Guardian v2
  can *detect* risk levels, but it needs a safe, deterministic way to reduce
  transcript size when a session is in COMPACT/EMERGENCY mode.

Safety model:
  - Default is dry-run (no changes).
  - On apply, write a timestamped backup alongside the JSONL.
  - Trims by keeping the last N lines (tail), which preserves recent context.

This is intentionally conservative and does not attempt to edit any other
OpenClaw metadata files.

Exit codes:
  0 success (including NO_REPLY)
  2 invalid args / missing file
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from collections import deque
from pathlib import Path


DEFAULT_ORCH_SESS_DIR = Path("/home/ubuntu/.openclaw/agents/orchestrator/sessions")


def _utc_stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _tail_lines(path: Path, keep_lines: int) -> list[str]:
    dq: deque[str] = deque(maxlen=max(1, keep_lines))
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            dq.append(ln.rstrip("\n"))
    return list(dq)


def main() -> int:
    ap = argparse.ArgumentParser(description="Soft-trim an OpenClaw session JSONL transcript")
    ap.add_argument("--sessions-dir", type=Path, default=DEFAULT_ORCH_SESS_DIR)
    ap.add_argument("--session-id", required=True, help="Session id / key (filename without .jsonl)")
    ap.add_argument("--keep-lines", type=int, default=2000, help="How many JSONL lines to keep (tail)")
    ap.add_argument("--apply", action="store_true", help="Apply changes (otherwise dry-run)")
    ap.add_argument("--quiet", action="store_true", help="Print NO_REPLY on success")
    args = ap.parse_args()

    if args.keep_lines <= 0:
        print("ERROR keep_lines_must_be_positive", file=sys.stderr)
        return 2

    jsonl = Path(args.sessions_dir) / f"{args.session_id}.jsonl"
    if not jsonl.exists():
        print(f"ERROR missing_session_jsonl path={jsonl}", file=sys.stderr)
        return 2

    before_bytes = jsonl.stat().st_size
    kept = _tail_lines(jsonl, int(args.keep_lines))
    after_bytes_est = sum(len(ln.encode("utf-8")) + 1 for ln in kept)

    if not args.apply:
        if args.quiet:
            print("NO_REPLY")
        else:
            print(
                " ".join(
                    [
                        "DRY_RUN",
                        f"path={jsonl}",
                        f"beforeBytes={before_bytes}",
                        f"keepLines={args.keep_lines}",
                        f"afterBytesEst={after_bytes_est}",
                    ]
                )
            )
        return 0

    backup = jsonl.with_suffix(f".jsonl.bak.{_utc_stamp()}")
    try:
        os.replace(jsonl, backup)
    except Exception as e:
        print(f"ERROR backup_failed {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    try:
        jsonl.write_text("\n".join(kept) + "\n", encoding="utf-8")
    except Exception as e:
        # Best-effort recovery: put the backup back.
        try:
            os.replace(backup, jsonl)
        except Exception:
            pass
        print(f"ERROR write_failed {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    after_bytes = jsonl.stat().st_size
    if args.quiet:
        print("NO_REPLY")
    else:
        print(
            " ".join(
                [
                    "OK",
                    f"path={jsonl}",
                    f"backup={backup.name}",
                    f"beforeBytes={before_bytes}",
                    f"afterBytes={after_bytes}",
                    f"keepLines={args.keep_lines}",
                ]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
