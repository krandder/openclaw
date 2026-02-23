#!/usr/bin/env python3
"""Enforce recurring-blocker policy for one task (single-writer helper).

Policy:
- If the same blocker appears in the last two in-progress TASK_LOG events for task Tn,
  open a 5WHY incident, set task status=blocked, and append blocker_count=2 evidence.
- If task is already blocked/done, this script is a no-op.

Designed for deterministic worker usage and fixture-backed validation.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

from task_recurring_blocker_guard import blockers_for_task

WORKSPACE = Path('/home/ubuntu/.openclaw/workspace')
DEFAULT_TASKS = WORKSPACE / '.taskmaster/tasks/tasks.json'
DEFAULT_LOG = WORKSPACE / 'TASK_LOG.md'
DEFAULT_5WHY = WORKSPACE / '5WHY.md'


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def now_ms() -> int:
    return int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)


def next_incident_id(md: str, today: str) -> str:
    patt = re.compile(rf"^## Incident ({re.escape(today)}-\d{{2}})\b", re.M)
    found = [m.group(1) for m in patt.finditer(md)]
    if not found:
        return f'{today}-01'
    n = max(int(x.rsplit('-', 1)[1]) for x in found)
    return f'{today}-{n+1:02d}'


def append_incident(path: Path, task_id: int, blocker: str, dependency: str, dry_run: bool) -> str:
    md = path.read_text(encoding='utf-8', errors='replace') if path.exists() else ''
    today = now_iso()[:10]
    iid = next_incident_id(md, today)
    stamp = now_iso()
    block = f"""

---

## Incident {iid}: Recurring blocker on T{task_id} ({blocker})

## Problem statement
- Task T{task_id} hit the same blocker in 2 consecutive in-progress runs; auto-blocked to prevent spin.

## Evidence
- blocker_count=2
- blocker_signature={blocker}
- dependency_required={dependency}
- generated_at={stamp}

## 5 Whys
1. Why stalled? Same dependency remained unmet across consecutive runs.
2. Why repeated? Acceptance required external/input condition not satisfied yet.
3. Why not caught earlier? Recurrence threshold only detected after second identical blocker event.
4. Why did this matter? Worker throughput risks stall when waiting loops are not converted to blocked state.
5. Why systemic? Dependency gating and recurrence handling were not uniformly automated.

## Systemic root cause
- External dependency wait states can repeat without immediate automatic state transition unless recurrence enforcement runs.

## Corrective actions
### Prevention
- Keep recurring-blocker enforcement in worker run path before selecting subsequent tasks.

### Detection
- Alert when blocker_count=2 log appears without corresponding blocked transition.

### Recovery
- Set task status=blocked with explicit dependency and continue with next runnable task in same run.

## Current status
- State: open
- Last updated: {stamp}
"""
    if not dry_run:
        path.write_text(md + block, encoding='utf-8')
    return iid


def append_task_log(path: Path, task_id: int, incident_id: str, blocker: str, dependency: str, dry_run: bool) -> str:
    ts = now_iso()
    line = (
        f"{ts} | T{task_id} | blocked | Recurring blocker_count=2 detected; incident={incident_id}; "
        f"dependency_required={dependency}. | status=blocked | blocker={blocker} | "
        f"next=Select next runnable task; resume after dependency is met."
    )
    if not dry_run:
        with path.open('a', encoding='utf-8') as f:
            f.write(line + '\n')
    return line


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--task-id', type=int, required=True)
    ap.add_argument('--dependency', required=True)
    ap.add_argument('--tasks-json', default=str(DEFAULT_TASKS))
    ap.add_argument('--task-log', default=str(DEFAULT_LOG))
    ap.add_argument('--fivewhy', default=str(DEFAULT_5WHY))
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    task_log_path = Path(args.task_log)
    seq = blockers_for_task(args.task_id, task_log_path)
    if len(seq) < 2 or seq[-1] != seq[-2]:
        print('NO_ENFORCE reason=no_recurring_blocker')
        return 0
    blocker = seq[-1]

    tasks_path = Path(args.tasks_json)
    data = json.loads(tasks_path.read_text(encoding='utf-8'))
    tasks = (data.get('master') or {}).get('tasks') or []
    task = next((t for t in tasks if int(t.get('id', -1)) == args.task_id), None)
    if not task:
        print('NO_ENFORCE reason=task_not_found')
        return 0
    if task.get('status') in {'done', 'blocked'}:
        print(f"NO_ENFORCE reason=task_status_{task.get('status')}")
        return 0

    incident_id = append_incident(Path(args.fivewhy), args.task_id, blocker, args.dependency, args.dry_run)

    ts_ms = now_ms()
    task['status'] = 'blocked'
    task['updatedAtMs'] = ts_ms
    task['blockedAtMs'] = ts_ms
    task['blocker'] = blocker
    task['blockerDetails'] = f'dependency_required={args.dependency}; incident={incident_id}'

    if not args.dry_run:
        tasks_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    line = append_task_log(task_log_path, args.task_id, incident_id, blocker, args.dependency, args.dry_run)
    mode = 'DRY_RUN' if args.dry_run else 'ENFORCED'
    print(f'{mode} task=T{args.task_id} incident={incident_id} blocker={blocker}')
    print(line)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
