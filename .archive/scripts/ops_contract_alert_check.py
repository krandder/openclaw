#!/usr/bin/env python3
"""Ops contract alert evaluator for dashboard state.

Reads data/task-dashboard/state.json and emits a single-line severity summary:
- NO_REPLY when everything is healthy
- WARN/CRIT line when contract checks are degraded
"""

from __future__ import annotations

import json
from pathlib import Path

STATE_PATH = Path('/home/ubuntu/.openclaw/workspace/data/task-dashboard/state.json')


def _load_ops_contract() -> dict:
    data = json.loads(STATE_PATH.read_text(encoding='utf-8'))
    oc = data.get('opsContract')
    if not isinstance(oc, dict):
        return {}
    return oc


def _severity(oc: dict) -> tuple[str, str]:
    missing_env = ((oc.get('requiredEnv') or {}).get('missing') or [])
    model_valid = bool((oc.get('modelMap') or {}).get('valid', False))
    fallback_valid = bool((oc.get('fallback') or {}).get('valid', False))
    pressure = (oc.get('rateLimitPressure') or {}).get('trendLevel') or 'UNKNOWN'

    reasons: list[str] = []
    if missing_env:
        reasons.append(f"missing_env={','.join(missing_env)}")
    if not model_valid:
        reasons.append('model_map_invalid')
    if not fallback_valid:
        reasons.append('fallback_invalid')

    severe_pressure = str(pressure).upper() in {'WARN', 'CRIT'}
    if severe_pressure:
        reasons.append(f'rate_limit_pressure={pressure}')

    if reasons:
        sev = 'CRIT' if missing_env or (not model_valid) or (not fallback_valid) else 'WARN'
        return sev, ';'.join(reasons)
    return 'OK', 'all_checks_green'


def main() -> int:
    try:
        oc = _load_ops_contract()
        if not oc:
            print('WARN ops_contract_missing')
            return 0
        sev, reason = _severity(oc)
        if sev == 'OK':
            print('NO_REPLY')
            return 0
        print(f'{sev} ops_contract {reason}')
        return 0
    except Exception as exc:
        print(f'CRIT ops_contract exception={type(exc).__name__}:{exc}')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
