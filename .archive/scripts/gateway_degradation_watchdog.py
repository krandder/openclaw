#!/usr/bin/env python3
"""Detect sustained OpenClaw gateway degradation and self-heal with controlled restart.

Signals (journalctl over a lookback window):
- timeout errors
- ws handshake/connect failures

Behavior:
- If both total error count and per-signal thresholds are exceeded and cooldown elapsed,
  optionally restart gateway (unless --dry-run).
- Persist state in data/gateway_watchdog_state.json to enforce cooldown.
- Emit one-line JSON summary for deterministic cron/systemd consumption.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
STATE_PATH = ROOT / 'data' / 'gateway_watchdog_state.json'
SERVICE = 'openclaw-gateway.service'

TIMEOUT_PATTERNS = (
    'timed out',
    'timeout',
    'rpc probe failed',
)
HANDSHAKE_PATTERNS = (
    'handshake',
    'websocket',
    'ws',
    'gateway closed',
    'unauthorized',
)
HANDSHAKE_ERROR_HINTS = (
    'error',
    'failed',
    'timeout',
    'closed',
    'unauthorized',
)


def now_ms() -> int:
    return int(time.time() * 1000)


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except Exception:
            pass
    return {
        'lastRestartAtMs': 0,
        'lastDecision': 'init',
        'lastReason': '',
        'lastCounts': {},
        'updatedAtMs': 0,
    }


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')


def journal_lines(since_minutes: int, limit: int) -> list[str]:
    cmd = [
        'journalctl', '--user', '-u', SERVICE,
        '--since', f'-{since_minutes} min',
        '--no-pager', '-n', str(limit), '-o', 'cat'
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
    if p.returncode != 0:
        return []
    return [ln.strip().lower() for ln in p.stdout.splitlines() if ln.strip()]


def count_matches(lines: list[str], patterns: tuple[str, ...], *, require_hints: tuple[str, ...] | None = None) -> int:
    count = 0
    for ln in lines:
        if not any(p in ln for p in patterns):
            continue
        if require_hints and not any(h in ln for h in require_hints):
            continue
        count += 1
    return count


def restart_gateway() -> tuple[bool, str]:
    cmd = ['systemctl', '--user', 'restart', SERVICE]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if p.returncode == 0:
        return True, 'restarted'
    return False, (p.stderr or p.stdout or 'restart_failed').strip()[:300]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--since-minutes', type=int, default=15)
    ap.add_argument('--journal-lines', type=int, default=1000)
    ap.add_argument('--min-total-errors', type=int, default=8)
    ap.add_argument('--min-timeout-errors', type=int, default=4)
    ap.add_argument('--min-handshake-errors', type=int, default=3)
    ap.add_argument('--cooldown-minutes', type=int, default=30)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    lines = journal_lines(args.since_minutes, args.journal_lines)
    timeout_count = count_matches(lines, TIMEOUT_PATTERNS)
    handshake_count = count_matches(lines, HANDSHAKE_PATTERNS, require_hints=HANDSHAKE_ERROR_HINTS)
    total = timeout_count + handshake_count

    state = load_state()
    last_restart = int(state.get('lastRestartAtMs') or 0)
    cooldown_ms = max(1, args.cooldown_minutes) * 60 * 1000
    in_cooldown = (now_ms() - last_restart) < cooldown_ms

    should_restart = (
        total >= args.min_total_errors
        and timeout_count >= args.min_timeout_errors
        and handshake_count >= args.min_handshake_errors
        and not in_cooldown
    )

    decision = 'observe'
    reason = 'below_threshold'

    if should_restart:
        if args.dry_run:
            decision = 'would_restart'
            reason = 'threshold_exceeded_dry_run'
        else:
            ok, note = restart_gateway()
            decision = 'restarted' if ok else 'restart_failed'
            reason = note
            if ok:
                state['lastRestartAtMs'] = now_ms()

    elif in_cooldown and total >= args.min_total_errors:
        decision = 'cooldown_skip'
        reason = 'threshold_exceeded_but_cooldown_active'

    state.update({
        'lastDecision': decision,
        'lastReason': reason,
        'lastCounts': {
            'timeout': timeout_count,
            'handshake': handshake_count,
            'total': total,
            'windowMinutes': args.since_minutes,
        },
        'updatedAtMs': now_ms(),
    })
    save_state(state)

    print(json.dumps({
        'decision': decision,
        'reason': reason,
        'counts': state['lastCounts'],
        'cooldownActive': in_cooldown,
        'lastRestartAtMs': state.get('lastRestartAtMs', 0),
    }, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
