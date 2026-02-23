#!/usr/bin/env python3
"""Deterministic Task worker cadence diagnostics (multi-worker aware)."""

from __future__ import annotations

import json
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATE_DIR = Path(os.environ.get("OPENCLAW_STATE_DIR", "/home/ubuntu/.openclaw/workspace"))
CRON_JOBS = STATE_DIR / "cron" / "jobs.json"
RUNS_DIR = STATE_DIR / "cron" / "runs"
LEGACY_WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"


def now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def worker_job_ids(jobs_obj: dict | None = None) -> list[str]:
    raw = str(os.getenv("WORKER_JOB_IDS") or os.getenv("WORKER_KICK_JOB_IDS") or "").strip()
    if raw:
        out: list[str] = []
        for token in raw.replace(";", ",").split(","):
            jid = token.strip()
            if jid and jid not in out:
                out.append(jid)
        if out:
            return out

    jobs = jobs_obj if isinstance(jobs_obj, dict) else load_json(CRON_JOBS)
    out: list[str] = []
    if isinstance(jobs, dict):
        for j in jobs.get("jobs", []):
            if not isinstance(j, dict):
                continue
            jid = str(j.get("id") or "").strip()
            if not jid or not bool(j.get("enabled", True)):
                continue
            name = str(j.get("name") or "").strip().lower()
            payload = j.get("payload") if isinstance(j.get("payload"), dict) else {}
            msg = str(payload.get("message") or "")
            if name == "task worker" or name.startswith("task worker lane") or "TASK_ENVELOPE" in msg:
                if jid not in out:
                    out.append(jid)
    if LEGACY_WORKER_JOB_ID not in out:
        out.insert(0, LEGACY_WORKER_JOB_ID)
    return out


def load_worker_jobs(jobs_obj: dict | None = None) -> list[dict]:
    jobs = jobs_obj if isinstance(jobs_obj, dict) else load_json(CRON_JOBS)
    if not isinstance(jobs, dict):
        return []
    by_id: dict[str, dict] = {}
    for j in jobs.get("jobs", []):
        if isinstance(j, dict):
            jid = str(j.get("id") or "").strip()
            if jid:
                by_id[jid] = j
    out: list[dict] = []
    for jid in worker_job_ids(jobs):
        job = by_id.get(jid)
        if isinstance(job, dict) and bool(job.get("enabled", True)):
            out.append(job)
    return out


def load_recent_runs(job_ids: list[str], limit_per_job: int = 120) -> list[dict]:
    out: list[dict] = []
    for job_id in job_ids:
        path = RUNS_DIR / f"{job_id}.jsonl"
        if not path.exists():
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit_per_job:]
        except Exception:
            continue
        for ln in lines:
            s = (ln or "").strip()
            if not s:
                continue
            try:
                o = json.loads(s)
            except Exception:
                continue
            if isinstance(o, dict):
                o["workerJobId"] = job_id
                out.append(o)
    return out


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except Exception:
        return None


def main() -> int:
    n = now_ms()
    jobs_obj = load_json(CRON_JOBS)
    worker_jobs = load_worker_jobs(jobs_obj)
    job_ids = [str(j.get("id") or "") for j in worker_jobs if isinstance(j, dict)]

    states = [j.get("state") if isinstance(j.get("state"), dict) else {} for j in worker_jobs]
    schedules = [j.get("schedule") if isinstance(j.get("schedule"), dict) else {} for j in worker_jobs]
    payloads = [j.get("payload") if isinstance(j.get("payload"), dict) else {} for j in worker_jobs]

    every_candidates = [int(s.get("everyMs")) for s in schedules if _to_int(s.get("everyMs"))]
    every_ms = min(every_candidates) if every_candidates else 600000

    timeout_candidates = [int(p.get("timeoutSeconds")) for p in payloads if _to_int(p.get("timeoutSeconds"))]
    timeout_s = max(timeout_candidates) if timeout_candidates else None

    last_runs = [_to_int(st.get("lastRunAtMs")) for st in states]
    next_runs = [_to_int(st.get("nextRunAtMs")) for st in states]
    running_ats = [_to_int(st.get("runningAtMs")) for st in states]

    last_run = max([x for x in last_runs if x is not None], default=None)
    next_run = min([x for x in next_runs if x is not None], default=None)
    running_count = len([x for x in running_ats if x is not None])
    running_oldest = min([x for x in running_ats if x is not None], default=None)

    runs = load_recent_runs(job_ids)
    finished = [r for r in runs if r.get("action") == "finished"]
    if last_run is None:
        run_times0 = [int(r.get("runAtMs")) for r in finished if isinstance(r.get("runAtMs"), int)]
        if run_times0:
            last_run = max(run_times0)

    stale_threshold = max(12 * 60 * 1000, int(every_ms * 1.2))
    stale = bool(last_run is None or (n - last_run) > stale_threshold)
    overdue_next = bool(next_run is not None and n > (next_run + 2 * 60 * 1000))

    running_too_long = False
    running_for_ms = None
    if running_oldest is not None:
        running_for_ms = max(0, n - running_oldest)
        limit_ms = (timeout_s * 1000 + 15000) if timeout_s is not None else 15 * 60 * 1000
        running_too_long = running_for_ms > limit_ms

    durations = [int(r.get("durationMs")) for r in finished if isinstance(r.get("durationMs"), int)]
    p50 = int(statistics.median(durations)) if durations else None

    run_times = [int(r.get("runAtMs")) for r in finished if isinstance(r.get("runAtMs"), int)]
    run_times.sort()
    intervals = [b - a for a, b in zip(run_times, run_times[1:]) if b >= a]
    interval_p50 = int(statistics.median(intervals)) if intervals else None

    out = {
        "workerJobIds": job_ids,
        "workerJobCount": len(job_ids),
        "runningJobs": running_count,
        "nowMs": n,
        "everyMs": every_ms,
        "lastRunAtMs": last_run,
        "nextRunAtMs": next_run,
        "staleThresholdMs": stale_threshold,
        "stale": stale,
        "overdueNext": overdue_next,
        "runningAtMs": running_oldest,
        "runningForMs": running_for_ms,
        "runningTooLong": running_too_long,
        "recentRunsCount": len(finished),
        "durationP50Ms": p50,
        "intervalP50Ms": interval_p50,
        "consecutiveErrorsMax": max([int(st.get("consecutiveErrors") or 0) for st in states], default=0),
        "lastStatusSet": sorted(
            {str(st.get("lastStatus")) for st in states if st.get("lastStatus") is not None}
        ),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
