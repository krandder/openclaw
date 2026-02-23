#!/usr/bin/env python3
"""Guard Task worker cadence by kicking worker when cron appears overdue/stale.

Rules:
- Read Task worker state from ~/.openclaw/cron/jobs.json
- If worker is currently running within timeout -> NO_REPLY
- If worker cadence is overdue (nextRunInSec < -60) OR stale (lastRunAtMs older than STALE_RUN_SEC)
  then invoke scripts/worker_kick.py
- Emit deterministic single-line output for logging.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"
JOBS = Path("/home/ubuntu/.openclaw/cron/jobs.json")
TASKS_JSON = Path("/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json")
WORKER_KICK = Path("/home/ubuntu/.openclaw/workspace/scripts/worker_kick.py")
OVERDUE_SEC = -60
STALE_RUN_SEC = 15 * 60
STALE_COMPLETION_SEC = 30 * 60
RUN_GRACE_SEC = 10


def _now_ms() -> int:
    return int(time.time() * 1000)


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _worker_job(jobs: dict):
    for j in jobs.get("jobs", []):
        if isinstance(j, dict) and j.get("id") == WORKER_JOB_ID:
            return j
    return None


def _worker_timeout_ms(job: dict) -> int:
    payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
    try:
        timeout_s = int(payload.get("timeoutSeconds", 900))
    except Exception:
        timeout_s = 900
    return max(1, timeout_s) * 1000


def _is_running(job: dict) -> bool:
    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    running_at = st.get("runningAtMs")
    try:
        running_at = int(running_at)
    except Exception:
        return False
    return (_now_ms() - running_at) < (_worker_timeout_ms(job) + RUN_GRACE_SEC * 1000)


def _task_list_non_empty() -> bool:
    data = _read_json(TASKS_JSON)
    if not isinstance(data, dict):
        return False
    tasks = data.get("master", {}).get("tasks")
    if not isinstance(tasks, list):
        return False
    return len(tasks) > 0


def _last_completion_age_sec() -> int | None:
    data = _read_json(TASKS_JSON)
    if not isinstance(data, dict):
        return None
    tasks = data.get("master", {}).get("tasks")
    if not isinstance(tasks, list):
        return None

    completed_ms: list[int] = []
    for t in tasks:
        if not isinstance(t, dict):
            continue
        if t.get("status") != "done":
            continue
        ms = t.get("completedAtMs")
        try:
            completed_ms.append(int(ms))
        except Exception:
            continue

    if not completed_ms:
        return None

    return max(0, int((_now_ms() - max(completed_ms)) / 1000))


def main() -> int:
    jobs = _read_json(JOBS)
    if not isinstance(jobs, dict):
        print("NO_REPLY")
        return 0

    job = _worker_job(jobs)
    if not isinstance(job, dict):
        print("NO_REPLY")
        return 0

    if _is_running(job):
        print("NO_REPLY")
        return 0

    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    next_run = st.get("nextRunInSec")
    last_run = st.get("lastRunAtMs")

    overdue = False
    stale = False

    try:
        overdue = (next_run is not None) and (int(next_run) < OVERDUE_SEC)
    except Exception:
        overdue = False

    try:
        stale = (last_run is not None) and ((_now_ms() - int(last_run)) > STALE_RUN_SEC * 1000)
    except Exception:
        stale = False

    completion_age_sec = _last_completion_age_sec()
    completion_stale = (
        completion_age_sec is not None
        and completion_age_sec > STALE_COMPLETION_SEC
        and not overdue
        and _task_list_non_empty()
    )

    if not (overdue or stale or completion_stale):
        print("NO_REPLY")
        return 0

    try:
        out = subprocess.check_output(["python3", str(WORKER_KICK)], text=True, timeout=20).strip()
    except Exception as e:
        print(f"GUARD_ERROR {type(e).__name__}")
        return 0

    print(
        f"GUARD_TRIGGERED overdue={overdue} stale={stale} completionStale={completion_stale} "
        f"completionAgeSec={completion_age_sec} nextRunInSec={next_run} "
        f"lastRunAtMs={last_run} kick={out or 'NO_OUTPUT'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
