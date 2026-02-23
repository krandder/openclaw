#!/usr/bin/env python3
"""
Lightweight cron SLO report from OpenClaw cron run history.

Reads ~/.openclaw/cron/runs/*.jsonl (or --runs-dir), computes per-job duration stats,
error rates over a recent window, and emits either:
- a concise report (default when --report)
- NO_REPLY when healthy and alert gating says no new alert
- a single alert line when thresholds are breached and not recently alerted

Designed for low-noise cron usage.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


@dataclass
class Run:
    job_id: str
    status: str
    duration_ms: Optional[float]
    started_ms: Optional[int]
    error: str


def _ms(v) -> Optional[int]:
    try:
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return int(v)
        s = str(v).strip()
        if not s:
            return None
        # accept epoch seconds or ms
        n = float(s)
        if n < 10_000_000_000:  # seconds
            return int(n * 1000)
        return int(n)
    except Exception:
        return None


def parse_run(obj: dict) -> Optional[Run]:
    job_id = str(obj.get("jobId") or obj.get("id") or "").strip()
    if not job_id:
        return None
    status = str(obj.get("status") or "unknown").lower()

    duration_ms = None
    for key in ("durationMs", "lastDurationMs", "runDurationMs"):
        if obj.get(key) is not None:
            try:
                duration_ms = float(obj[key])
                break
            except Exception:
                pass

    started_ms = _ms(obj.get("startedAtMs") or obj.get("startMs") or obj.get("startedAt") or obj.get("started"))

    err = obj.get("error") or obj.get("lastError") or obj.get("message") or ""
    err = str(err).strip().replace("\n", " ")[:180]

    return Run(job_id=job_id, status=status, duration_ms=duration_ms, started_ms=started_ms, error=err)


def iter_runs(runs_dir: Path, max_per_file: int = 400) -> Iterable[Run]:
    files = sorted(runs_dir.glob("*.jsonl"), reverse=True)
    for f in files:
        count = 0
        try:
            with f.open("r", encoding="utf-8") as fh:
                for line in reversed(fh.readlines()):
                    if count >= max_per_file:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    count += 1
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    run = parse_run(obj)
                    if run:
                        yield run
        except Exception:
            continue


def percentile(values: List[float], q: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    if len(values) == 1:
        return values[0]
    idx = (len(values) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return values[lo]
    frac = idx - lo
    return values[lo] + (values[hi] - values[lo]) * frac


def summarize(runs: Iterable[Run], window_minutes: int) -> Dict[str, dict]:
    now_ms = int(time.time() * 1000)
    min_ms = now_ms - window_minutes * 60 * 1000
    per_job: Dict[str, List[Run]] = {}
    for r in runs:
        if r.started_ms is not None and r.started_ms < min_ms:
            continue
        per_job.setdefault(r.job_id, []).append(r)

    out: Dict[str, dict] = {}
    for job_id, items in per_job.items():
        durs = [x.duration_ms for x in items if x.duration_ms is not None]
        errs = [x for x in items if x.status in {"error", "failed", "timeout"}]
        out[job_id] = {
            "runs": len(items),
            "errors": len(errs),
            "errorRate": (len(errs) / len(items)) if items else 0.0,
            "p50Ms": round(percentile(durs, 0.50), 1) if durs else None,
            "p95Ms": round(percentile(durs, 0.95), 1) if durs else None,
            "lastError": errs[0].error if errs else "",
        }
    return out


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", default=str(Path.home() / ".openclaw/cron/runs"))
    ap.add_argument("--window-minutes", type=int, default=180)
    ap.add_argument("--error-rate-threshold", type=float, default=0.20)
    ap.add_argument("--p95-ms-threshold", type=float, default=15000)
    ap.add_argument("--min-runs", type=int, default=5)
    ap.add_argument("--alert-cooldown-seconds", type=int, default=3600)
    ap.add_argument("--state-path", default="data/cron-health/slo_alert_state.json")
    ap.add_argument("--report", action="store_true", help="Always print one short report line")
    ap.add_argument("--json", action="store_true", help="Print full JSON summary")
    args = ap.parse_args()

    runs_dir = Path(args.runs_dir)
    if not runs_dir.exists():
        print("NO_REPLY")
        return 0

    summary = summarize(iter_runs(runs_dir), window_minutes=args.window_minutes)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    breaches: List[Tuple[str, str]] = []
    for job_id, s in summary.items():
        if s["runs"] < args.min_runs:
            continue
        if s["errorRate"] >= args.error_rate_threshold:
            breaches.append((job_id, f"error_rate={s['errorRate']:.0%}"))
        if s["p95Ms"] is not None and s["p95Ms"] >= args.p95_ms_threshold:
            breaches.append((job_id, f"p95={int(s['p95Ms'])}ms"))

    # Dedup alerts by breach signature + cooldown
    state_path = Path(args.state_path)
    state = load_state(state_path)
    now = int(time.time())
    sig = "|".join(sorted([f"{j}:{r}" for j, r in breaches]))

    if breaches:
        last_sig = state.get("lastSig", "")
        last_ts = int(state.get("lastTs", 0) or 0)
        if sig != last_sig or (now - last_ts) >= args.alert_cooldown_seconds:
            top = ", ".join([f"{j}({r})" for j, r in breaches[:4]])
            print(f"CRON_SLO_ALERT jobs={len(breaches)} window={args.window_minutes}m breaches={top}")
            save_state(state_path, {"lastSig": sig, "lastTs": now})
            return 0

    if args.report:
        jobs = len(summary)
        total_runs = sum(s["runs"] for s in summary.values())
        total_errors = sum(s["errors"] for s in summary.values())
        print(f"CRON_SLO_OK jobs={jobs} runs={total_runs} errors={total_errors} window={args.window_minutes}m")
        return 0

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
