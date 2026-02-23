#!/usr/bin/env python3
"""Background writer for dashboard state snapshots.

Runs task_state_export.py on a fixed cadence, so HTTP handlers only read cached
state files and never execute exporter work inline.
"""

from __future__ import annotations

import argparse
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
EXPORTER = ROOT / 'scripts' / 'task_state_export.py'
HEARTBEAT = ROOT / 'data' / 'task-dashboard' / 'exporter-heartbeat.json'


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def write_heartbeat(*, ok: bool, duration_ms: int, error: str | None = None) -> None:
    HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'ts': utc_iso(),
        'ok': ok,
        'durationMs': duration_ms,
        'error': error or '',
    }
    tmp = HEARTBEAT.with_suffix('.tmp')
    tmp.write_text(__import__('json').dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(HEARTBEAT)


def run_once(timeout_sec: int) -> None:
    t0 = time.monotonic()
    ok = True
    err: str | None = None
    try:
        p = subprocess.run(
            ['python3', str(EXPORTER)],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
            text=True,
        )
        if p.returncode != 0:
            ok = False
            err = (p.stderr or f'export_rc_{p.returncode}').strip()[:240]
    except subprocess.TimeoutExpired:
        ok = False
        err = f'export_timeout_{timeout_sec}s'
    except Exception as e:
        ok = False
        err = f'{type(e).__name__}: {e}'[:240]
    finally:
        duration_ms = int((time.monotonic() - t0) * 1000)
        write_heartbeat(ok=ok, duration_ms=duration_ms, error=err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--interval-seconds', type=float, default=5.0)
    ap.add_argument('--timeout-seconds', type=int, default=20)
    args = ap.parse_args()

    interval = max(1.0, float(args.interval_seconds))
    timeout = max(2, int(args.timeout_seconds))

    while True:
        run_once(timeout)
        time.sleep(interval)


if __name__ == '__main__':
    raise SystemExit(main())
