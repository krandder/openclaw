#!/usr/bin/env python3
"""Minimal reproducible unit check for dashboard cron visualization + incident timeline.

Deterministic, read-only verification against exported dashboard state.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
STATE = ROOT / 'data/task-dashboard/state.json'


def parse_incident_headings(text: str) -> list[str]:
    lines = [ln.strip() for ln in text.splitlines()]
    hs: list[str] = []
    for ln in lines:
        if not ln:
            continue
        if ln.startswith('### '):
            hs.append(ln[4:].strip())
        elif re.match(r'^\d+\)\s+', ln):
            hs.append(re.sub(r'^\d+\)\s+', '', ln).strip())
    return hs


def main() -> int:
    if not STATE.exists():
        print(f'FAIL state_missing path={STATE}')
        return 1
    try:
        s = json.loads(STATE.read_text(encoding='utf-8'))
    except Exception as e:
        print(f'FAIL state_parse_error err={e}')
        return 1

    cron_jobs = s.get('cronJobs') or []
    incidents_obj = s.get('incidents')
    if isinstance(incidents_obj, list):
        incidents_raw = '\n'.join(str(x) for x in incidents_obj if x is not None).strip()
    elif isinstance(incidents_obj, dict):
        incidents_raw = json.dumps(incidents_obj, ensure_ascii=False, sort_keys=True)
    else:
        incidents_raw = str(incidents_obj or '').strip()
    headings = parse_incident_headings(incidents_raw)

    if not cron_jobs:
        print('FAIL cron_jobs_empty')
        return 1
    if not incidents_raw:
        print('FAIL incidents_empty')
        return 1

    # Deterministic lightweight metrics for evidence.
    active = sum(1 for j in cron_jobs if (j.get('status') or '').lower() == 'running')
    errs = sum(1 for j in cron_jobs if int(j.get('consecutiveErrors') or 0) > 0)
    first_job = (cron_jobs[0].get('name') or cron_jobs[0].get('id') or 'unknown').strip()

    print(
        f"OK cron_jobs={len(cron_jobs)} active={active} with_errors={errs} "
        f"incidents_chars={len(incidents_raw)} incident_headings={len(headings)} first_job={first_job}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
