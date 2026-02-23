#!/usr/bin/env python3
"""Deterministically trigger Task worker runs and keep lane capacity filled.

Goal:
- Keep task selection/execution intelligent in the LLM worker.
- Avoid waiting for 10-min cadence.
- Top up missing worker lanes so we maintain near-continuous parallel progress.

Behavior:
- If safe mode is active (critical policy) -> do nothing.
- If there is no in-progress task and no pending task -> do nothing.
- Reconcile lane finalization and envelope guard hints.
- Compute active lane occupancy from leases.json.
- If active lanes < target lanes, immediately enqueue additional worker runs
  to fill the empty lanes.
- Otherwise respect recent-run and cooldown safeguards unless force-kick is set
  by the envelope guard.

Exit with 0 always; prints NO_REPLY when no action.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path("/home/ubuntu/.openclaw/workspace")
TASKMASTER = ROOT / ".taskmaster/tasks/tasks.json"
JOBS = ROOT / "cron/jobs.json"
LOCK = ROOT / "data/worker_kick/lock.json"
OUTCOMES = ROOT / "data/worker_kick/outcomes.jsonl"
SAFE_MODE = ROOT / "data/safe_mode.json"
LEASES = ROOT / "data/lane-runtime/leases.json"
SUBAGENT_ACK = ROOT / "data/worker_kick/subagent_completion_ack.json"
FINALIZE_STATE = ROOT / "data/worker_kick/finalize_state.json"
LANE_FINALIZER = ROOT / "scripts/lane_run_finalize.py"
ENVELOPE_GUARD = ROOT / "scripts/task_worker_envelope_guard.py"
ORCH_SESSIONS = Path("/home/ubuntu/.openclaw/agents/orchestrator/sessions")

LEGACY_WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"

# Tuning
COOLDOWN_SEC = 90  # don't trigger more often than this in normal mode
RECENT_RUN_SEC = 120  # if worker ran within this, don't trigger in normal mode
RUN_GRACE_SEC = 10  # tolerate slight timeout overshoot before considering stale
REPLAY_DUP_THRESHOLD = 3
REPLAY_ACK_TTL_SEC = 24 * 3600

_OUTCOME_VALUES = {"ran", "already-running", "not-due", "timeout", "error"}


def _read_json(path: Path):
    try:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _read_json_with_retry(path: Path, attempts: int = 3, delay_sec: float = 0.15):
    last = None
    for i in range(max(1, attempts)):
        last = _read_json(path)
        if isinstance(last, dict):
            return last
        if i < attempts - 1:
            time.sleep(delay_sec)
    return last


def _now_ms() -> int:
    return int(time.time() * 1000)


def _int_env(name: str, default: int, min_v: int, max_v: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        val = int(raw)
    except Exception:
        val = default
    return max(min_v, min(max_v, val))


def _target_lanes() -> int:
    return _int_env("WORKER_KICK_TARGET_LANES", 2, 1, 4)


def _cron_run_timeout_sec() -> int:
    # Keep admission probes short so multi-slot kicks can dispatch quickly.
    return _int_env("WORKER_KICK_CRON_TIMEOUT_SEC", 8, 3, 180)


def _heartbeat_fresh_sec() -> int:
    return _int_env("WORKER_KICK_HEARTBEAT_FRESH_SEC", 120, 10, 1800)


def _running_stale_sec() -> int:
    return _int_env("WORKER_KICK_RUNNING_STALE_SEC", 75, 20, 1800)


def _lane_snapshot() -> dict[str, object]:
    obj = _read_json(LEASES)
    items = obj.get("items") if isinstance(obj, dict) else []
    if not isinstance(items, list):
        items = []

    now = _now_ms()
    fresh_cutoff = now - _heartbeat_fresh_sec() * 1000

    active_paths: set[str] = set()
    fresh_paths: set[str] = set()
    expired_active_paths: set[str] = set()
    status_counts: dict[str, int] = {}

    for it in items:
        if not isinstance(it, dict):
            continue

        status = str(it.get("status") or "").strip() or "<missing>"
        status_counts[status] = int(status_counts.get(status) or 0) + 1

        lane = str(it.get("lanePath") or "").strip()
        if not lane:
            continue

        try:
            exp_ms = int(it.get("expiresAtMs")) if it.get("expiresAtMs") is not None else 0
        except Exception:
            exp_ms = 0
        try:
            hb_ms = int(it.get("lastHeartbeatAtMs")) if it.get("lastHeartbeatAtMs") is not None else 0
        except Exception:
            hb_ms = 0

        if status == "active":
            if exp_ms and exp_ms < now:
                expired_active_paths.add(lane)
                continue
            active_paths.add(lane)
            if hb_ms >= fresh_cutoff:
                fresh_paths.add(lane)

    active_lane_paths = sorted(active_paths)
    fresh_lane_paths = sorted(fresh_paths)
    expired_active_lane_paths = sorted(expired_active_paths)

    return {
        "capturedAtMs": now,
        "leaseItems": len(items),
        "statusCounts": status_counts,
        "activeCount": len(active_lane_paths),
        "activeLanePaths": active_lane_paths,
        "freshHeartbeatCount": len(fresh_lane_paths),
        "freshHeartbeatLanePaths": fresh_lane_paths,
        "expiredActiveCount": len(expired_active_lane_paths),
        "expiredActiveLanePaths": expired_active_lane_paths,
        "heartbeatFreshWindowSec": _heartbeat_fresh_sec(),
    }


def _safe_mode_active() -> bool:
    j = _read_json(SAFE_MODE)
    if not isinstance(j, dict):
        return False

    level = str(j.get("level") or "").strip().upper()
    mode = os.getenv("WORKER_KICK_SAFE_BLOCK_LEVEL", "critical").strip().lower()
    if mode not in {"warn", "critical"}:
        mode = "critical"

    if mode == "warn":
        return bool(j.get("safeMode"))

    if level == "CRITICAL":
        return True
    if level == "WARN":
        return False
    return bool(j.get("safeMode"))


def _task_flags() -> tuple[bool, bool]:
    j = _read_json(TASKMASTER)
    if not isinstance(j, dict):
        return (False, False)
    container = j.get("master") if "master" in j else j
    tasks = container.get("tasks") if isinstance(container, dict) else None
    if not isinstance(tasks, list):
        return (False, False)
    has_inprog = any((t.get("status") == "in-progress") for t in tasks if isinstance(t, dict))
    has_pending = any((t.get("status") == "pending") for t in tasks if isinstance(t, dict))
    return (has_inprog, has_pending)


def _configured_worker_ids() -> list[str]:
    raw = os.getenv("WORKER_KICK_JOB_IDS", "").strip()
    if raw:
        out: list[str] = []
        for token in raw.replace(";", ",").split(","):
            jid = token.strip()
            if jid and jid not in out:
                out.append(jid)
        if out:
            return out
    return []


def _discover_worker_ids(jobs_obj: dict | None = None) -> list[str]:
    configured = _configured_worker_ids()
    if configured:
        return configured

    j = jobs_obj if isinstance(jobs_obj, dict) else _read_json(JOBS)
    out: list[str] = []
    if isinstance(j, dict):
        for job in j.get("jobs", []):
            if not isinstance(job, dict):
                continue
            jid = str(job.get("id") or "").strip()
            if not jid:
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


def _worker_jobs():
    j = _read_json_with_retry(JOBS)
    if not isinstance(j, dict):
        return []
    by_id: dict[str, dict] = {}
    for job in j.get("jobs", []):
        if isinstance(job, dict):
            jid = str(job.get("id") or "").strip()
            if jid:
                by_id[jid] = job
    out: list[dict] = []
    for jid in _discover_worker_ids(j):
        job = by_id.get(jid)
        if isinstance(job, dict) and bool(job.get("enabled", True)):
            out.append(job)
    return out


def _worker_state(job_id: str | None = None):
    target_id = (job_id or "").strip()
    for job in _worker_jobs():
        jid = str(job.get("id") or "").strip()
        if target_id:
            if jid == target_id:
                return job
        elif jid == LEGACY_WORKER_JOB_ID:
            return job
    jobs = _worker_jobs()
    if not target_id and jobs:
        return jobs[0]
    return None


def _worker_timeout_ms(job: dict) -> int:
    payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
    timeout_s = payload.get("timeoutSeconds")
    try:
        timeout_s = int(timeout_s) if timeout_s is not None else 900
    except Exception:
        timeout_s = 900
    return max(1, timeout_s) * 1000


def _running_at_ms(job: dict) -> int | None:
    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    running_at = st.get("runningAtMs")
    if running_at is None:
        return None
    try:
        return int(running_at)
    except Exception:
        return None


def _last_run_at_ms(job: dict) -> int | None:
    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    last = st.get("lastRunAtMs")
    if last is None:
        return None
    try:
        return int(last)
    except Exception:
        return None


def _worker_running(job: dict) -> bool:
    running_at = _running_at_ms(job)
    if running_at is None:
        return False
    dur_ms = _now_ms() - running_at
    return dur_ms < (_worker_timeout_ms(job) + RUN_GRACE_SEC * 1000)


def _running_worker_count(jobs: list[dict]) -> int:
    return sum(1 for job in jobs if isinstance(job, dict) and _worker_running(job))


def _worker_lock_stale_by_lane(job: dict, lane_snapshot: dict[str, object]) -> tuple[bool, str]:
    running_at = _running_at_ms(job)
    if running_at is None:
        return (False, "not-running")

    active_count = int(lane_snapshot.get("activeCount") or 0)
    fresh_count = int(lane_snapshot.get("freshHeartbeatCount") or 0)
    if active_count > 0 or fresh_count > 0:
        return (False, "lane-active")

    last_run = _last_run_at_ms(job)
    if last_run is not None and last_run >= running_at:
        return (True, "last-run-ended-no-active-lane")

    running_age_ms = max(0, _now_ms() - running_at)
    if running_age_ms >= (_running_stale_sec() * 1000):
        return (True, "running-lock-stale-no-active-lane")

    return (False, "running-lock-recent-no-active-lane")


def _clear_worker_running(job_id: str) -> bool:
    jobs = _read_json(JOBS)
    if not isinstance(jobs, dict):
        return False
    changed = False
    for j in jobs.get("jobs", []):
        if isinstance(j, dict) and str(j.get("id") or "") == str(job_id):
            st = j.get("state") if isinstance(j.get("state"), dict) else {}
            if st.get("runningAtMs") is not None:
                st["runningAtMs"] = None
                j["state"] = st
                changed = True
            break
    if not changed:
        return False
    try:
        JOBS.write_text(json.dumps(jobs, indent=2) + "\n", encoding="utf-8")
        return True
    except Exception:
        return False


def _worker_ran_recently(job: dict) -> bool:
    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    last = st.get("lastRunAtMs")
    if last is None:
        return False
    try:
        last = int(last)
    except Exception:
        return False
    return (_now_ms() - last) < (RECENT_RUN_SEC * 1000)


def _cooldown_ok() -> bool:
    j = _read_json(LOCK)
    if not isinstance(j, dict):
        return True
    last = j.get("lastKickAtMs")
    try:
        last = int(last) if last is not None else None
    except Exception:
        last = None
    if last is None:
        return True
    return (_now_ms() - last) >= (COOLDOWN_SEC * 1000)


def _append_kick_outcome(entry: dict) -> None:
    try:
        out = str(entry.get("outcome") or "").strip().lower()
        if out not in _OUTCOME_VALUES:
            entry["outcome"] = "error"
        now = _now_ms()
        try:
            ts_ms = int(entry.get("tsMs"))
        except Exception:
            ts_ms = now
        entry["tsMs"] = ts_ms
        entry.setdefault("ts", ts_ms)

        OUTCOMES.parent.mkdir(parents=True, exist_ok=True)
        with OUTCOMES.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        return


def _emit_noop_outcome(
    *,
    reason: str,
    context: dict[str, object],
    outcome: str = "not-due",
    stdout: str = "",
    stderr: str = "",
) -> None:
    ended = _now_ms()
    entry = {
        "startedAtMs": ended,
        "tsMs": ended,
        "kickIndex": 0,
        "kicksPlanned": 0,
        "durationMs": 0,
        "attemptType": "scheduler",
        "outcome": outcome,
        "reason": reason,
        "ok": None,
        "ran": None,
        "exitCode": None,
        "stdout": stdout[-240:],
        "stderr": stderr[-240:],
    }
    entry.update(context or {})
    _append_kick_outcome(entry)


def _parse_json_line(text: str) -> dict | None:
    blob = (text or "").strip()
    if blob.startswith("{"):
        try:
            obj = json.loads(blob)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    for line in (text or "").splitlines()[::-1]:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _set_kick_lock():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps({"lastKickAtMs": _now_ms()}, indent=2) + "\n", encoding="utf-8")


def _extract_text(msg: dict) -> str:
    message = msg.get("message") if isinstance(msg.get("message"), dict) else {}
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for it in content:
            if isinstance(it, dict):
                txt = it.get("text")
                if isinstance(txt, str):
                    parts.append(txt)
        return "\n".join(parts)
    return ""


def _normalize_space(s: str) -> str:
    return " ".join((s or "").strip().split())


def _session_tail(path: str, max_lines: int = 400) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-max_lines:]
    except Exception:
        return []
    return lines


def _latest_subagent_replay_signature() -> tuple[str | None, int]:
    try:
        files = sorted(glob.glob(str(ORCH_SESSIONS / "*.jsonl")), key=os.path.getmtime, reverse=True)
    except Exception:
        files = []
    for path in files[:8]:
        lines = _session_tail(path)
        dup_count: dict[str, int] = {}
        for raw in lines:
            try:
                obj = json.loads(raw)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            txt = _extract_text(obj)
            if not txt:
                continue
            norm = _normalize_space(txt).lower()
            if "subagent" not in norm or "completed" not in norm:
                continue
            sig = hashlib.sha256(norm.encode("utf-8")).hexdigest()
            dup_count[sig] = dup_count.get(sig, 0) + 1
        if not dup_count:
            continue
        sig, count = max(dup_count.items(), key=lambda kv: kv[1])
        if count >= REPLAY_DUP_THRESHOLD:
            return sig, count
    return None, 0


def _ack_load() -> dict:
    j = _read_json(SUBAGENT_ACK)
    if isinstance(j, dict):
        return j
    return {}


def _ack_save(data: dict) -> None:
    SUBAGENT_ACK.parent.mkdir(parents=True, exist_ok=True)
    SUBAGENT_ACK.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _ack_fresh(sig: str) -> bool:
    ack = _ack_load()
    entry = ack.get(sig)
    if not isinstance(entry, dict):
        return False
    seen = entry.get("lastSeenMs")
    try:
        seen = int(seen)
    except Exception:
        return False
    return (_now_ms() - seen) < (REPLAY_ACK_TTL_SEC * 1000)


def _ack_mark(sig: str, count: int) -> None:
    ack = _ack_load()
    ack[sig] = {"lastSeenMs": _now_ms(), "count": int(count)}
    cutoff = _now_ms() - (REPLAY_ACK_TTL_SEC * 1000)
    for k in list(ack.keys()):
        entry = ack.get(k)
        if not isinstance(entry, dict):
            ack.pop(k, None)
            continue
        seen = entry.get("lastSeenMs")
        try:
            seen = int(seen)
        except Exception:
            ack.pop(k, None)
            continue
        if seen < cutoff:
            ack.pop(k, None)
    _ack_save(ack)


def _run_cycle_finalizer_once(job: dict) -> None:
    st = job.get("state") if isinstance(job.get("state"), dict) else {}
    last_run = st.get("lastRunAtMs")
    try:
        last_run = int(last_run) if last_run is not None else None
    except Exception:
        last_run = None
    if not last_run or not LANE_FINALIZER.exists():
        return

    prev = _read_json(FINALIZE_STATE)
    prev_ms = None
    if isinstance(prev, dict):
        try:
            prev_ms = int(prev.get("lastFinalizedRunAtMs")) if prev.get("lastFinalizedRunAtMs") is not None else None
        except Exception:
            prev_ms = None
    if prev_ms is not None and last_run <= prev_ms:
        return

    try:
        subprocess.run(
            ["python3", str(LANE_FINALIZER), "--up-to-ms", str(last_run)],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=12,
        )
    except Exception:
        return

    FINALIZE_STATE.parent.mkdir(parents=True, exist_ok=True)
    FINALIZE_STATE.write_text(json.dumps({"lastFinalizedRunAtMs": last_run}, indent=2) + "\n", encoding="utf-8")


def _run_envelope_guard() -> dict[str, object]:
    if not ENVELOPE_GUARD.exists():
        return {}

    try:
        p = subprocess.run(
            ["python3", str(ENVELOPE_GUARD), "--json"],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except Exception:
        return {}

    out = (p.stdout or "").strip()
    if not out:
        return {}

    for line in reversed(out.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if isinstance(obj, dict):
            return obj

    return {}


def _run_cron_once(job_id: str, timeout_sec: int) -> dict[str, object]:
    started = _now_ms()
    stdout = ""
    stderr = ""
    exit_code: int | None = None
    timed_out = False
    ok = None
    ran = None
    reason = ""

    try:
        env = os.environ.copy()
        env.setdefault("OPENCLAW_STATE_DIR", str(ROOT))
        p = subprocess.run(
            ["/usr/local/bin/openclaw", "cron", "run", str(job_id)],
            check=False,
            capture_output=True,
            text=True,
            timeout=max(5, int(timeout_sec)),
            env=env,
        )
        exit_code = int(p.returncode)
        stdout = (p.stdout or "").strip()
        stderr = (p.stderr or "").strip()

        obj = _parse_json_line(stdout)
        if isinstance(obj, dict):
            ok = obj.get("ok")
            ran = obj.get("ran")
            reason = str(obj.get("reason") or "").strip()
        elif stderr:
            reason = stderr.splitlines()[-1].strip()
        elif stdout:
            reason = stdout.splitlines()[-1].strip()
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stderr = str(exc)
        reason = "timeout"
    except Exception as exc:
        stderr = str(exc)
        reason = "exception"

    ended = _now_ms()
    return {
        "jobId": str(job_id),
        "startedAtMs": started,
        "endedAtMs": ended,
        "durationMs": max(0, ended - started),
        "ok": ok,
        "ran": ran,
        "reasonRaw": reason,
        "exitCode": exit_code,
        "timedOut": timed_out,
        "stdout": stdout,
        "stderr": stderr,
    }


def _classify_cron_result(result: dict[str, object]) -> tuple[str, str]:
    if bool(result.get("timedOut")):
        return ("timeout", "timeout")

    ok = result.get("ok")
    ran = result.get("ran")
    reason_raw = str(result.get("reasonRaw") or "").strip()
    reason_norm = reason_raw.lower()

    exit_code = result.get("exitCode")
    try:
        exit_code_i = int(exit_code) if exit_code is not None else 0
    except Exception:
        exit_code_i = 0

    if exit_code_i != 0:
        return ("error", reason_raw or f"exit_{exit_code_i}")

    if ok is True and ran is True:
        return ("ran", reason_raw or "ran")

    if ok is True and ran is False:
        if reason_norm in {"already-running", "already_running"}:
            return ("already-running", "already-running")
        if reason_norm in {"not-due", "not_due"}:
            return ("not-due", "not-due")
        return ("error", reason_raw or "not-ran")

    return ("error", reason_raw or "invalid_response")


def _job_sort_key(job: dict) -> tuple[int, int]:
    running = 1 if _worker_running(job) else 0
    last_run = _last_run_at_ms(job)
    try:
        last_run_i = int(last_run) if last_run is not None else 0
    except Exception:
        last_run_i = 0
    return (running, last_run_i)


def _dispatch_job_ids(worker_jobs: list[dict]) -> list[str]:
    out: list[str] = []
    for job in sorted(worker_jobs, key=_job_sort_key):
        jid = str(job.get("id") or "").strip()
        if jid and jid not in out:
            out.append(jid)
    return out


def _trigger_worker_runs(kicks: int, context: dict[str, object], worker_jobs: list[dict]) -> list[dict[str, object]]:
    kicks = max(0, int(kicks))
    out: list[dict[str, object]] = []
    dispatch_ids = _dispatch_job_ids(worker_jobs)
    if kicks <= 0 or not dispatch_ids:
        return out

    for idx in range(kicks):
        lane_snapshot = _lane_snapshot()
        attempt_ctx = dict(context or {})
        attempt_ctx.update(
            {
                "laneSnapshot": lane_snapshot,
                "activeLanes": int(lane_snapshot.get("activeCount") or 0),
                "freshHeartbeatLanes": int(lane_snapshot.get("freshHeartbeatCount") or 0),
            }
        )

        job_id = dispatch_ids[idx % len(dispatch_ids)]
        attempt_ctx["jobId"] = job_id
        result = _run_cron_once(job_id, _cron_run_timeout_sec())
        outcome, reason = _classify_cron_result(result)

        retried = False
        retry_outcome = ""
        retry_reason = ""
        lock_stale = False
        lock_reason = ""
        recovered = False

        if outcome == "already-running":
            job_now = _worker_state(job_id)
            if isinstance(job_now, dict):
                lock_stale, lock_reason = _worker_lock_stale_by_lane(job_now, lane_snapshot)
                if lock_stale and _clear_worker_running(job_id):
                    recovered = True
                    retried = True
                    retry = _run_cron_once(job_id, _cron_run_timeout_sec())
                    retry_outcome, retry_reason = _classify_cron_result(retry)
                    result = retry
                    outcome = retry_outcome
                    reason = f"retry_after_lock_clear:{retry_reason}"

        ended = int(result.get("endedAtMs") or _now_ms())
        entry = {
            "jobId": job_id,
            "startedAtMs": int(result.get("startedAtMs") or ended),
            "tsMs": ended,
            "kickIndex": idx + 1,
            "kicksPlanned": kicks,
            "durationMs": int(result.get("durationMs") or 0),
            "attemptType": "cron.run",
            "outcome": outcome,
            "reason": reason,
            "reasonRaw": str(result.get("reasonRaw") or ""),
            "ok": result.get("ok"),
            "ran": result.get("ran"),
            "exitCode": result.get("exitCode"),
            "stdout": str(result.get("stdout") or "")[-240:],
            "stderr": str(result.get("stderr") or "")[-240:],
            "retryAfterLockClear": retried,
            "retryOutcome": retry_outcome,
            "retryReason": retry_reason,
            "lockStaleByLane": lock_stale,
            "lockStaleReason": lock_reason,
            "runningLockRecovered": recovered,
        }
        entry.update(attempt_ctx)
        _append_kick_outcome(entry)
        out.append(entry)

        time.sleep(0.2)

    return out


def main() -> int:
    guard = _run_envelope_guard()
    force_kick = bool(guard.get("forceKick")) if isinstance(guard, dict) else False
    force_reason = "contract"
    if isinstance(guard, dict) and guard.get("forceReason"):
        force_reason = str(guard.get("forceReason"))

    lane_snapshot = _lane_snapshot()
    base_context: dict[str, object] = {
        "forceKick": bool(force_kick),
        "forceReason": force_reason,
        "laneSnapshot": lane_snapshot,
        "activeLanes": int(lane_snapshot.get("activeCount") or 0),
        "freshHeartbeatLanes": int(lane_snapshot.get("freshHeartbeatCount") or 0),
        "targetLanes": _target_lanes(),
    }

    if _safe_mode_active():
        _emit_noop_outcome(reason="safe_mode_active", context=base_context, outcome="not-due")
        print("NO_REPLY")
        return 0

    has_inprog, has_pending = _task_flags()
    if not has_inprog and not has_pending:
        _emit_noop_outcome(reason="no_tasks_available", context=base_context, outcome="not-due")
        print("NO_REPLY")
        return 0

    worker_jobs = _worker_jobs()
    if not worker_jobs:
        _emit_noop_outcome(reason="worker_job_missing", context=base_context, outcome="error")
        print("NO_REPLY")
        return 0
    worker_job_ids = [str(job.get("id") or "") for job in worker_jobs if isinstance(job, dict)]

    for job in worker_jobs:
        _run_cycle_finalizer_once(job)

    # Replay-loop guard: if same subagent completion prompt is repeating,
    # mark it as acked and clear stale running state so next worker run can proceed.
    replay_sig, replay_count = _latest_subagent_replay_signature()
    if replay_sig is not None and not _ack_fresh(replay_sig):
        _ack_mark(replay_sig, replay_count)
        cleared = False
        for job_id in worker_job_ids:
            if job_id and _clear_worker_running(job_id):
                cleared = True
        if cleared:
            worker_jobs = _worker_jobs() or worker_jobs

    # Legacy stale-marker self-heal: timeout + grace.
    cleared_stale = False
    for job in worker_jobs:
        running_at = _running_at_ms(job)
        if running_at is None:
            continue
        if (_now_ms() - running_at) >= (_worker_timeout_ms(job) + RUN_GRACE_SEC * 1000):
            job_id = str(job.get("id") or "")
            if job_id and _clear_worker_running(job_id):
                cleared_stale = True
    if cleared_stale:
        worker_jobs = _worker_jobs() or worker_jobs

    lane_snapshot = _lane_snapshot()
    active_lanes = int(lane_snapshot.get("activeCount") or 0)
    target_lanes_requested = _target_lanes()
    target_lanes = max(1, min(int(target_lanes_requested), max(1, len(worker_jobs))))
    running_workers = _running_worker_count(worker_jobs)
    missing_lanes = max(0, target_lanes - running_workers)
    running_now = running_workers > 0

    context: dict[str, object] = {
        "laneSnapshot": lane_snapshot,
        "activeLanes": active_lanes,
        "freshHeartbeatLanes": int(lane_snapshot.get("freshHeartbeatCount") or 0),
        "workerJobIds": worker_job_ids,
        "workerJobCount": len(worker_job_ids),
        "runningWorkerJobs": running_workers,
        "targetLanesRequested": target_lanes_requested,
        "targetLanes": target_lanes,
        "missingLanes": missing_lanes,
        "runningNow": running_now,
        "forceKick": bool(force_kick),
        "forceReason": force_reason,
    }

    # Lane-semantics admission recovery: running lock is stale if no active/fresh lane
    # and last run has ended (or lock age exceeded threshold).
    stale_checks: list[dict[str, object]] = []
    if running_now:
        any_recovered = False
        for job in worker_jobs:
            if not _worker_running(job):
                continue
            job_id = str(job.get("id") or "")
            stale_lock, stale_reason = _worker_lock_stale_by_lane(job, lane_snapshot)
            recovered = False
            if stale_lock and job_id:
                recovered = _clear_worker_running(job_id)
                any_recovered = any_recovered or recovered
            stale_checks.append(
                {
                    "jobId": job_id,
                    "stale": stale_lock,
                    "reason": stale_reason,
                    "recovered": recovered,
                }
            )
        if any_recovered:
            worker_jobs = _worker_jobs() or worker_jobs
            running_workers = _running_worker_count(worker_jobs)
            missing_lanes = max(0, target_lanes - running_workers)
            running_now = running_workers > 0
            context["runningWorkerJobs"] = running_workers
            context["missingLanes"] = missing_lanes
            context["runningNow"] = running_now
        if stale_checks:
            context["runningLockChecks"] = stale_checks[:4]

    if (not force_kick) and running_now and missing_lanes <= 0:
        _emit_noop_outcome(reason="already-running-lanes-covered", context=context, outcome="already-running")
        print("NO_REPLY")
        return 0

    normal_mode = (missing_lanes <= 0) and (not force_kick)
    if normal_mode and any(_worker_ran_recently(j) for j in worker_jobs):
        _emit_noop_outcome(reason="recent-run", context=context, outcome="not-due")
        print("NO_REPLY")
        return 0

    if normal_mode and not _cooldown_ok():
        _emit_noop_outcome(reason="cooldown", context=context, outcome="not-due")
        print("NO_REPLY")
        return 0

    kicks = 1
    if missing_lanes > 0:
        kicks = missing_lanes
    elif force_kick:
        idle_slots = max(0, target_lanes - running_workers)
        kicks = max(1, idle_slots or 1)

    kicks = max(1, min(kicks, target_lanes, max(1, len(worker_jobs))))

    _set_kick_lock()
    _trigger_worker_runs(kicks, context, worker_jobs)

    if force_kick:
        print(
            f"KICKED count={kicks} lanes_active={active_lanes} "
            f"target={target_lanes} missing={missing_lanes} running_workers={running_workers} force={force_reason}"
        )
    else:
        print(
            f"KICKED count={kicks} lanes_active={active_lanes} "
            f"target={target_lanes} missing={missing_lanes} running_workers={running_workers}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
