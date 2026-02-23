#!/usr/bin/env python3
"""Create timestamped backups of 5WHY.md (durability control).

Design goals:
- Quiet by default (prints NO_REPLY on success)
- Atomic-ish: copy to a timestamped file, then prune old backups
- Safe for concurrent runs (file lock)

Backups are stored under: data/backups/5why/
"""

import argparse
import datetime as dt
import fcntl
import os
import shutil
import sys
from pathlib import Path


def utc_now_stamp():
    # 2026-02-16T01-23-45Z
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="/home/ubuntu/.openclaw/workspace/5WHY.md")
    ap.add_argument("--backup-dir", default="/home/ubuntu/.openclaw/workspace/data/backups/5why")
    ap.add_argument("--keep", type=int, default=60, help="How many backups to keep (newest kept).")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    src = Path(args.src)
    bdir = Path(args.backup_dir)
    bdir.mkdir(parents=True, exist_ok=True)

    lock_path = bdir / ".lock"
    with open(lock_path, "a+") as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX)

        if not src.exists():
            print(f"ERROR: src_missing {src}")
            return 2

        stamp = utc_now_stamp()
        dst = bdir / f"5WHY.{stamp}.md"

        # Copy preserving metadata.
        shutil.copy2(src, dst)

        # Prune old backups.
        backups = sorted(bdir.glob("5WHY.*.md"), key=lambda p: p.name)
        if len(backups) > args.keep:
            for p in backups[: len(backups) - args.keep]:
                try:
                    p.unlink()
                except FileNotFoundError:
                    pass

    if args.quiet:
        print("NO_REPLY")
    else:
        print(str(dst))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
