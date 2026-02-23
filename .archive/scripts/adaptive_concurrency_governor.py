#!/usr/bin/env python3
"""Adaptive concurrency governor (normal/conservative) driven by rate-limit signals.

Purpose (T418):
- Detect recent provider quota/rate-limit pressure from local evidence.
- Switch between profiles:
  - normal: higher concurrency
  - conservative: reduced concurrency
- Recover gradually after clean windows to avoid oscillation.

This script is read/write local-state only; it does not mutate OpenClaw config directly.
A caller can consume the emitted recommendation and apply via controlled config workflow.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TASK_LOG = ROOT / 'TASK_LOG.md'
DASHBOARD_STATE = ROOT / 'data/task-dashboard/state.json'
STATE_PATH = ROOT / 'data/host-health/adaptive_concurrency_state.json'

RATE_PAT = re.compile(r"(rate.?limit|429|quota|throttl)", re.I)


@dataclass
class SignalStats:
    rate_limit_hits: int
    samples_scanned: int


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return ''


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}


def scan_task_log(limit_lines: int) -> SignalStats:
    txt = read_text(TASK_LOG)
    if not txt:
        return SignalStats(rate_limit_hits=0, samples_scanned=0)
    lines = txt.splitlines()[-max(1, limit_lines):]
    hits = sum(1 for ln in lines if RATE_PAT.search(ln))
    return SignalStats(rate_limit_hits=hits, samples_scanned=len(lines))


def scan_cron_jobs() -> int:
    st = read_json(DASHBOARD_STATE)
    hits = 0
    for j in st.get('cronJobs', []) if isinstance(st.get('cronJobs'), list) else []:
        txt = ' '.join(
            str(j.get(k, '')) for k in ('lastError', 'summary', 'name', 'id')
        )
        if RATE_PAT.search(txt):
            hits += 1
    return hits


def load_state(path: Path) -> dict[str, Any]:
    s = read_json(path)
    if not isinstance(s, dict):
        s = {}
    return s


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def decide(
    *,
    prior: dict[str, Any],
    total_signals: int,
    signal_threshold: int,
    recover_clean_windows: int,
    normal_max: int,
    normal_sub_max: int,
    conservative_max: int,
    conservative_sub_max: int,
) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    current_profile = str(prior.get('profile') or 'normal')
    clean_windows = int(prior.get('cleanWindows') or 0)

    triggered = total_signals >= signal_threshold
    if triggered:
        profile = 'conservative'
        clean_windows = 0
        reason = f'signals={total_signals} >= threshold={signal_threshold}'
    else:
        if current_profile == 'conservative':
            clean_windows += 1
            if clean_windows >= recover_clean_windows:
                profile = 'normal'
                reason = (
                    f'clean_windows={clean_windows} reached recover_clean_windows={recover_clean_windows}'
                )
                clean_windows = 0
            else:
                profile = 'conservative'
                reason = (
                    f'clean window {clean_windows}/{recover_clean_windows}; hold conservative to avoid flapping'
                )
        else:
            profile = 'normal'
            reason = 'no rate-limit signals above threshold'
            clean_windows = 0

    if profile == 'normal':
        rec_max = normal_max
        rec_sub = normal_sub_max
    else:
        rec_max = conservative_max
        rec_sub = conservative_sub_max

    return {
        'updatedAtMs': now_ms,
        'profile': profile,
        'reason': reason,
        'cleanWindows': clean_windows,
        'recommended': {
            'maxConcurrent': rec_max,
            'subagentsMaxConcurrent': rec_sub,
        },
        'inputs': {
            'totalSignals': total_signals,
            'signalThreshold': signal_threshold,
            'recoverCleanWindows': recover_clean_windows,
            'normal': {
                'maxConcurrent': normal_max,
                'subagentsMaxConcurrent': normal_sub_max,
            },
            'conservative': {
                'maxConcurrent': conservative_max,
                'subagentsMaxConcurrent': conservative_sub_max,
            },
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description='Adaptive concurrency governor (T418)')
    ap.add_argument('--state', default=str(STATE_PATH))
    ap.add_argument('--task-log-lines', type=int, default=250)
    ap.add_argument('--signal-threshold', type=int, default=2)
    ap.add_argument('--recover-clean-windows', type=int, default=3)
    ap.add_argument('--normal-max', type=int, default=2)
    ap.add_argument('--normal-sub-max', type=int, default=2)
    ap.add_argument('--conservative-max', type=int, default=1)
    ap.add_argument('--conservative-sub-max', type=int, default=1)
    ap.add_argument('--write-state', action='store_true')
    args = ap.parse_args()

    s_task = scan_task_log(args.task_log_lines)
    cron_hits = scan_cron_jobs()
    total_signals = s_task.rate_limit_hits + cron_hits

    state_path = Path(args.state)
    prior = load_state(state_path)
    out = decide(
        prior=prior,
        total_signals=total_signals,
        signal_threshold=args.signal_threshold,
        recover_clean_windows=args.recover_clean_windows,
        normal_max=args.normal_max,
        normal_sub_max=args.normal_sub_max,
        conservative_max=args.conservative_max,
        conservative_sub_max=args.conservative_sub_max,
    )
    out['evidence'] = {
        'taskLog': {
            'path': str(TASK_LOG),
            'samplesScanned': s_task.samples_scanned,
            'rateLimitHits': s_task.rate_limit_hits,
        },
        'dashboardState': {
            'path': str(DASHBOARD_STATE),
            'cronRateLimitHits': cron_hits,
        },
    }

    print(json.dumps(out, ensure_ascii=False))
    if args.write_state:
        save_state(state_path, out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
