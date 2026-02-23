#!/usr/bin/env python3
"""Phase 4 audit: lane claims vs task status consistency.

Audit-only by default. Optional --apply can auto-correct safe transitions:
- pending -> in-progress when active lease exists
- in-progress -> pending when no active lease exists
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TASKS = ROOT / '.taskmaster/tasks/tasks.json'
LEASES = ROOT / 'data/lane-runtime/leases.json'
PAUSE_NEW_TASKS_JSON = ROOT / 'data/control/pause_new_tasks.json'


def now_ms() -> int:
    return int(time.time() * 1000)


def pause_new_tasks_enabled() -> bool:
    try:
        obj = load_json(PAUSE_NEW_TASKS_JSON, {})
        if isinstance(obj, dict):
            return bool(obj.get('pauseNewTasks', False))
    except Exception:
        pass
    return False


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def _release_claim(task_id: int) -> bool:
    obj = load_json(LEASES, {'items': []})
    items = obj.get('items') if isinstance(obj, dict) else []
    if not isinstance(items, list):
        return False

    now = now_ms()
    needle = f'T{int(task_id)}'
    changed = False
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get('status') or '') != 'active':
            continue
        lp = str(it.get('lanePath') or '')
        if lp != needle and not lp.startswith(needle + '/'):
            continue
        it['status'] = 'released'
        it['releasedAtMs'] = now
        it['expiresAtMs'] = now
        changed = True

    if changed:
        LEASES.write_text(json.dumps({'items': items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return changed


def active_claimed_task_ids() -> set[int]:
    now = now_ms()
    obj = load_json(LEASES, {'items': []})
    out: set[int] = set()
    items = obj.get('items') if isinstance(obj, dict) else []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get('status') or '') != 'active':
            continue
        exp = it.get('expiresAtMs')
        try:
            exp_i = int(exp) if exp is not None else 0
        except Exception:
            exp_i = 0
        if exp_i and exp_i < now:
            continue
        lp = str(it.get('lanePath') or '')
        if not lp.startswith('T'):
            continue
        head = lp.split('/')[0]
        try:
            tid = int(head[1:])
        except Exception:
            continue
        out.add(tid)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='Audit lane claim/status consistency')
    ap.add_argument('--apply', action='store_true', help='apply safe auto-corrections')
    args = ap.parse_args()

    data = load_json(TASKS, {})
    tasks = (data.get('master') or {}).get('tasks') or []
    if not isinstance(tasks, list):
        print(json.dumps({'ok': False, 'error': 'invalid_tasks'}))
        return 1

    claimed = active_claimed_task_ids()
    mismatches = []
    changed = []
    now = now_ms()

    paused = pause_new_tasks_enabled()

    for t in tasks:
        if not isinstance(t, dict) or not isinstance(t.get('id'), int):
            continue
        tid = int(t['id'])
        st = str(t.get('status') or 'pending')
        has_claim = tid in claimed

        if st == 'pending' and has_claim:
            mismatches.append({'taskId': tid, 'status': st, 'claim': True, 'type': 'claim_without_inprogress'})
            if args.apply and not paused:
                t['status'] = 'in-progress'
                t['updatedAtMs'] = now
                t.setdefault('startedAtMs', now)
                changed.append({'taskId': tid, 'from': 'pending', 'to': 'in-progress'})
        elif st == 'in-progress' and not has_claim:
            mismatches.append({'taskId': tid, 'status': st, 'claim': False, 'type': 'inprogress_without_claim'})
            if args.apply:
                t['status'] = 'pending'
                t['updatedAtMs'] = now
                changed.append({'taskId': tid, 'from': 'in-progress', 'to': 'pending'})
        elif st in {'done', 'blocked', 'backlog'} and has_claim:
            mismatches.append({'taskId': tid, 'status': st, 'claim': True, 'type': 'claim_on_terminal_status'})
            if args.apply and _release_claim(tid):
                changed.append({'taskId': tid, 'from': st, 'to': st, 'lease': 'released'})

    if args.apply and changed:
        TASKS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    out = {
        'ok': True,
        'apply': bool(args.apply),
        'pauseNewTasks': bool(paused),
        'claimedCount': len(claimed),
        'mismatchCount': len(mismatches),
        'mismatches': mismatches[:100],
        'changed': changed[:100],
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
