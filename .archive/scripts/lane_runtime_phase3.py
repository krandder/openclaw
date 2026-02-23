#!/usr/bin/env python3
"""Phase 3 runtime controls: recursive lanes + guarded authority transition."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
DATA = ROOT / 'data/lane-runtime'
CONTROL = DATA / 'control.json'
LEASES = DATA / 'leases.json'
REPLAY = DATA / 'replay_keys.json'


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def cmd_lane_meta(args: argparse.Namespace) -> int:
    parent = (args.parent_lane_path or '').strip() or None
    lane_path = f"T{int(args.task_id)}" if not parent else f"{parent}/{int(args.child_index)}"
    out = {
        'taskId': int(args.task_id),
        'lanePath': lane_path,
        'parentLanePath': parent,
        'depth': int(args.depth),
        'ownerSessionKey': str(args.owner_session_key or '').strip() or None,
        'runId': str(args.run_id or '').strip() or None,
        'contractRef': str(args.contract_ref or '').strip() or None,
        'phase': 'phase3',
        'ts': now_iso(),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_validate_context(args: argparse.Namespace) -> int:
    links = [x.strip() for x in (args.artifact_link or []) if str(x).strip()]
    missing = []
    if not str(args.task_summary or '').strip():
        missing.append('task_summary')
    if not str(args.dependency_snapshot or '').strip():
        missing.append('dependency_snapshot')
    if not str(args.acceptance_contract or '').strip():
        missing.append('acceptance_contract')
    if not links:
        missing.append('artifact_link')
    out = {
        'ok': len(missing) == 0,
        'missing': missing,
        'reasonCode': None if not missing else 'context_bundle_incomplete',
        'policy': 'cold_context_required',
        'ts': now_iso(),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out['ok'] else 2


def cmd_lease_heartbeat(args: argparse.Namespace) -> int:
    d = read_json(LEASES, {'items': []})
    items = d.get('items') if isinstance(d, dict) else []
    if not isinstance(items, list):
        items = []
    path = str(args.lane_path)
    ttl_sec = int(args.ttl_sec)
    t = now_ms()
    exp = t + ttl_sec * 1000
    found = None
    for it in items:
        if isinstance(it, dict) and it.get('lanePath') == path:
            found = it
            break
    if found is None:
        found = {'lanePath': path, 'createdAtMs': t}
        items.append(found)
    found['ownerSessionKey'] = str(args.owner_session_key or '').strip() or None
    found['lastHeartbeatAtMs'] = t
    found['expiresAtMs'] = exp
    found['status'] = 'active'
    write_json(LEASES, {'items': items})
    print(json.dumps({'ok': True, 'lanePath': path, 'expiresAtMs': exp}, ensure_ascii=False))
    return 0


def cmd_reclaim_stale(args: argparse.Namespace) -> int:
    grace_sec = int(args.grace_sec)
    t = now_ms()
    d = read_json(LEASES, {'items': []})
    items = d.get('items') if isinstance(d, dict) else []
    if not isinstance(items, list):
        items = []
    reclaimed = []
    for it in items:
        if not isinstance(it, dict):
            continue
        exp = it.get('expiresAtMs')
        try:
            exp = int(exp)
        except Exception:
            continue
        if t > (exp + grace_sec * 1000):
            it['status'] = 'stale_reclaimed'
            it['reclaimedAtMs'] = t
            reclaimed.append(it.get('lanePath'))
    write_json(LEASES, {'items': items})
    print(json.dumps({'ok': True, 'reclaimed': reclaimed, 'count': len(reclaimed)}, ensure_ascii=False))
    return 0


def cmd_idempotency(args: argparse.Namespace) -> int:
    payload = str(args.key_material or '').strip()
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    d = read_json(REPLAY, {'keys': []})
    keys = d.get('keys') if isinstance(d, dict) else []
    if not isinstance(keys, list):
        keys = []
    seen = digest in keys
    if not seen:
        keys.append(digest)
        keys = keys[-5000:]
        write_json(REPLAY, {'keys': keys})
    print(json.dumps({'ok': True, 'seenBefore': seen, 'replayKey': digest}, ensure_ascii=False))
    return 0


def cmd_control(args: argparse.Namespace) -> int:
    c = read_json(CONTROL, {})
    if not isinstance(c, dict):
        c = {}
    action = args.action
    if action == 'pause':
        c['dispatcherPaused'] = True
    elif action == 'resume':
        c['dispatcherPaused'] = False
    elif action == 'fallback':
        c['forceLegacyFallback'] = True
    elif action == 'clear-fallback':
        c['forceLegacyFallback'] = False
    elif action == 'quarantine':
        lanes = c.get('quarantinedLanes') if isinstance(c.get('quarantinedLanes'), list) else []
        lp = str(args.lane_path or '').strip()
        if lp and lp not in lanes:
            lanes.append(lp)
        c['quarantinedLanes'] = lanes
    elif action == 'unquarantine':
        lanes = c.get('quarantinedLanes') if isinstance(c.get('quarantinedLanes'), list) else []
        lp = str(args.lane_path or '').strip()
        c['quarantinedLanes'] = [x for x in lanes if x != lp]
    c['updatedAt'] = now_iso()
    write_json(CONTROL, c)
    print(json.dumps({'ok': True, 'control': c}, ensure_ascii=False))
    return 0


def cmd_readiness(_: argparse.Namespace) -> int:
    c = read_json(CONTROL, {})
    l = read_json(LEASES, {'items': []})
    items = l.get('items') if isinstance(l, dict) else []
    if not isinstance(items, list):
        items = []
    active = [x for x in items if isinstance(x, dict) and x.get('status') == 'active']
    stale = [x for x in items if isinstance(x, dict) and x.get('status') == 'stale_reclaimed']
    out = {
        'ts': now_iso(),
        'control': {
            'dispatcherPaused': bool(c.get('dispatcherPaused')),
            'forceLegacyFallback': bool(c.get('forceLegacyFallback')),
            'quarantinedLanes': c.get('quarantinedLanes') if isinstance(c.get('quarantinedLanes'), list) else [],
        },
        'leases': {'active': len(active), 'staleReclaimed': len(stale)},
        'authorityStage': 'phase3_guarded',
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='Phase 3 controls')
    sp = ap.add_subparsers(dest='cmd', required=True)

    p1 = sp.add_parser('lane-meta')
    p1.add_argument('--task-id', type=int, required=True)
    p1.add_argument('--depth', type=int, default=1)
    p1.add_argument('--parent-lane-path')
    p1.add_argument('--child-index', type=int, default=1)
    p1.add_argument('--owner-session-key')
    p1.add_argument('--run-id')
    p1.add_argument('--contract-ref')
    p1.set_defaults(func=cmd_lane_meta)

    p2 = sp.add_parser('validate-context')
    p2.add_argument('--task-summary')
    p2.add_argument('--dependency-snapshot')
    p2.add_argument('--acceptance-contract')
    p2.add_argument('--artifact-link', action='append')
    p2.set_defaults(func=cmd_validate_context)

    p3 = sp.add_parser('lease-heartbeat')
    p3.add_argument('--lane-path', required=True)
    p3.add_argument('--owner-session-key')
    p3.add_argument('--ttl-sec', type=int, default=600)
    p3.set_defaults(func=cmd_lease_heartbeat)

    p4 = sp.add_parser('reclaim-stale')
    p4.add_argument('--grace-sec', type=int, default=120)
    p4.set_defaults(func=cmd_reclaim_stale)

    p5 = sp.add_parser('idempotency-check')
    p5.add_argument('--key-material', required=True)
    p5.set_defaults(func=cmd_idempotency)

    p6 = sp.add_parser('control')
    p6.add_argument('--action', choices=['pause', 'resume', 'fallback', 'clear-fallback', 'quarantine', 'unquarantine'], required=True)
    p6.add_argument('--lane-path')
    p6.set_defaults(func=cmd_control)

    p7 = sp.add_parser('readiness-report')
    p7.set_defaults(func=cmd_readiness)

    args = ap.parse_args()
    return int(args.func(args))


if __name__ == '__main__':
    raise SystemExit(main())
