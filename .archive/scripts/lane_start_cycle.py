#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TASKS = ROOT / '.taskmaster/tasks/tasks.json'
LEASES = ROOT / 'data/lane-runtime/leases.json'
RUNMAP = ROOT / 'data/lane-runtime/run_task_map.jsonl'
TASK_LOG_APPEND = ROOT / 'scripts/task_log_append.py'
AGENT_MAP_UPDATE = ROOT / 'scripts/agent_map_update.py'
LANE_FINALIZER = ROOT / 'scripts/lane_run_finalize.py'
LANE_FINALIZE_WATCH = ROOT / 'scripts/lane_finalize_watch.py'
ORCH_SESSIONS = Path('/home/ubuntu/.openclaw/agents/orchestrator/sessions')
WORKER_JOB_ID = 'a79546d4-b303-4bf5-938b-b972a6b2ebeb'
PAUSE_NEW_TASKS_JSON = ROOT / 'data/control/pause_new_tasks.json'


def now_ms() -> int:
    return int(time.time() * 1000)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def pause_new_tasks_enabled() -> bool:
    try:
        obj = load_json(PAUSE_NEW_TASKS_JSON, {})
        if isinstance(obj, dict):
            return bool(obj.get('pauseNewTasks', False))
    except Exception:
        pass
    return False


def _append_task_log(*, task_id: int, action: str, evidence: str, status: str | None, run_id: str | None, lane_path: str | None, owner_session_key: str | None, reason_code: str | None = None) -> None:
    if not TASK_LOG_APPEND.exists():
        return
    cmd = [
        'python3',
        str(TASK_LOG_APPEND),
        '--task-id',
        str(task_id),
        '--action',
        action,
        '--evidence',
        evidence,
    ]
    if status:
        cmd += ['--status', status]
    if run_id:
        cmd += ['--run-id', run_id]
    if lane_path:
        cmd += ['--lane-path', lane_path]
    if owner_session_key:
        cmd += ['--owner-session-key', owner_session_key]
    if reason_code:
        cmd += ['--reason-code', reason_code]
    cmd += ['--phase', 'phase4', '--next', 'Execute the next task step.']
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def _resolve_worker_run_from_cron_runs(trigger_ms: int, timeout_sec: int = 30) -> dict[str, Any] | None:
    """Resolve authoritative worker run record from `openclaw cron runs --id ...`.

    We intentionally avoid transcript mtime scanning because it can bind unrelated active sessions.
    """
    deadline = time.time() + max(1, int(timeout_sec))
    best: dict[str, Any] | None = None
    while time.time() < deadline:
        try:
            cp = subprocess.run(
                ['openclaw', 'cron', 'runs', '--id', WORKER_JOB_ID],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=20,
                check=False,
            )
            if cp.returncode == 0 and (cp.stdout or '').strip():
                payload = json.loads(cp.stdout)
                entries = payload.get('entries') if isinstance(payload, dict) else None
                if isinstance(entries, list):
                    candidates: list[dict[str, Any]] = []
                    for e in entries:
                        if not isinstance(e, dict):
                            continue
                        sid = str(e.get('sessionId') or '').strip()
                        if not sid:
                            continue
                        try:
                            run_at = int(e.get('runAtMs') or 0)
                            ts = int(e.get('ts') or 0)
                        except Exception:
                            continue
                        # Match this trigger window; allow small clock skew.
                        if run_at >= int(trigger_ms) - 5_000:
                            x = dict(e)
                            x['_runAtMs'] = run_at
                            x['_ts'] = ts
                            candidates.append(x)
                    if candidates:
                        candidates.sort(key=lambda x: (int(x.get('_runAtMs') or 0), int(x.get('_ts') or 0)), reverse=True)
                        best = candidates[0]
                        # Prefer completed run record if available.
                        if str(best.get('action') or '') == 'finished':
                            return best
        except Exception:
            pass
        time.sleep(1)
    return best


