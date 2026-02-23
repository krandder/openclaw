#!/usr/bin/env python3
"""Detect consecutive recurring blocker signatures for a Taskmaster task.

Initial scope (T338 split step):
- Parse TASK_LOG.md for entries of a given task id.
- Extract blocker value from canonical `blocker=...` field.
- Report TRIGGER when the last two blocker-bearing entries have the same
  non-empty/non-none signature (acceptance-window style waits included).

This helper is read-only for now; parent worker remains single writer for
status transitions and incident append flow.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

DEFAULT_TASK_LOG = Path('/home/ubuntu/.openclaw/workspace/TASK_LOG.md')
TASK_RE = re.compile(r"\|\s*T(?P<id>\d+)\s*\|")
BLOCKER_RE = re.compile(r"\bblocker=(?P<blocker>[^|]+)")
STATUS_RE = re.compile(r"\bstatus=(?P<status>[a-z-]+)")


def _norm_blocker(raw: str) -> str:
    b = (raw or '').strip()
    if not b:
        return ''
    low = b.lower()
    if low in {'none', 'null', 'n/a'}:
        return ''
    # keep deterministic but collapse noisy whitespace
    return ' '.join(b.split())


def blockers_for_task(task_id: int, task_log_path: Path) -> list[str]:
    if not task_log_path.exists():
        return []
    out: list[str] = []
    lines = task_log_path.read_text(encoding='utf-8', errors='replace').splitlines()
    for line in lines:
        m_tid = TASK_RE.search(line)
        if not m_tid:
            continue
        if int(m_tid.group('id')) != task_id:
            continue

        # Recurrence is defined while task is still in-flight.
        m_status = STATUS_RE.search(line)
        status = (m_status.group('status') if m_status else '').strip().lower()
        if status != 'in-progress':
            continue

        m_blk = BLOCKER_RE.search(line)
        if not m_blk:
            continue
        blk = _norm_blocker(m_blk.group('blocker'))
        if blk:
            out.append(blk)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--task-id', type=int, required=True)
    ap.add_argument('--task-log', default=str(DEFAULT_TASK_LOG), help='Path to TASK_LOG.md (for fixture-based validation)')
    args = ap.parse_args()

    seq = blockers_for_task(args.task_id, Path(args.task_log))
    if len(seq) < 2:
        print('NO_TRIGGER reason=insufficient_blocker_events')
        return 0

    b1, b2 = seq[-2], seq[-1]
    if b1 == b2:
        print(f'TRIGGER task=T{args.task_id} blocker={b2}')
        return 0

    print('NO_TRIGGER reason=last_two_blockers_differ')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
