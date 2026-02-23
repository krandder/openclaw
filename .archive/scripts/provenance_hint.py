#!/usr/bin/env python3
"""Quick provenance detector for pasted text blocks.

Given stdin (or --text), extract distinctive lines and run ripgrep against
workspace docs/repos to locate likely source files.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SEARCH_ROOTS = [
    Path('/home/ubuntu/.openclaw/workspace/docs'),
    Path('/home/ubuntu/.openclaw/workspace/repos'),
    Path('/home/ubuntu/fao/docs'),
]

IGNORE_GLOBS = [
    '!**/node_modules/**',
    '!**/.git/**',
    '!**/dist/**',
    '!**/build/**',
    '!**/*.lock',
]


def normalize_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        s = re.sub(r'\s+', ' ', raw).strip()
        if len(s) < 28:
            continue
        if s.startswith(('#', '-', '*', '>')) and len(s) < 40:
            continue
        lines.append(s)
    # Keep first distinctive lines only
    return lines[:8]


def rg_line(query: str) -> list[str]:
    cmd = ['rg', '-n', '--no-heading', '--fixed-strings', query]
    for glob in IGNORE_GLOBS:
        cmd.extend(['-g', glob])
    for root in SEARCH_ROOTS:
        if root.exists():
            cmd.append(str(root))
    if len(cmd) == 1:
        return []
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode not in (0, 1):
        return []
    out = [ln for ln in p.stdout.splitlines() if ln.strip()]
    return out[:20]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--text', default='')
    args = ap.parse_args()

    text = args.text if args.text else sys.stdin.read()
    if not text.strip():
        print('NO_MATCH')
        return 0

    candidates = normalize_lines(text)
    if not candidates:
        print('NO_MATCH')
        return 0

    all_hits: dict[str, int] = {}
    for line in candidates:
        hits = rg_line(line)
        for hit in hits:
            file_part = hit.split(':', 1)[0]
            all_hits[file_part] = all_hits.get(file_part, 0) + 1

    if not all_hits:
        print('NO_MATCH')
        return 0

    ranked = sorted(all_hits.items(), key=lambda kv: (-kv[1], kv[0]))
    print('LIKELY_SOURCES')
    for path, score in ranked[:5]:
        print(f'{path}\tscore={score}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