def main() -> int:
    ap = argparse.ArgumentParser(description='Claim lane and start one pending task')
    ap.add_argument('--task-id', required=True, type=int)
    ap.add_argument('--owner-session-key', default='manual-claim')
    ap.add_argument('--ttl-sec', type=int, default=600)
    ap.add_argument('--no-spawn', action='store_true', help='Do not trigger worker run (claim/start only)')
    ap.add_argument('--finalize-after-spawn', action='store_true')
    args = ap.parse_args()

    if pause_new_tasks_enabled():
        # Policy pause should be a soft skip, not a task-level failure/block.
        print(json.dumps({'ok': True, 'skipped': True, 'reason': 'pause_new_tasks_enabled', 'taskId': int(args.task_id)}))
        return 0

    task_id = int(args.task_id)
    now = now_ms()
    run_id = f'manual-{task_id}-{now}'

    data = load_json(TASKS, {})
    tasks = (data.get('master') or {}).get('tasks') or []
    if not isinstance(tasks, list):
        print(json.dumps({'ok': False, 'error': 'invalid_tasks'}))
        return 1

    t = next((x for x in tasks if isinstance(x, dict) and int(x.get('id') or -1) == task_id), None)
    if not isinstance(t, dict):
        print(json.dumps({'ok': False, 'error': 'task_not_found', 'taskId': task_id}))
        return 1

    if str(t.get('status') or '') != 'pending':
        print(json.dumps({'ok': False, 'error': 'task_not_pending', 'taskId': task_id, 'status': t.get('status')}))
        return 1

    # deps gate
    byid = {int(x.get('id')): x for x in tasks if isinstance(x, dict) and isinstance(x.get('id'), int)}
    deps = t.get('dependsOn') if isinstance(t.get('dependsOn'), list) else (t.get('dependencies') if isinstance(t.get('dependencies'), list) else [])
    for d in deps:
        try:
            did = int(d)
        except Exception:
            print(json.dumps({'ok': False, 'error': 'invalid_dependency', 'taskId': task_id}))
            return 1
        dt = byid.get(did)
        if not isinstance(dt, dict) or str(dt.get('status') or '') != 'done':
            print(json.dumps({'ok': False, 'error': 'dependency_not_done', 'taskId': task_id, 'dependency': did, 'dependencyStatus': (dt or {}).get('status')}))
            return 1

    # claim lease
    leases = load_json(LEASES, {'items': []})
    items = leases.get('items') if isinstance(leases, dict) else []
    if not isinstance(items, list):
        items = []
    lane_path = f'T{task_id}'
    found = None
    for it in items:
        if isinstance(it, dict) and str(it.get('lanePath') or '') == lane_path:
            found = it
            break
    if found is None:
        found = {'lanePath': lane_path, 'createdAtMs': now}
        items.append(found)
    found['status'] = 'active'
    found['ownerSessionKey'] = str(args.owner_session_key or '').strip() or 'manual-claim'
    found['runId'] = run_id
    found['lastHeartbeatAtMs'] = now
    found['expiresAtMs'] = now + int(args.ttl_sec) * 1000
    LEASES.parent.mkdir(parents=True, exist_ok=True)
    LEASES.write_text(json.dumps({'items': items}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # start task
    t['status'] = 'in-progress'
    t['updatedAtMs'] = now
    if t.get('startedAtMs') is None:
        t['startedAtMs'] = now
    TASKS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    RUNMAP.parent.mkdir(parents=True, exist_ok=True)
    with RUNMAP.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'tsMs': now, 'runId': run_id, 'taskId': task_id, 'lanePath': lane_path, 'state': 'claimed_started', 'source': 'manual'}, ensure_ascii=False) + '\n')

    _append_task_log(
        task_id=task_id,
        action='lane_claimed_started',
        evidence='Manual lane_start_cycle claim and pending->in-progress transition.',
        status='in-progress',
        run_id=run_id,
        lane_path=lane_path,
        owner_session_key=str(args.owner_session_key or '').strip() or 'manual-claim',
        reason_code='lane_start_cycle',
    )

    spawned = None
    spawn_error = None
    session_file = ''
    if not args.no_spawn:
        try:
            trigger_ms = now_ms()
            cp = subprocess.run(
                ['openclaw', 'cron', 'run', WORKER_JOB_ID],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
            if cp.returncode != 0:
                spawn_error = (cp.stderr or cp.stdout or 'worker_run_failed')[:300]
            else:
                run_entry = _resolve_worker_run_from_cron_runs(trigger_ms, timeout_sec=40)
                if isinstance(run_entry, dict) and str(run_entry.get('sessionId') or '').strip():
                    sid = str(run_entry.get('sessionId')).strip()
                    skey = str(run_entry.get('sessionKey') or f'sessionId:{sid}').strip()
                    session_file = str(ORCH_SESSIONS / f'{sid}.jsonl')

                    # Allow session transcript file to materialize briefly.
                    for _ in range(20):
                        if Path(session_file).exists():
                            break
                        time.sleep(0.5)

                    spawned = {
                        'sessionId': sid,
                        'agent': 'orchestrator',
                        'sessionKey': skey,
                        'cronRunAtMs': run_entry.get('runAtMs'),
                    }
                    leases2 = load_json(LEASES, {'items': []})
                    items2 = leases2.get('items') if isinstance(leases2, dict) else []
                    if isinstance(items2, list):
                        for it in items2:
                            if isinstance(it, dict) and str(it.get('lanePath') or '') == lane_path:
                                it['ownerSessionKey'] = skey
                                it['lastHeartbeatAtMs'] = now_ms()
                        LEASES.write_text(json.dumps({'items': items2}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

                    if AGENT_MAP_UPDATE.exists():
                        subprocess.run([
                            'python3', str(AGENT_MAP_UPDATE),
                            '--task-id', str(task_id),
                            '--session-key', skey,
                            '--session-file', session_file,
                            '--label', f'T{task_id} orchestrator-worker',
                            '--agent-id', 'orchestrator',
                        ], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)

                    if LANE_FINALIZE_WATCH.exists() and Path(session_file).exists():
                        subprocess.Popen(
                            ['python3', str(LANE_FINALIZE_WATCH), '--run-id', run_id, '--session-file', session_file, '--idle-sec', '8', '--max-sec', '1800'],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                else:
                    spawn_error = 'worker_run_ok_but_cron_run_record_not_found'
        except Exception as e:
            spawn_error = str(e)[:300]

    finalized = None
    if args.finalize_after_spawn and LANE_FINALIZER.exists():
        try:
            fp = subprocess.run(
                ['python3', str(LANE_FINALIZER), '--up-to-ms', str(now_ms())],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False,
            )
            if fp.returncode == 0:
                rr = (fp.stdout or '').strip()
                try:
                    finalized = json.loads(rr)
                except Exception:
                    finalized = {'raw': rr}
            else:
                finalized = {'error': (fp.stderr or fp.stdout or 'finalizer_failed')[:240]}
        except Exception as e:
            finalized = {'error': str(e)[:240]}

    out = {'ok': True, 'taskId': task_id, 'from': 'pending', 'to': 'in-progress', 'runId': run_id, 'lanePath': lane_path}
    if spawned:
        out['spawned'] = spawned
        out['sessionFile'] = session_file
    if spawn_error:
        out['spawnError'] = spawn_error
    if finalized is not None:
        out['finalized'] = finalized

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
