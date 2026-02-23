#!/usr/bin/env python3
"""Lint TASK_LOG.md for structural corruption.

We rely on TASK_LOG.md as an append-only event stream. When lines are malformed
(missing timestamps, concatenated records, stray quotes), downstream parsers
(progress pings, dashboards) lose signal.

This linter is conservative: it only checks for obvious structural issues.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASK_LOG = WORKSPACE / "TASK_LOG.md"

# Accept timestamps with optional fractional seconds.
TS_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\b")
# Detect a second embedded timestamp which often indicates concatenation.
EMBEDDED_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s+\|\s+T\d+\s+\|")


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint TASK_LOG.md")
    ap.add_argument("--path", default=str(TASK_LOG))
    args = ap.parse_args()

    p = Path(args.path)
    if not p.exists():
        print(f"OK (missing): {p}")
        return 0

    bad = []
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, ln in enumerate(lines, start=1):
        if not ln.strip():
            continue
        if not TS_PREFIX_RE.match(ln):
            bad.append((i, "missing_or_invalid_timestamp", ln[:240]))
            continue
        m = EMBEDDED_TS_RE.search(ln)
        if m and m.start() != 0:
            bad.append((i, "concatenated_record", ln[m.start() : m.start() + 80]))
        if ln.endswith('"'):
            bad.append((i, "trailing_quote", ln[-80:]))

    if not bad:
        print(f"OK: {p} ({len(lines)} lines)")
        return 0

    print(f"FAIL: {p} ({len(lines)} lines)\n")
    for i, kind, snippet in bad:
        print(f"L{i}: {kind}: {snippet}")
    print(f"\nerrors={len(bad)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
