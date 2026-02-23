#!/usr/bin/env python3
"""Dashboard SLO probe + rolling summary.

Probes local dashboard endpoints and persists:
- data/task-dashboard/slo_events.jsonl (raw probe events)
- data/task-dashboard/slo.json (rolling 24h/7d summary)
"""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
DATA_DIR = ROOT / 'data' / 'task-dashboard'
EVENTS = DATA_DIR / 'slo_events.jsonl'
OUT = DATA_DIR / 'slo.json'

BASE = 'http://100.71.71.17:3000'
ENDPOINTS = ['/', '/app.js', '/api/state.json']
TIMEOUT_SEC = 2.5
MAX_EVENTS = 8000  # ~7d at ~1.25m cadence or better

TARGETS = {
    'uptimePct': 99.0,
    'errorRatePct': 1.0,
    'p95LatencyMs': 1200,
}


@dataclass
class Probe:
    path: str
    ok: bool
    status: int
    latency_ms: int
    size_bytes: int
    error: str | None = None


def _now_ms() -> int:
    return int(time.time() * 1000)


def _probe(path: str) -> Probe:
    url = BASE + path
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, method='GET')
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as r:
            body = r.read(4096)
            status = int(getattr(r, 'status', 200))
            ok = 200 <= status < 400
            latency = int((time.perf_counter() - t0) * 1000)
            return Probe(path=path, ok=ok, status=status, latency_ms=latency, size_bytes=len(body), error=None)
    except Exception as e:
        latency = int((time.perf_counter() - t0) * 1000)
        return Probe(path=path, ok=False, status=0, latency_ms=latency, size_bytes=0, error=type(e).__name__)


def _read_recent_events(max_lines: int = MAX_EVENTS) -> list[dict[str, Any]]:
    if not EVENTS.exists():
        return []
    try:
        lines = EVENTS.read_text(encoding='utf-8', errors='replace').splitlines()[-max_lines:]
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for ln in lines:
        s = (ln or '').strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def _percentile(vals: list[int], p: float) -> int | None:
    if not vals:
        return None
    v = sorted(vals)
    idx = int(round((len(v) - 1) * p))
    idx = max(0, min(idx, len(v) - 1))
    return int(v[idx])


def _summarize(rows: list[dict[str, Any]], window_ms: int) -> dict[str, Any]:
    cutoff = _now_ms() - window_ms
    w = [r for r in rows if int(r.get('tsMs') or 0) >= cutoff]
    total = len(w)
    if total == 0:
        return {'samples': 0, 'uptimePct': None, 'errorRatePct': None, 'p95LatencyMs': None, 'status': 'NO_DATA'}

    ok_count = sum(1 for r in w if bool(r.get('ok')))
    bad_count = total - ok_count
    lat = [int(r.get('latencyMs') or 0) for r in w if bool(r.get('ok')) and (r.get('latencyMs') is not None)]

    uptime = (ok_count / total) * 100.0
    error_rate = (bad_count / total) * 100.0
    p95 = _percentile(lat, 0.95)

    status = 'OK'
    if uptime < TARGETS['uptimePct'] or error_rate > TARGETS['errorRatePct']:
        status = 'CRIT'
    elif p95 is not None and p95 > TARGETS['p95LatencyMs']:
        status = 'WARN'

    return {
        'samples': total,
        'uptimePct': round(uptime, 3),
        'errorRatePct': round(error_rate, 3),
        'p95LatencyMs': p95,
        'status': status,
    }


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = _now_ms()

    probes = [_probe(p) for p in ENDPOINTS]
    events: list[dict[str, Any]] = []
    for p in probes:
        events.append({
            'tsMs': ts,
            'path': p.path,
            'ok': p.ok,
            'status': p.status,
            'latencyMs': p.latency_ms,
            'sizeBytes': p.size_bytes,
            'error': p.error,
        })

    with EVENTS.open('a', encoding='utf-8') as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + '\n')

    rows = _read_recent_events()
    # Keep file bounded.
    if len(rows) > MAX_EVENTS:
        rows = rows[-MAX_EVENTS:]
        EVENTS.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')

    by_path: dict[str, dict[str, Any]] = {}
    for ep in ENDPOINTS:
        ep_rows = [r for r in rows if r.get('path') == ep]
        by_path[ep] = {
            '24h': _summarize(ep_rows, 24 * 60 * 60 * 1000),
            '7d': _summarize(ep_rows, 7 * 24 * 60 * 60 * 1000),
        }

    overall_24 = _summarize(rows, 24 * 60 * 60 * 1000)
    overall_7d = _summarize(rows, 7 * 24 * 60 * 60 * 1000)

    payload = {
        'generatedAtMs': ts,
        'targets': TARGETS,
        'lastProbe': events,
        'overall': {'24h': overall_24, '7d': overall_7d},
        'endpoints': by_path,
        'eventsPath': str(EVENTS),
    }

    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'ok': True, 'overall24h': overall_24, 'overall7d': overall_7d}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
