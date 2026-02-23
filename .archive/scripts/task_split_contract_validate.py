#!/usr/bin/env python3
"""Validate Taskmaster parent/child split contract invariants.

Checks:
1) parent with splitTaskIds references existing child task ids
2) parent with splitTaskIds cannot be status=done unless all children are terminal (done/blocked)
3) child cannot be done/blocked while parent is pending (best-effort anti-ordering check)

Exit codes:
- 0: valid
- 1: contract violations
- 2: read/parse error
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DEFAULT_TASKS = Path('/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json')
TERMINAL = {'done', 'blocked'}


def _split_ids(task: dict[str, Any]) -> list[int]:
    raw = task.get('splitTaskIds')
    if not isinstance(raw, list):
        return []
    out: list[int] = []
    for x in raw:
        try:
            out.append(int(x))
        except Exception:
            out.append(-10**9)
    return out


def validate(tasks: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    by_id: dict[int, dict[str, Any]] = {}
    for t in tasks:
        if isinstance(t, dict) and isinstance(t.get('id'), int):
            by_id[t['id']] = t

    for tid, t in by_id.items():
        children = _split_ids(t)
        if not children:
            continue

        missing = [cid for cid in children if cid not in by_id]
        if missing:
            errors.append(f"T{tid}: splitTaskIds references missing children: {', '.join('T'+str(x) for x in missing)}")

        child_statuses = []
        for cid in children:
            c = by_id.get(cid)
            if c:
                child_statuses.append((cid, str(c.get('status'))))

        if str(t.get('status')) == 'done':
            non_terminal = [f"T{cid}={st}" for cid, st in child_statuses if st not in TERMINAL]
            if non_terminal:
                errors.append(
                    f"T{tid}: parent done with non-terminal children: {', '.join(non_terminal)}"
                )

        parent_status = str(t.get('status'))
        if parent_status == 'pending':
            for cid, st in child_statuses:
                if st in TERMINAL:
                    errors.append(
                        f"T{tid}: parent pending but child already terminal (T{cid}={st})"
                    )

    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description='Validate Taskmaster split parent/child contract')
    ap.add_argument('--tasks', default=str(DEFAULT_TASKS), help='tasks.json path')
    ap.add_argument('--quiet', action='store_true', help='print nothing, use exit code only')
    args = ap.parse_args()

    try:
        obj = json.loads(Path(args.tasks).read_text(encoding='utf-8'))
        tasks = (obj.get('master') or {}).get('tasks') or []
        if not isinstance(tasks, list):
            if not args.quiet:
                print('invalid tasks payload: master.tasks not a list')
            return 2
    except Exception as e:
        if not args.quiet:
            print(f'read error: {type(e).__name__}: {e}')
        return 2

    errors = validate(tasks)
    if errors:
        if not args.quiet:
            for e in errors[:100]:
                print(e)
            if len(errors) > 100:
                print(f"... and {len(errors)-100} more")
        return 1

    if not args.quiet:
        print('OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
