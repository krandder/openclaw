#!/usr/bin/env python3
"""Lane occupancy probe for reliability guardrails.

Outputs:
- NO_REPLY when occupancy meets/exceeds minimum
- WARN line with details when below minimum
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
STATE_DIR = Path(os.environ.get("OPENCLAW_STATE_DIR", "/home/ubuntu/.openclaw/workspace"))
LEASES_PATH = WORKSPACE / "data" / "lane-runtime" / "leases.json"
TASK_PICKER = WORKSPACE / "scripts" / "task_picker_idempotent.py"
JOBS_PATH = STATE_DIR / "cron" / "jobs.json"
RUNS_DIR = STATE_DIR / "cron" / "runs"
LEGACY_WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _worker_job_ids() -> list[str]:
    raw = str(os.getenv("WORKER_JOB_IDS") or os.getenv("WORKER_KICK_JOB_IDS") or "").strip()
    if raw:
        out: list[str] = []
        for token in raw.replace(";", ",").split(","):
            jid = token.strip()
            if jid and jid not in out:
                out.append(jid)
        if out:
            return out

    jobs = _load_json(JOBS_PATH)
    out: list[str] = []
    for job in jobs.get("jobs", []):
        if not isinstance(job, dict):
            continue
        jid = str(job.get("id") or "").strip()
        if not jid or not bool(job.get("enabled", True)):
            continue
        name = str(job.get("name") or "").strip().lower()
        payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
        msg = str(payload.get("message") or "")
        if name == "task worker" or name.startswith("task worker lane") or "TASK_ENVELOPE" in msg:
            if jid not in out:
                out.append(jid)

    if LEGACY_WORKER_JOB_ID not in out:
        out.insert(0, LEGACY_WORKER_JOB_ID)
    return out


def load_active() -> tuple[int, list[tuple[str, int | None, int | None]]]:
    now = int(time.time() * 1000)
    if not LEASES_PATH.exists():
        return 0, []

    leases = _load_json(LEASES_PATH)
    items = leases.get("items") if isinstance(leases.get("items"), list) else []

    active: list[tuple[str, int | None, int | None]] = []
    for lease in items:
        if not isinstance(lease, dict):
            continue
        if str(lease.get("status") or "") != "active":
            continue
        expires = lease.get("expiresAtMs")
        try:
            expires_i = int(expires) if expires is not None else 0
        except Exception:
            expires_i = 0
        if expires_i and expires_i < now:
            continue
        lane = str(lease.get("lanePath") or "")
        try:
            task_id = int(lease.get("taskId")) if lease.get("taskId") is not None else None
        except Exception:
            task_id = None
        active.append((lane, task_id, expires_i or None))

    return len(active), active


def detect_reason() -> str:
    if not TASK_PICKER.exists():
        return "unknown"
    try:
        proc = subprocess.run(
            ["python3", str(TASK_PICKER), "--json"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except Exception:
        return "unknown"

    out = (proc.stdout or "").strip()
    if out == "NO_TASK":
        return "no_runnable_tasks"
    if out.startswith("{"):
        return "runnable_tasks_available"
    return "unknown"


def read_last_worker_finish() -> tuple[int | None, int | None]:
    now_ms = int(time.time() * 1000)
    latest_ts: int | None = None
    for job_id in _worker_job_ids():
        run_path = RUNS_DIR / f"{job_id}.jsonl"
        if not run_path.exists():
            continue
        try:
            lines = run_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for line in reversed(lines):
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("action") or "") != "finished":
                continue
            try:
                ts_ms = int(obj.get("ts")) if obj.get("ts") is not None else None
            except Exception:
                ts_ms = None
            if ts_ms:
                if latest_ts is None or ts_ms > latest_ts:
                    latest_ts = ts_ms
                break
    if latest_ts:
        age_sec = int(max(0, (now_ms - latest_ts) / 1000))
        return latest_ts, age_sec
    return None, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Lane occupancy probe.")
    parser.add_argument("--min-lanes", type=int, default=2)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    count, active = load_active()
    reason = "healthy" if count >= args.min_lanes else detect_reason()
    last_finish_at_ms, last_finish_age_sec = read_last_worker_finish()

    if args.json:
        print(json.dumps({
            "activeCount": count,
            "minLanes": args.min_lanes,
            "active": active,
            "reason": reason,
            "lastWorkerFinishAtMs": last_finish_at_ms,
            "lastWorkerFinishAgeSec": last_finish_age_sec,
        }))
        return 0

    if count >= args.min_lanes:
        print("NO_REPLY")
        return 0

    lanes = ",".join(f"{lane}:{task_id}" for lane, task_id, _ in active)
    print(
        f"WARN lane_occupancy active={count} min={args.min_lanes} reason={reason} "
        f"lanes={lanes or 'none'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
