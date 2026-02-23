#!/usr/bin/env python3
"""Idle watchdog for Taskmaster.

Goal (Incident 2026-02-15-13): if safeMode=CLEAR and there are runnable pending tasks
and there are zero in-progress tasks for >N seconds, deterministically start the next
pending task (priority high>medium>low, tie-break smallest id).

Critical safety invariant:
- Never transition pending -> in-progress unless the Task worker is healthy.
  Otherwise the watchdog creates "stuck" tasks (timebox) without real progress.

This script is designed to run frequently (e.g., every 60s) via OpenClaw cron.
It is quiet by default: prints NO_REPLY.

Side effects (only when it takes action):
- Updates .taskmaster/tasks/tasks.json to move one task pending -> in-progress
  with startedAtMs/updatedAtMs.
- Appends a TASK_LOG entry (via task_log_append.py).
- Runs taskmaster_sync.py.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
import subprocess

ROOT = Path("/home/ubuntu/.openclaw/workspace")
TASKS_PATH = ROOT / ".taskmaster/tasks/tasks.json"
STATE_PATH = ROOT / "data/idle_watchdog_state.json"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"
SYNC = ROOT / "scripts/taskmaster_sync.py"
SAFE_GUARD = ROOT / "scripts/safe_mode_guard.py"
WORKER_KICK = ROOT / "scripts/worker_kick.py"

CRON_JOBS_PATH = Path("/home/ubuntu/.openclaw/cron/jobs.json")
WORKER_CRON_ID = os.environ.get(
    "IDLE_WATCHDOG_WORKER_CRON_ID",
    "a79546d4-b303-4bf5-938b-b972a6b2ebeb",
)

IDLE_SECONDS = int(os.environ.get("IDLE_WATCHDOG_IDLE_SECONDS", "120"))
# Consider the worker stale if we haven't seen a successful run in ~2.5 cadences.
WORKER_STALE_MULT = float(os.environ.get("IDLE_WATCHDOG_WORKER_STALE_MULT", "2.5"))


def _now_ms() -> int:
    return int(time.time() * 1000)


def _status(t: dict) -> str:
    return str(t.get("status", "")).lower()


def _is_umbrella(t: dict) -> bool:
    title = str(t.get("title") or "")
    return ("Stabilization focus" in title) or ("Self-task" in title)


def _pri_key(t: dict) -> tuple[int, int]:
    pr = str(t.get("priority") or "low").lower()
    p = {"high": 0, "medium": 1, "low": 2}.get(pr, 2)
    return (p, int(t.get("id")))


def _deps_done(t: dict, byid: dict[int, dict]) -> bool:
    deps = t.get("dependsOn") or t.get("dependencies") or []
    for d in deps:
        try:
            did = int(d)
        except Exception:
            return False
        dt = byid.get(did)
        if not dt:
            return False
        if _status(dt) != "done":
            return False
    return True


def _load_tasks() -> tuple[dict, list[dict]]:
    with TASKS_PATH.open() as f:
        data = json.load(f)
    tasks = data["master"]["tasks"]
    return data, tasks


def _atomic_write_json(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _safe_mode_clear() -> bool:
    # safe_mode_guard prints NO_REPLY when safe-mode is ON; otherwise CLEAR ...
    cp = subprocess.run(["python3", str(SAFE_GUARD)], capture_output=True, text=True)
    out = (cp.stdout or "").strip()
    return out.startswith("CLEAR")


def _read_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {}


def _write_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(STATE_PATH, state)


def _worker_health() -> tuple[bool, str]:
    """Gate task-start on worker health.

    We treat the worker as unhealthy if:
    - the worker cron job is missing/disabled
    - lastStatus != ok
    - consecutiveErrors > 0
    - lastRunAtMs is too old (stale)

    Rationale: starting tasks without an effective worker creates "stuck".
    """

    try:
        root = json.loads(CRON_JOBS_PATH.read_text())
        jobs = root.get("jobs") or []
        job = next((j for j in jobs if j.get("id") == WORKER_CRON_ID), None)
        if not job:
            return False, "worker_missing"
        if not job.get("enabled", False):
            return False, "worker_disabled"

        state = job.get("state") or {}
        if str(state.get("lastStatus") or "").lower() != "ok":
            return False, f"worker_lastStatus={state.get('lastStatus')}"
        if int(state.get("consecutiveErrors") or 0) > 0:
            return False, f"worker_consecutiveErrors={state.get('consecutiveErrors')}"

        sch = job.get("schedule") or {}
        every_ms = int(sch.get("everyMs") or 0)
        last_run_ms = state.get("lastRunAtMs")
        if not every_ms or not last_run_ms:
            return False, "worker_missing_timing"

        now_ms = _now_ms()
        stale_after = int(every_ms * WORKER_STALE_MULT) + 60_000
        if (now_ms - int(last_run_ms)) > stale_after:
            return False, f"worker_stale ageMs={now_ms-int(last_run_ms)} staleAfterMs={stale_after}"

        return True, "ok"
    except Exception as e:
        return False, f"worker_health_error:{type(e).__name__}"


def main() -> int:
    # hard gate: do nothing in safe-mode
    if not _safe_mode_clear():
        print("NO_REPLY")
        return 0

    # hard gate: never start tasks if worker is unhealthy
    ok, reason = _worker_health()
    if not ok:
        state = _read_state()
        state["last_worker_unhealthy_at"] = time.time()
        state["last_worker_unhealthy_reason"] = reason
        _write_state(state)
        print("NO_REPLY")
        return 0

    data, tasks = _load_tasks()

    # If there's any non-umbrella in-progress task, we're not idle.
    inprog = [t for t in tasks if _status(t) == "in-progress" and not _is_umbrella(t)]

    byid = {int(t["id"]): t for t in tasks}
    runnable_pending = [t for t in tasks if _status(t) == "pending" and _deps_done(t, byid)]

    idle = (len(inprog) == 0) and (len(runnable_pending) > 0)

    state = _read_state()
    now = time.time()

    if not idle:
        # reset idle timer
        if state.get("idle_since") is not None:
            state.pop("idle_since", None)
            state["last_not_idle_at"] = now
            _write_state(state)
        print("NO_REPLY")
        return 0

    idle_since = state.get("idle_since")
    if idle_since is None:
        state["idle_since"] = now
        _write_state(state)
        print("NO_REPLY")
        return 0

    if (now - float(idle_since)) < IDLE_SECONDS:
        print("NO_REPLY")
        return 0

    # Take action: kick worker only (single-writer invariant).
    # IMPORTANT: idle_watchdog must never mutate task statuses directly.
    cp = subprocess.run(
        ["python3", str(WORKER_KICK)],
        check=False,
        capture_output=True,
        text=True,
    )
    kick_out = (cp.stdout or "").strip()[:200]

    subprocess.run(
        [
            "python3",
            str(TASK_LOG_APPEND),
            "--task-id",
            "0",
            "--action",
            "idle_watchdog_kick",
            "--evidence",
            f"idle>{IDLE_SECONDS}s; worker_kick output={kick_out or 'NO_OUTPUT'}",
            "--status",
            "info",
            "--next-step",
            "Worker picks next task and performs any status transitions.",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    state.pop("idle_since", None)
    state["last_kick_at"] = now
    state["last_kick_output"] = kick_out
    _write_state(state)

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
