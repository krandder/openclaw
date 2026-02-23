#!/usr/bin/env python3
"""Phase 2 runtime controls (no authority mutation by default).

Provides:
- gate evaluation + kill-switch reasoning
- done-candidate lifecycle (parent acceptance/rejection)
- parent-first nonblocking question routing
- readiness report snapshot
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
STATE = ROOT / 'data/task-dashboard/state.json'
CANDIDATES = ROOT / 'data/lane-runtime/done_candidates.json'
QUESTIONS = ROOT / 'data/lane-runtime/questions.jsonl'


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def evaluate_gates() -> dict[str, Any]:
    s = read_json(STATE, {})
    wc = s.get('workerCadence') if isinstance(s, dict) else {}
    rec = s.get('shadowReconciliation') if isinstance(s, dict) else {}
    sl = s.get('shadowLanes') if isinstance(s, dict) else {}

    # Gate A: shadow invariants healthy
    inv = (sl.get('invariants') if isinstance(sl, dict) else {}) or {}
    violations = inv.get('violations') if isinstance(inv, dict) else []
    gate_a = isinstance(violations, list) and len(violations) == 0

    # Gate B: reconciliation healthy (aligned true or unknown when no picks)
    aligned = rec.get('aligned') if isinstance(rec, dict) else None
    gate_b = (aligned is True) or (aligned is None)

    # Gate C: worker cadence healthy
    gate_c = bool(isinstance(wc, dict) and not wc.get('stale') and not wc.get('runningTooLong') and not wc.get('overdueNext'))

    reasons = []
    if not gate_a:
        reasons.append('gateA_shadow_invariants_unhealthy')
    if not gate_b:
        reasons.append('gateB_reconciliation_mismatch')
    if not gate_c:
        reasons.append('gateC_worker_cadence_unhealthy')

    return {
        'ts': now_iso(),
        'gates': {
            'A_shadowInvariantsHealthy': gate_a,
            'B_reconciliationHealthy': gate_b,
            'C_workerCadenceHealthy': gate_c,
        },
        'allHealthy': gate_a and gate_b and gate_c,
        'killSwitch': not (gate_a and gate_b and gate_c),
        'reasonCodes': reasons,
    }


def cmd_eval(_: argparse.Namespace) -> int:
    print(json.dumps(evaluate_gates(), ensure_ascii=False))
    return 0


def cmd_propose_done(args: argparse.Namespace) -> int:
    data = read_json(CANDIDATES, {'items': []})
    items = data.get('items') if isinstance(data, dict) else None
    if not isinstance(items, list):
        items = []
    items.append({
        'taskId': int(args.task_id),
        'parentTaskId': int(args.parent_task_id),
        'state': 'done_candidate',
        'summary': str(args.summary or '').strip(),
        'createdAt': now_iso(),
        'updatedAt': now_iso(),
        'decision': None,
        'decisionReason': None,
    })
    write_json(CANDIDATES, {'items': items})
    print(json.dumps({'ok': True, 'taskId': int(args.task_id), 'state': 'done_candidate'}))
    return 0


def cmd_decide_done(args: argparse.Namespace) -> int:
    data = read_json(CANDIDATES, {'items': []})
    items = data.get('items') if isinstance(data, dict) else None
    if not isinstance(items, list):
        items = []
    target = None
    for it in reversed(items):
        if int(it.get('taskId') or -1) == int(args.task_id):
            target = it
            break
    if target is None:
        print(json.dumps({'ok': False, 'error': 'candidate_not_found'}))
        return 1

    decision = 'accept' if args.accept else 'reject'
    target['decision'] = decision
    target['decisionReason'] = str(args.reason or '').strip()
    target['updatedAt'] = now_iso()
    target['state'] = 'accepted' if args.accept else 'rejected'
    write_json(CANDIDATES, {'items': items})
    print(json.dumps({'ok': True, 'taskId': int(args.task_id), 'decision': decision}))
    return 0


def cmd_route_question(args: argparse.Namespace) -> int:
    rec = {
        'ts': now_iso(),
        'taskId': int(args.task_id),
        'parentTaskId': int(args.parent_task_id) if args.parent_task_id is not None else None,
        'question': str(args.question).strip(),
        'critical': bool(args.critical),
        'route': 'parent_first',
        'humanEscalation': bool(args.critical),
        'blocking': False,
    }
    QUESTIONS.parent.mkdir(parents=True, exist_ok=True)
    with QUESTIONS.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps({'ok': True, 'route': rec['route'], 'humanEscalation': rec['humanEscalation'], 'blocking': False}))
    return 0


def cmd_readiness(_: argparse.Namespace) -> int:
    gates = evaluate_gates()
    c = read_json(CANDIDATES, {'items': []})
    items = c.get('items') if isinstance(c, dict) else []
    if not isinstance(items, list):
        items = []
    open_candidates = [x for x in items if (x.get('state') in {'done_candidate'})]
    accepted = [x for x in items if (x.get('state') == 'accepted')]
    rejected = [x for x in items if (x.get('state') == 'rejected')]

    q_count = 0
    if QUESTIONS.exists():
        try:
            q_count = len([ln for ln in QUESTIONS.read_text(encoding='utf-8', errors='replace').splitlines() if ln.strip()])
        except Exception:
            q_count = 0

    out = {
        'ts': now_iso(),
        'goNoGo': 'GO' if gates.get('allHealthy') else 'NO_GO',
        'gates': gates,
        'doneCandidates': {
            'open': len(open_candidates),
            'accepted': len(accepted),
            'rejected': len(rejected),
        },
        'questionRouting': {
            'queued': q_count,
            'policy': 'parent_first_nonblocking',
        },
        'rollback': {
            'killSwitchEnv': 'LANE_CANARY_DISPATCH=0',
            'fallbackPolicy': 'legacy_task_picker',
        },
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='Phase 2 runtime controls')
    sp = ap.add_subparsers(dest='cmd', required=True)

    p1 = sp.add_parser('eval-gates')
    p1.set_defaults(func=cmd_eval)

    p2 = sp.add_parser('propose-done')
    p2.add_argument('--task-id', required=True, type=int)
    p2.add_argument('--parent-task-id', required=True, type=int)
    p2.add_argument('--summary', default='')
    p2.set_defaults(func=cmd_propose_done)

    p3 = sp.add_parser('decide-done')
    p3.add_argument('--task-id', required=True, type=int)
    g = p3.add_mutually_exclusive_group(required=True)
    g.add_argument('--accept', action='store_true')
    g.add_argument('--reject', action='store_true')
    p3.add_argument('--reason', default='')
    p3.set_defaults(func=cmd_decide_done)

    p4 = sp.add_parser('route-question')
    p4.add_argument('--task-id', required=True, type=int)
    p4.add_argument('--parent-task-id', type=int)
    p4.add_argument('--question', required=True)
    p4.add_argument('--critical', action='store_true')
    p4.set_defaults(func=cmd_route_question)

    p5 = sp.add_parser('readiness-report')
    p5.set_defaults(func=cmd_readiness)

    args = ap.parse_args()
    return int(args.func(args))


if __name__ == '__main__':
    raise SystemExit(main())
