#!/usr/bin/env python3
"""reminder_wrapper_guard.py

Goal: suppress generic scheduler/relay wrapper prompts that contain no actionable content.

Usage:
  python3 scripts/reminder_wrapper_guard.py --text-file /tmp/in.txt --out-file /tmp/out.txt
  cat /tmp/in.txt | python3 scripts/reminder_wrapper_guard.py > /tmp/out.txt

Rules:
- If input is empty/whitespace -> output NO_REPLY
- If input matches known wrapper-only patterns -> output NO_REPLY
- Otherwise output the text unchanged

This is intentionally conservative: it only suppresses clearly non-actionable wrappers.
"""

from __future__ import annotations

import argparse
import re
import sys

WRAPPER_PATTERNS = [
    # Common relay wrappers (keep broad but not dangerous)
    r"^scheduled reminder has been triggered\.?$",
    r"^scheduled reminder triggered\.?$",
    r"^reminder triggered\.?$",
    r"^cron fired\.?$",
    r"^timer fired\.?$",
    # Some systems inject a wrapper + nothing else
    r"^\[?reminder\]?\s*triggered\.?$",
]

WRAPPER_RE = re.compile("(?:" + "|".join(WRAPPER_PATTERNS) + ")", flags=re.IGNORECASE)


def normalize(s: str) -> str:
    # collapse whitespace and strip
    return re.sub(r"\s+", " ", s).strip()


def is_wrapper_only(text: str) -> bool:
    t = normalize(text)
    if not t:
        return True
    return WRAPPER_RE.match(t) is not None


def main() -> int:
    ap = argparse.ArgumentParser()
    # Primary flags
    ap.add_argument("--text-file", help="Read input from file instead of stdin")
    ap.add_argument("--out-file", help="Write output to file instead of stdout")
    # Back-compat aliases (some crons use --in/--out)
    ap.add_argument("--in", dest="text_file", help=argparse.SUPPRESS)
    ap.add_argument("--out", dest="out_file", help=argparse.SUPPRESS)
    ap.add_argument("--recurrence-component", default=None, help="If set and wrapper-only is detected, record recurrence signature via scripts/recurrence_guard.py")
    args = ap.parse_args()

    if args.text_file:
        raw = open(args.text_file, "r", encoding="utf-8").read()
    else:
        raw = sys.stdin.read()

    wrapper_only = is_wrapper_only(raw)
    out = "NO_REPLY" if wrapper_only else raw.rstrip("\n")

    if wrapper_only and args.recurrence_component:
        # Best-effort: record recurrence signature across subsystems.
        # Do not fail the wrapper guard if recurrence recording fails.
        try:
            import subprocess
            from pathlib import Path

            ws = Path(__file__).resolve().parents[1]
            rg = ws / "scripts" / "recurrence_guard.py"
            subprocess.run(
                [
                    sys.executable,
                    str(rg),
                    "--component",
                    args.recurrence_component,
                    "--signature",
                    "wrapper_only",
                    "--details",
                    "reminder_wrapper_guard suppressed wrapper-only input",
                ],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass

    if args.out_file:
        with open(args.out_file, "w", encoding="utf-8") as f:
            f.write(out)
            f.write("\n")
    else:
        sys.stdout.write(out)
        sys.stdout.write("\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
