#!/usr/bin/env python3
"""Auto-degrade cron jobs after repeated failures.

Policy (T150):
- If state.consecutiveErrors >= --error-threshold (default 3)
- And payload.kind == agentTurn
Then:
- Replace payload.message with a minimal diagnostic wrapper (single-line probe)
- Increase payload.timeoutSeconds to at least --degraded-timeout-seconds (default 180)
- Stamp payload._autoDegrade metadata for traceability

Use --check for lint/preview, --apply to persist changes.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

DEFAULT_JOBS = Path('/home/ubuntu/.openclaw/cron/jobs.json')


def _minimal_message(job_id: str, name: str) -> str:
    safe_name = (name or job_id).replace('\n', ' ')[:120]
    return (
        f"[AUTO-DEGRADE] cron job {safe_name} ({job_id}) hit repeated errors. "
        "Run a minimal health response and return exactly NO_REPLY unless there is a blocker."
    )


def load_jobs(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('jobs'), list):
        raise ValueError('invalid jobs.json format: missing jobs[]')
    return data


def normalize_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def maybe_degrade_job(job: dict[str, Any], threshold: int, degraded_timeout: int) -> dict[str, Any] | None:
    state = job.get('state') if isinstance(job.get('state'), dict) else {}
    payload = job.get('payload') if isinstance(job.get('payload'), dict) else {}
    if payload.get('kind') != 'agentTurn':
        return None

    consecutive_errors = normalize_int(state.get('consecutiveErrors'), 0)
    if consecutive_errors < threshold:
        return None

    current_timeout = normalize_int(payload.get('timeoutSeconds'), 0)
    new_timeout = max(current_timeout, degraded_timeout)

    updated = {
        **payload,
        'message': _minimal_message(str(job.get('id') or ''), str(job.get('name') or '')),
        'timeoutSeconds': new_timeout,
        '_autoDegrade': {
            'active': True,
            'reason': f'consecutiveErrors>={threshold}',
            'appliedAtMs': int(time.time() * 1000),
            'observedConsecutiveErrors': consecutive_errors,
        },
    }
    return {
        'id': str(job.get('id') or ''),
        'name': str(job.get('name') or ''),
        'previousTimeoutSeconds': payload.get('timeoutSeconds'),
        'newTimeoutSeconds': new_timeout,
        'consecutiveErrors': consecutive_errors,
        'payload': updated,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description='Auto-degrade repeated-failure cron jobs')
    ap.add_argument('--jobs', default=str(DEFAULT_JOBS))
    ap.add_argument('--error-threshold', type=int, default=3)
    ap.add_argument('--degraded-timeout-seconds', type=int, default=180)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    if args.check and args.apply:
        raise SystemExit('use only one mode: --check OR --apply')

    path = Path(args.jobs)
    data = load_jobs(path)
    jobs = data.get('jobs') or []

    proposed = []
    for idx, job in enumerate(jobs):
        if not isinstance(job, dict):
            continue
        change = maybe_degrade_job(job, args.error_threshold, args.degraded_timeout_seconds)
        if not change:
            continue
        proposed.append(change)
        if args.apply:
            jobs[idx]['payload'] = change['payload']

    if not proposed:
        print('NO_REPLY')
        return 0

    for c in proposed:
        print(
            f"AUTO_DEGRADE id={c['id']} name={c['name']} consecutiveErrors={c['consecutiveErrors']} "
            f"timeout={c['previousTimeoutSeconds']}->{c['newTimeoutSeconds']}"
        )

    if args.apply:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
