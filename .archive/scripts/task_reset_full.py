#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TASKS = ROOT / '.taskmaster/tasks/tasks.json'
LEASES = ROOT / 'data/lane-runtime/leases.json'
AGENT_MAP = ROOT / 'data/task-dashboard/agent_map.json'
RUNMAP = ROOT / 'data/lane-runtime/run_task_map.jsonl'


def now_ms() -> int:
    return int(time.time() * 1000)


def read_json(path: Path, default: Any):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main() -> int:
    ap = argparse.ArgumentParser(description='Reset a task completely to pending and clean lane/session state')
    ap.add_argument('--task-id', type=int, required=True)
    ap.add_argument('--keep-session-files', action='store_true', help='Do not delete mapped session transcripts')
    ap.add_argument('--purge-runmap', action='store_true', help='Remove this task events from run_task_map.jsonl (default: keep + append reset marker)')
    args = ap.parse_args()

    task_id = int(args.task_id)
    tid_key = str(task_id)
    lane_prefix = f'T{task_id}'
    ts = now_ms()

    # 1) reset task state
    tasks_obj = read_json(TASKS, {})
    tasks = (tasks_obj.get('master') or {}).get('tasks') or []
    if not isinstance(tasks, list):
        print(json.dumps({'ok': False, 'error': 'invalid_tasks'}))
        return 1

    task = next((t for t in tasks if isinstance(t, dict) and int(t.get('id') or -1) == task_id), None)
    if not isinstance(task, dict):
        print(json.dumps({'ok': False, 'error': 'task_not_found', 'taskId': task_id}))
        return 1

    task['status'] = 'pending'
    task['updatedAtMs'] = ts
    # clear runtime/progress fields for clean restart
    for k in ('blocker', 'stuckReason', 'startedAtMs', 'completedAtMs'):
        if k in task:
            task.pop(k, None)
    write_json(TASKS, tasks_obj)

    # 2) remove lane leases for this task
    lease_removed = 0
    leases_obj = read_json(LEASES, {'items': []})
    items = leases_obj.get('items') if isinstance(leases_obj, dict) else []
    if isinstance(items, list):
        kept = []
        for it in items:
            lp = str((it or {}).get('lanePath') or '') if isinstance(it, dict) else ''
            if lp == lane_prefix or lp.startswith(lane_prefix + '/'):
                lease_removed += 1
                continue
            kept.append(it)
        leases_obj['items'] = kept
        write_json(LEASES, leases_obj)

    # 3) remove task->session mapping and optionally delete mapped files
    session_files_deleted = []
    mapped_sessions = []
    amap = read_json(AGENT_MAP, {})
    ent = amap.get(tid_key) if isinstance(amap, dict) else None
    if isinstance(ent, dict):
        # collect session files from latest + history
        sf = str(ent.get('sessionFile') or '').strip()
        if sf:
            mapped_sessions.append(sf)
        arr = ent.get('assignments') if isinstance(ent.get('assignments'), list) else []
        for a in arr:
            if not isinstance(a, dict):
                continue
            sfa = str(a.get('sessionFile') or '').strip()
            if sfa:
                mapped_sessions.append(sfa)

    # dedupe mapped files
    uniq_files = []
    seen = set()
    for p in mapped_sessions:
        if p in seen:
            continue
        seen.add(p)
        uniq_files.append(p)

    if isinstance(amap, dict) and tid_key in amap:
        amap.pop(tid_key, None)
        write_json(AGENT_MAP, amap)

    if not args.keep_session_files:
        for s in uniq_files:
            try:
                # safety allowlist
                if s.endswith('.jsonl') and '/.openclaw/agents/' in s and '/sessions/' in s and os.path.exists(s):
                    os.remove(s)
                    session_files_deleted.append(s)
            except Exception:
                continue

    # 4) run map handling
    runmap_purged = 0
    reset_marker_written = False
    if RUNMAP.exists():
        lines = RUNMAP.read_text(encoding='utf-8', errors='replace').splitlines()
        if args.purge_runmap:
            kept = []
            for ln in lines:
                try:
                    o = json.loads(ln)
                except Exception:
                    kept.append(ln)
                    continue
                if isinstance(o, dict) and int(o.get('taskId') or -1) == task_id:
                    runmap_purged += 1
                    continue
                kept.append(ln)
            RUNMAP.write_text(('\n'.join(kept) + ('\n' if kept else '')), encoding='utf-8')
        else:
            RUNMAP.parent.mkdir(parents=True, exist_ok=True)
            with RUNMAP.open('a', encoding='utf-8') as f:
                f.write(json.dumps({'tsMs': ts, 'taskId': task_id, 'lanePath': lane_prefix, 'state': 'manual_cleanup_reset_pending'}) + '\n')
                reset_marker_written = True

    out = {
        'ok': True,
        'taskId': task_id,
        'status': 'pending',
        'leaseRemoved': lease_removed,
        'mappingRemoved': True,
        'sessionFilesDeleted': session_files_deleted,
        'runmapPurged': runmap_purged,
        'resetMarkerWritten': reset_marker_written,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
