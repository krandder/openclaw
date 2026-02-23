#!/usr/bin/env python3
"""Dashboard reliability canary gate.

Runs bounded concurrency checks against dashboard critical endpoints and
verifies degraded/fallback fields exist in /api/state.json payload.
Exits non-zero when SLO gate fails.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any


def fetch_once(url: str, timeout: float) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, method='GET', headers={'User-Agent': 'dashboard-canary/1'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            status = int(getattr(r, 'status', 200))
        dt = int((time.perf_counter() - t0) * 1000)
        return {
            'ok': 200 <= status < 400,
            'status': status,
            'latencyMs': dt,
            'sizeBytes': len(body),
            'body': body,
            'error': None,
        }
    except Exception as e:
        dt = int((time.perf_counter() - t0) * 1000)
        return {
            'ok': False,
            'status': 0,
            'latencyMs': dt,
            'sizeBytes': 0,
            'body': b'',
            'error': f'{type(e).__name__}: {e}',
        }


def percentile(values: list[int], p: float) -> int:
    if not values:
        return 0
    values = sorted(values)
    idx = min(len(values) - 1, max(0, round((len(values) - 1) * p)))
    return int(values[idx])


def run_endpoint(base_url: str, path: str, requests: int, workers: int, timeout: float) -> dict[str, Any]:
    url = base_url.rstrip('/') + path
    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(fetch_once, url, timeout) for _ in range(requests)]
        for fut in as_completed(futs):
            rows.append(fut.result())

    lat = [int(r['latencyMs']) for r in rows]
    oks = [r for r in rows if r['ok']]
    non_empty_ok = [r for r in oks if int(r.get('sizeBytes') or 0) > 0]
    return {
        'path': path,
        'requests': requests,
        'okCount': len(oks),
        'nonEmptyOkCount': len(non_empty_ok),
        'availabilityPct': round((len(oks) / requests) * 100.0, 3) if requests else 0.0,
        'p95LatencyMs': percentile(lat, 0.95),
        'maxLatencyMs': max(lat) if lat else 0,
        'errors': [r['error'] for r in rows if r['error']][:3],
        'sampleStatus': [r['status'] for r in rows[:3]],
    }


def check_degraded_schema(base_url: str, timeout: float) -> tuple[bool, str]:
    url = base_url.rstrip('/') + '/api/state.json'
    row = fetch_once(url, timeout)
    if not row['ok']:
        return False, f"state_fetch_failed: {row['error'] or row['status']}"
    try:
        payload = json.loads(row['body'].decode('utf-8', errors='replace'))
    except Exception as e:
        return False, f'bad_json: {e}'
    if not isinstance(payload, dict):
        return False, 'state_not_object'
    # T309 expectation: freshnessAgeSec + degraded + fallbackReason fields present.
    required = ['freshnessAgeSec', 'degraded', 'fallbackReason']
    missing = [k for k in required if k not in payload]
    if missing:
        return False, f"missing_fields:{','.join(missing)}"
    return True, 'ok'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--base-url', default='http://100.71.71.17:3000')
    ap.add_argument('--requests', type=int, default=24)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--timeout-sec', type=float, default=2.5)
    ap.add_argument('--min-availability-pct', type=float, default=99.0)
    ap.add_argument('--max-p95-ms', type=int, default=1500)
    args = ap.parse_args()

    endpoints = ['/', '/app.js', '/api/state.json']
    results = [run_endpoint(args.base_url, ep, args.requests, args.workers, args.timeout_sec) for ep in endpoints]

    schema_ok, schema_msg = check_degraded_schema(args.base_url, args.timeout_sec)

    gate_failures: list[str] = []
    for r in results:
        if r['availabilityPct'] < args.min_availability_pct:
            gate_failures.append(f"{r['path']}:availability<{args.min_availability_pct}% ({r['availabilityPct']}%)")
        if r['nonEmptyOkCount'] < r['okCount']:
            gate_failures.append(f"{r['path']}:empty_payload_detected")
        if r['p95LatencyMs'] > args.max_p95_ms:
            gate_failures.append(f"{r['path']}:p95>{args.max_p95_ms}ms ({r['p95LatencyMs']}ms)")

    if not schema_ok:
        gate_failures.append(f'state_schema:{schema_msg}')

    out = {
        'ok': len(gate_failures) == 0,
        'baseUrl': args.base_url,
        'gate': {
            'minAvailabilityPct': args.min_availability_pct,
            'maxP95LatencyMs': args.max_p95_ms,
        },
        'results': results,
        'degradedSchema': {'ok': schema_ok, 'message': schema_msg},
        'failures': gate_failures,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
