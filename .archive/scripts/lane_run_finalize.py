#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TASKS = ROOT / '.taskmaster/tasks/tasks.json'
RUNMAP = ROOT / 'data/lane-runtime/run_task_map.jsonl'
TASK_LOG_APPEND = ROOT / 'scripts/task_log_append.py'
LEASES = ROOT / 'data/lane-runtime/leases.json'


def read_tasks():
    return json.loads(TASKS.read_text(encoding='utf-8'))


def write_tasks(obj):
    TASKS.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def now_ms() -> int:
    return int(time.time() * 1000)


def iter_map():
    if not RUNMAP.exists():
        return []
    out = []
    for ln in RUNMAP.read_text(encoding='utf-8', errors='replace').splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            o = json.loads(ln)
        except Exception:
            continue
        if isinstance(o, dict):
            out.append(o)
    return out


def append_map(evt):
    RUNMAP.parent.mkdir(parents=True, exist_ok=True)
    with RUNMAP.open('a', encoding='utf-8') as f:
        f.write(json.dumps(evt, ensure_ascii=False) + '\n')


def release_lane_lease(task_id: int, run_id: str | None = None):
    obj = load_json(LEASES, {'items': []})
    items = obj.get('items') if isinstance(obj, dict) else []
    if not isinstance(items, list):
        return
    now = now_ms()
    lane = f'T{task_id}'
    changed = False
    for it in items:
        if not isinstance(it, dict):
            continue
        lp = str(it.get('lanePath') or '')
        if lp != lane and not lp.startswith(lane + '/'):
            continue
        if run_id and str(it.get('runId') or '') not in {run_id, ''}:
            continue
        it['status'] = 'released'
        it['releasedAtMs'] = now
        it['expiresAtMs'] = now
        changed = True
    if changed:
        LEASES.parent.mkdir(parents=True, exist_ok=True)
        LEASES.write_text(json.dumps({'items': items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--up-to-ms', type=int, required=False)
    ap.add_argument('--run-id', type=str, required=False)
    args = ap.parse_args()

    up_to = args.up_to_ms if args.up_to_ms is not None else int(time.time() * 1000)
    run_filter = (args.run_id or '').strip() or None
    maps = iter_map()

    # Idempotence: once a claimed (runId, taskId) pair has been finalized,
    # never finalize/log it again on later sweeps.
    finalized_keys = set()
    for m in maps:
        state = str(m.get('state') or '')
        if not state.startswith('finalized_'):
            continue
        rid = m.get('runId')
        tid = m.get('taskId')
        try:
            tid = int(tid)
        except Exception:
            continue
        finalized_keys.add((rid, tid))

    candidates = []
    seen = set()
    for m in maps:
        if m.get('state') != 'claimed_started':
            continue
        ts = m.get('tsMs')
        tid = m.get('taskId')
        run_id = m.get('runId')
        if run_filter and str(run_id or '') != run_filter:
            continue
        try:
            ts = int(ts)
            tid = int(tid)
        except Exception:
            continue
        if ts > up_to:
            continue
        key = (run_id, tid)
        if key in seen or key in finalized_keys:
            continue
        seen.add(key)
        candidates.append((ts, run_id, tid, m.get('lanePath') or f'T{tid}'))

    if not candidates:
        print(json.dumps({'ok': True, 'finalizedReleased': 0}))
        return 0

    obj = read_tasks()
    tasks = (obj.get('master') or {}).get('tasks') or []
    now = now_ms()
    finalized = 0

    for _, run_id, tid, lane in sorted(candidates):
        t = next((x for x in tasks if isinstance(x, dict) and int(x.get('id') or -1) == tid), None)
        if not isinstance(t, dict):
            continue
        if str(t.get('status') or '') != 'in-progress':
            continue

        # Release ownership at cycle end; avoid governance auto-block churn.
        t['updatedAtMs'] = now
        t['laneCycleFinalizedAtMs'] = now
        finalized += 1
        append_map({
            'tsMs': now,
            'runId': run_id,
            'taskId': tid,
            'lanePath': lane,
            'state': 'finalized_released',
            'source': 'lane_run_finalize',
        })
        release_lane_lease(task_id=tid, run_id=run_id)

        subprocess.run([
            'python3', str(TASK_LOG_APPEND),
            '--task-id', str(tid),
            '--action', 'cycle_end_released',
            '--evidence', 'Lane cycle finalized: lease released; task kept in-progress for next runnable turn.',
            '--status', 'in-progress',
            '--run-id', str(run_id or ''),
            '--lane-path', str(lane),
            '--next-step', 'Continue task on next worker cycle or transition via normal acceptance path.',
            '--reason-code', 'lane_cycle_end_release',
            '--phase', 'phase4',
        ], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)

    if finalized:
        write_tasks(obj)
    print(json.dumps({'ok': True, 'finalizedReleased': finalized}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
