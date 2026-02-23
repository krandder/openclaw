#!/usr/bin/env python3
"""Append-only helper for 5WHY.md.

Guarantees:
- Takes a markdown snippet (arg or stdin) and appends it to 5WHY.md.
- Creates a backup before modifying (via scripts/5why_backup.py).
- Uses an exclusive lock to avoid interleaving writes.

This is not a full incident generator; it is a durability + append-only guard.
"""

import argparse
import fcntl
import os
import subprocess
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default="/home/ubuntu/.openclaw/workspace/5WHY.md")
    ap.add_argument("--text", help="Markdown text to append. If omitted, read from stdin.")
    ap.add_argument("--backup", action="store_true", default=True)
    ap.add_argument("--no-backup", dest="backup", action="store_false")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    md_path = Path(args.path)
    md_path.parent.mkdir(parents=True, exist_ok=True)

    text = args.text
    if text is None:
        text = sys.stdin.read()

    text = (text or "").rstrip("\n")
    if not text.strip():
        print("ERROR: empty_append")
        return 2

    lock_path = md_path.with_suffix(md_path.suffix + ".lock")
    with open(lock_path, "a+") as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX)

        if args.backup:
            subprocess.run(
                [
                    sys.executable,
                    "/home/ubuntu/.openclaw/workspace/scripts/5why_backup.py",
                    "--quiet",
                ],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        if not md_path.exists():
            md_path.write_text("# 5WHY.md\n\n", encoding="utf-8")

        with open(md_path, "a", encoding="utf-8") as f:
            # Always ensure a blank line boundary.
            f.write("\n\n")
            f.write(text)
            f.write("\n")

    if args.quiet:
        print("NO_REPLY")
    else:
        print(f"OK appended_bytes={len(text.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
