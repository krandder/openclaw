#!/usr/bin/env python3
"""Ops heartbeat sender (deterministic).

Goal: every ~5 minutes, provide Kas a short, reliable view of:
- whether the key cron workers are running
- what task the worker is currently focused on
- the last TASK_LOG activity line
- whether host safe-mode is active

This intentionally avoids LLM/tool orchestration and uses `openclaw message send`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG = WORKSPACE / "TASK_LOG.md"
SAFE_MODE_JSON = WORKSPACE / "data" / "safe_mode.json"
CRON_JOBS_JSON = Path("/home/ubuntu/.openclaw/cron/jobs.json")
TIMEBOX_GUARD = WORKSPACE / "scripts" / "task_timebox_guard.py"
CONTEXT_GUARDIAN_PROBE = WORKSPACE / "scripts" / "context_guardian_probe.py"
CONTEXT_GUARDIAN_ENFORCE = WORKSPACE / "scripts" / "context_guardian_enforce.py"
MODELS_GUARD = WORKSPACE / "scripts" / "models_guard.py"
CRON_PAYLOAD_LINT = WORKSPACE / "scripts" / "cron_payload_lint.py"
CRON_DELIVERY_NORMALIZE = WORKSPACE / "scripts" / "cron_delivery_normalize.py"
ANNOUNCE_RETRY_NORMALIZE = WORKSPACE / "scripts" / "announce_retry_normalize.py"
CRON_HEALTH_REFRESH_GUARD = WORKSPACE / "scripts" / "cron_health_refresh_guard.py"
CRON_AUTO_DEGRADE_GUARD = WORKSPACE / "scripts" / "cron_auto_degrade_guard.py"
MODELS_GUARD_EVENTS = WORKSPACE / "data" / "ops" / "models_guard_events.jsonl"
MODELS_GUARD_EVENTS_TTL_S = 6 * 3600
CACHE_DIR = WORKSPACE / "data" / "cache"
CONTEXT_CACHE = CACHE_DIR / "context_guardian_probe.json"
CONTEXT_CACHE_TTL_S = 90
CRON_RUNS_DIR = Path("/home/ubuntu/.openclaw/cron/runs")
OPS_ALERT_WINDOW_MIN = 60

# Key cron job ids (instance-specific)
JOB_TASK_WORKER = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"
JOB_PROGRESS_PING = "ef5d92b1-031c-40de-b95e-697915c92c9e"
JOB_HOST_SAFETY = "f882cf04-9d94-468f-87b2-561cf8aaa834"

LOG_RE = re.compile(
    r"^(?P<ts>\S+)\s+\|\s+T(?P<id>\d+)\s+\|\s+(?P<action>[^|]+)\|\s+(?P<rest>.*)$"
)
STATUS_RE = re.compile(r"\bstatus=(?P<status>[a-z-]+)\b")
NEXT_RE = re.compile(r"\bnext=(?P<next>[^|]+)")

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _cache_get(path: Path, ttl_s: int) -> Any | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    except Exception:
        return None

    age_s = (_utc_now() - dt.datetime.fromtimestamp(st.st_mtime, tz=dt.timezone.utc)).total_seconds()
    if age_s > ttl_s:
        return None

    try:
        return _read_json(path)
    except Exception:
        return None


def _cache_set(path: Path, obj: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    except Exception:
        # cache is best-effort
        return


def _fmt_age_minutes(age_s: float | None) -> str:
    if age_s is None:
        return "n/a"
    return f"{max(0, int(age_s // 60))}m"


def _pick_focus_task(tasks: list[dict]) -> dict | None:
    inprog = [t for t in tasks if t.get("status") == "in-progress"]
    if inprog:
        inprog.sort(key=lambda t: int(t.get("id") or 10**9))
        return inprog[0]
    pending = [t for t in tasks if t.get("status") == "pending"]
    if pending:
        pending.sort(
            key=lambda t: (
                PRIORITY_ORDER.get(str(t.get("priority") or "").strip().lower(), 9),
                int(t.get("id") or 10**9),
            )
        )
        return pending[0]
    return None


def _tail_last_activity_line() -> str | None:
    if not TASK_LOG.exists():
        return None
    lines = [ln.rstrip("\n") for ln in TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()]
    for ln in reversed(lines):
        if ln.strip():
            return ln
    return None


def _summarize_task_log_line(line: str) -> str:
    m = LOG_RE.match(line)
    if not m:
        return line[:220]

    ts = m.group("ts")
    tid = m.group("id")
    action = m.group("action").strip()
    rest = m.group("rest")

    # Summary = first pipe segment, truncated.
    summary = rest.split(" | ", 1)[0].strip()
    if len(summary) > 160:
        summary = summary[:157] + "..."

    status_m = STATUS_RE.search(rest)
    status_s = status_m.group("status") if status_m else "?"

    next_m = NEXT_RE.search(rest)
    next_s = (next_m.group("next").strip() if next_m else "").strip()
    if len(next_s) > 120:
        next_s = next_s[:117] + "..."

    base = f"{ts} T{tid} {action} status={status_s}: {summary}"
    if next_s:
        base += f" | next={next_s}"
    return base


def _cron_job_state(job_id: str) -> dict[str, Any] | None:
    if not CRON_JOBS_JSON.exists():
        return None
    data = _read_json(CRON_JOBS_JSON)
    jobs = data.get("jobs", data)
    for j in jobs:
        if j.get("id") == job_id:
            st = j.get("state") or {}
            return {
                "enabled": j.get("enabled"),
                "nextRunAtMs": st.get("nextRunAtMs"),
                "lastRunAtMs": st.get("lastRunAtMs"),
                "lastStatus": st.get("lastStatus"),
                "lastDurationMs": st.get("lastDurationMs"),
                "consecutiveErrors": st.get("consecutiveErrors"),
                "lastError": st.get("lastError"),
            }
    return None


def _fmt_job_line(name: str, st: dict[str, Any] | None, now: dt.datetime) -> str:
    if not st:
        return f"{name}: unknown"

    last_run_ms = st.get("lastRunAtMs")
    last_run_age_s = None
    if last_run_ms:
        last_run_dt = dt.datetime.fromtimestamp(last_run_ms / 1000, tz=dt.timezone.utc)
        last_run_age_s = (now - last_run_dt).total_seconds()

    dur_ms = st.get("lastDurationMs")
    dur_s = f"{int(dur_ms/1000)}s" if isinstance(dur_ms, (int, float)) else "n/a"

    status = st.get("lastStatus") or "?"
    errs = st.get("consecutiveErrors")
    errs_s = f" err={errs}" if errs not in (None, 0) else ""

    err_msg = ""
    if status != "ok":
        le = st.get("lastError")
        le = re.sub(r"\s+", " ", str(le or "")).strip()
        if le:
            if len(le) > 120:
                le = le[:117] + "..."
            err_msg = f' error="{le}"'

    return f"{name}: {status}{errs_s} last={_fmt_age_minutes(last_run_age_s)} dur={dur_s}{err_msg}"


def _recent_cron_run_events(*, window_minutes: int = OPS_ALERT_WINDOW_MIN) -> list[dict[str, Any]]:
    if not CRON_RUNS_DIR.exists():
        return []

    cutoff_ms = int((_utc_now() - dt.timedelta(minutes=window_minutes)).timestamp() * 1000)
    events: list[dict[str, Any]] = []

    for fp in CRON_RUNS_DIR.glob("*.jsonl"):
        try:
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue

        for ln in reversed(lines):
            ln = ln.strip()
            if not ln:
                continue
            try:
                row = json.loads(ln)
            except Exception:
                continue

            ts = row.get("ts")
            if not isinstance(ts, (int, float)):
                continue
            ts = int(ts)
            if ts < cutoff_ms:
                break

            status = str(row.get("status") or "").strip().lower()
            if status == "ok":
                events.append({"status": status, "error": "", "durationMs": row.get("durationMs")})
                continue

            err = row.get("error")
            if err is None:
                err = row.get("summary")
            err = re.sub(r"\s+", " ", str(err or "")).strip().lower()
            events.append({"status": status, "error": err, "durationMs": row.get("durationMs")})

    return events


def _ops_alerts_line() -> str:
    events = _recent_cron_run_events(window_minutes=OPS_ALERT_WINDOW_MIN)
    if not events:
        return "opsAlerts: unknown (no recent run history)"

    total = len(events)
    announce_err = 0
    ws_timeout = 0
    deactivating_samples: list[float] = []

    for e in events:
        err = e.get("error") or ""
        status = e.get("status") or ""
        if "announce" in err and ("error" in err or "failed" in err or status != "ok"):
            announce_err += 1
        if "handshake" in err and "timeout" in err:
            ws_timeout += 1
        if "deactivating" in err:
            dur_ms = e.get("durationMs")
            if isinstance(dur_ms, (int, float)):
                deactivating_samples.append(float(dur_ms) / 1000.0)

    announce_rate = announce_err / total
    ws_rate = ws_timeout / total
    deact_s = max(deactivating_samples) if deactivating_samples else 0.0

    level = "OK"
    hints: list[str] = []

    if announce_rate >= 0.10:
        level = "CRIT"
        hints.append("run announce_retry_normalize + inspect failing announce jobs")
    elif announce_rate >= 0.03:
        level = "WARN"
        hints.append("check announce queue failures in cron runs")

    if ws_rate >= 0.05:
        level = "CRIT" if level != "CRIT" else level
        hints.append("check gateway ws relay/network saturation")
    elif ws_rate >= 0.02 and level == "OK":
        level = "WARN"
        hints.append("monitor ws handshake timeouts")

    if deact_s >= 300:
        level = "CRIT"
        hints.append("service deactivating >5m: restart gateway + inspect logs")
    elif deact_s >= 120 and level == "OK":
        level = "WARN"
        hints.append("service deactivating >2m: inspect scheduler pressure")

    hint_s = "; ".join(hints) if hints else "none"
    return (
        f"opsAlerts: {level} "
        f"announce_queue_error_rate={announce_rate:.1%} "
        f"ws_handshake_timeout_rate={ws_rate:.1%} "
        f"service_deactivating_duration={int(deact_s)}s "
        f"window={OPS_ALERT_WINDOW_MIN}m hints={hint_s}"
    )


def _models_line() -> str:
    """Return one-line model/auth status summary."""
    try:
        p = subprocess.run(
            ["/usr/local/bin/openclaw", "models", "status", "--json"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except Exception:
        return "models: unknown"

    out = (p.stdout or "").strip()
    start = out.find("{")
    end = out.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return "models: unknown"

    try:
        data = json.loads(out[start : end + 1])
    except Exception:
        return "models: unknown"

    resolved = str(data.get("resolvedDefault") or data.get("defaultModel") or "?").strip()
    fallbacks = data.get("fallbacks") or []
    if not isinstance(fallbacks, list):
        fallbacks = []
    missing = (data.get("auth") or {}).get("missingProvidersInUse") or []
    if not isinstance(missing, list):
        missing = []
    miss_s = ",".join(str(x) for x in missing) if missing else "none"
    return f"models: {resolved} fallbacks={len(fallbacks)} missingProviders={miss_s}"


def _cron_delivery_runtime_guard_line() -> str:
    """Best-effort runtime guard: normalize invalid delivery fields in live jobs.json.

    This is intentionally quiet when no changes are needed.
    """
    if not CRON_DELIVERY_NORMALIZE.exists():
        return "cronDeliveryGuard: unknown (missing cron_delivery_normalize.py)"

    try:
        p = subprocess.run(
            ["python3", str(CRON_DELIVERY_NORMALIZE)],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except subprocess.TimeoutExpired:
        return "cronDeliveryGuard: unknown (timeout)"
    except Exception:
        return "cronDeliveryGuard: unknown (error)"

    out = (p.stdout or "").strip()
    if not out or out == "NO_REPLY":
        return "cronDeliveryGuard: clean"

    first = out.splitlines()[0].strip()
    if len(first) > 150:
        first = first[:147] + "..."
    return f"cronDeliveryGuard: normalized ({first})"


def _announce_retry_runtime_guard_line() -> str:
    """Best-effort runtime guard: stop non-retryable announce retry storms."""
    if not ANNOUNCE_RETRY_NORMALIZE.exists():
        return "announceRetryGuard: unknown (missing announce_retry_normalize.py)"

    try:
        p = subprocess.run(
            ["python3", str(ANNOUNCE_RETRY_NORMALIZE)],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except subprocess.TimeoutExpired:
        return "announceRetryGuard: unknown (timeout)"
    except Exception:
        return "announceRetryGuard: unknown (error)"

    out = (p.stdout or "").strip()
    if not out or out == "NO_REPLY":
        return "announceRetryGuard: clean"

    first = out.splitlines()[0].strip()
    if len(first) > 150:
        first = first[:147] + "..."
    return f"announceRetryGuard: normalized ({first})"


def _cron_health_refresh_guard_line() -> str:
    """Best-effort freshness guard for data/cron-health.json generatedAt."""
    if not CRON_HEALTH_REFRESH_GUARD.exists():
        return "cronHealthRefresh: unknown (missing cron_health_refresh_guard.py)"

    try:
        p = subprocess.run(
            ["python3", str(CRON_HEALTH_REFRESH_GUARD), "--max-age-minutes", "10", "--apply"],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return "cronHealthRefresh: unknown (timeout)"
    except Exception:
        return "cronHealthRefresh: unknown (error)"

    out = (p.stdout or "").strip()
    if not out or out == "NO_REPLY":
        return "cronHealthRefresh: fresh"

    first = out.splitlines()[0].strip()
    if first.startswith("STALE"):
        return "cronHealthRefresh: refreshed"
    if len(first) > 150:
        first = first[:147] + "..."
    return f"cronHealthRefresh: {first or 'updated'}"


def _cron_auto_degrade_guard_line() -> str:
    """Best-effort repeated-error auto-degrade enforcement for agentTurn cron jobs."""
    if not CRON_AUTO_DEGRADE_GUARD.exists():
        return "cronAutoDegrade: unknown (missing cron_auto_degrade_guard.py)"

    try:
        p = subprocess.run(
            ["python3", str(CRON_AUTO_DEGRADE_GUARD), "--apply"],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except subprocess.TimeoutExpired:
        return "cronAutoDegrade: unknown (timeout)"
    except Exception:
        return "cronAutoDegrade: unknown (error)"

    out = (p.stdout or "").strip()
    if not out or out == "NO_REPLY":
        return "cronAutoDegrade: clean"

    first = out.splitlines()[0].strip()
    if len(first) > 150:
        first = first[:147] + "..."
    return f"cronAutoDegrade: applied ({first})"


def _cron_payload_lint_line() -> str:
    """Return one-line lint summary; surface WARN/FAIL at heartbeat level."""
    if not CRON_PAYLOAD_LINT.exists():
        return "cronLint: unknown (missing cron_payload_lint.py)"

    try:
        p = subprocess.run(
            ["python3", str(CRON_PAYLOAD_LINT)],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except subprocess.TimeoutExpired:
        return "cronLint: unknown (timeout)"
    except Exception:
        return "cronLint: unknown (error)"

    out = (p.stdout or "").strip()
    if not out:
        return "cronLint: unknown"

    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    summary = next((ln for ln in reversed(lines) if ln.startswith("summary ")), None)
    if not summary:
        return "cronLint: unknown"

    m_fail = re.search(r"\bfail=(\d+)\b", summary)
    m_warn = re.search(r"\bwarn=(\d+)\b", summary)
    fail_n = int(m_fail.group(1)) if m_fail else 0
    warn_n = int(m_warn.group(1)) if m_warn else 0

    top_issue = next((ln for ln in lines if ln.startswith("FAIL ") or ln.startswith("WARN ")), None)
    if top_issue:
        if len(top_issue) > 150:
            top_issue = top_issue[:147] + "..."
        return f"cronLint: fail={fail_n} warn={warn_n} top={top_issue}"
    return f"cronLint: fail={fail_n} warn={warn_n}"


def _context_guardian_line() -> str:
    """Return a one-line context risk summary for orchestrator:main.

    Cached for a short TTL to avoid repeatedly scanning large session artifacts.
    """
    cached = _cache_get(CONTEXT_CACHE, CONTEXT_CACHE_TTL_S)
    if isinstance(cached, dict) and isinstance(cached.get("line"), str):
        return cached["line"]

    if not CONTEXT_GUARDIAN_PROBE.exists():
        return "context: unknown (missing context_guardian_probe.py)"

    try:
        p = subprocess.run(
            [str(CONTEXT_GUARDIAN_PROBE), "orchestrator-main"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except subprocess.TimeoutExpired:
        return "context: unknown (probe timeout)"
    except Exception:
        return "context: unknown (probe error)"

    out = (p.stdout or "").strip()
    if out == "NO_REPLY" or out == "":
        line = "context: CLEAR"
        _cache_set(CONTEXT_CACHE, {"line": line})
        return line

    # Expected: "LEVEL session=... tokenEstimate=... contextTokens=... historyChars=..."
    first = out.splitlines()[0].strip()
    line = f"context: {first}"
    _cache_set(CONTEXT_CACHE, {"line": line})
    return line


def _safe_mode_line(now: dt.datetime) -> str:
    if not SAFE_MODE_JSON.exists():
        return "safeMode: unknown (missing safe_mode.json)"
    try:
        data = _read_json(SAFE_MODE_JSON)
    except Exception:
        return "safeMode: unknown (unreadable safe_mode.json)"

    safe = bool(data.get("safeMode"))
    level = data.get("level") or "?"
    triggers = data.get("triggers") or []

    updated_at = data.get("updatedAt")
    age_s = None
    if isinstance(updated_at, (int, float)):
        age_s = (now - dt.datetime.fromtimestamp(float(updated_at), tz=dt.timezone.utc)).total_seconds()

    trig_s = ",".join(triggers) if triggers else "none"
    return f"safeMode: {str(safe).lower()} ({level}) age={_fmt_age_minutes(age_s)} triggers={trig_s}"


def _maybe_enforce_context_trim() -> str | None:
    """Best-effort context transcript pruning.

    This runs a conservative deterministic enforcer that can soft-trim the
    orchestrator:main session JSONL when context level is COMPACT/EMERGENCY.

    Returns a short note string only when something actually happened (or on
    error). Otherwise returns None.
    """

    if not CONTEXT_GUARDIAN_ENFORCE.exists():
        return None

    try:
        p = subprocess.run(
            [str(CONTEXT_GUARDIAN_ENFORCE), "--apply", "--quiet"],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
        )
        out = (p.stdout or "").strip()
        if p.returncode != 0:
            return "contextTrim: error"
        if out and out != "NO_REPLY":
            return f"contextTrim: {out.splitlines()[0][:200]}"
    except Exception:
        return "contextTrim: error"

    return None


def build_message() -> str:
    now = _utc_now()

    # Model guard: prevent worker stalls on invalid model/fallback config.
    models_note = None
    if MODELS_GUARD.exists():
        try:
            p = subprocess.run(
                ["python3", str(MODELS_GUARD), "--apply", "--quiet"],
                cwd=str(WORKSPACE),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
            out = (p.stdout or "").strip()
            if out and out != "NO_REPLY":
                models_note = out.splitlines()[0][:200]
        except Exception:
            models_note = "models_guard_error"



    # Surface last models_guard repair (if it happened outside this heartbeat tick).
    models_last_event = None
    try:
        if MODELS_GUARD_EVENTS.exists():
            last = None
            with MODELS_GUARD_EVENTS.open('r', encoding='utf-8', errors='replace') as f:
                for ln in f:
                    ln = ln.strip()
                    if ln:
                        last = ln
            if last:
                import json as _json
                import datetime as _dt
                evt = _json.loads(last)
                ts = str(evt.get('ts') or '').strip()
                note = str(evt.get('note') or '').strip()
                if ts.endswith('Z'):
                    ts = ts[:-1] + '+00:00'
                if ts and note:
                    tdt = _dt.datetime.fromisoformat(ts)
                    age_s = (_utc_now() - tdt).total_seconds()
                    if 0 <= age_s <= MODELS_GUARD_EVENTS_TTL_S:
                        models_last_event = f"modelsGuardLast: {note}"
    except Exception:
        models_last_event = None

    # Enforce task timebox deterministically (independent of LLM worker).
    timebox_note = None
    if TIMEBOX_GUARD.exists():
        try:
            p = subprocess.run(
                ["python3", str(TIMEBOX_GUARD), "--max-minutes", "40"],
                cwd=str(WORKSPACE),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
            out = (p.stdout or "").strip()
            if out and out != "NO_REPLY":
                timebox_note = out.splitlines()[0][:200]
        except Exception:
            timebox_note = "timebox_guard_error"


    # Best-effort: keep the main transcript from ballooning.
    # NOTE: do this *before* other expensive operations.
    context_trim_note = _maybe_enforce_context_trim()


    # Task focus
    focus = None
    pending = inprog = blocked = stuck = 0
    if TASKS_JSON.exists():
        try:
            data = _read_json(TASKS_JSON)
            tasks = data.get("master", {}).get("tasks", [])
            pending = sum(1 for t in tasks if t.get("status") == "pending")
            inprog = sum(1 for t in tasks if t.get("status") == "in-progress")
            blocked = sum(1 for t in tasks if t.get("status") == "blocked")
            stuck = sum(1 for t in tasks if t.get("status") == "stuck")
            focus = _pick_focus_task(tasks)
        except Exception:
            focus = None

    focus_s = "none"
    if focus:
        focus_s = f"T{focus.get('id')} [{focus.get('status')}] {str(focus.get('title') or '').strip()}"

    # Last activity
    last_line = _tail_last_activity_line()
    last_s = _summarize_task_log_line(last_line) if last_line else "(no TASK_LOG activity)"

    # Cron states
    st_worker = _cron_job_state(JOB_TASK_WORKER)
    st_ping = _cron_job_state(JOB_PROGRESS_PING)
    st_safety = _cron_job_state(JOB_HOST_SAFETY)

    lines: list[str] = []
    lines.append(f"Objective: Keep ops heartbeat deterministic and low-noise ({now.strftime('%Y-%m-%d %H:%M UTC')}).")
    lines.append(f"Current step: focus={focus_s}; tasks pending={pending} in_progress={inprog} blocked={blocked} stuck={stuck}.")

    evidence_parts: list[str] = []
    evidence_parts.append(_safe_mode_line(now))
    if models_note:
        evidence_parts.append(f"modelsGuard: {models_note}")
    if models_last_event and not models_note:
        evidence_parts.append(models_last_event)
    if timebox_note:
        evidence_parts.append(f"timebox: {timebox_note}")
    if context_trim_note:
        evidence_parts.append(context_trim_note)
    evidence_parts.append(_context_guardian_line())
    evidence_parts.append(_ops_alerts_line())
    evidence_parts.append(_models_line())
    evidence_parts.append(_cron_delivery_runtime_guard_line())
    evidence_parts.append(_announce_retry_runtime_guard_line())
    evidence_parts.append(_cron_health_refresh_guard_line())
    evidence_parts.append(_cron_auto_degrade_guard_line())
    evidence_parts.append(_cron_payload_lint_line())
    evidence_parts.append(_fmt_job_line("worker", st_worker, now))
    evidence_parts.append(_fmt_job_line("ping", st_ping, now))
    evidence_parts.append(_fmt_job_line("safety", st_safety, now))
    evidence_parts.append(f"last={last_s}")
    lines.append("Evidence: " + " || ".join(evidence_parts))

    done_criteria = [
        "all key jobs report ok with no growing error streak",
        "safeMode remains false (or trigger is explicit)",
        "updates remain delta-only without duplicate chatter",
    ]
    lines.append("Done criteria: " + "; ".join(done_criteria) + ".")

    return "\n".join(lines)


def send_message(*, channel: str, target: str, silent: bool, message: str, dry_run: bool) -> int:
    if dry_run:
        print(message)
        return 0

    cmd = [
        "/usr/local/bin/openclaw",
        "message",
        "send",
        "--channel",
        channel,
        "--target",
        target,
        "--message",
        message,
    ]
    if silent:
        cmd.append("--silent")

    # Ensure predictable env for systemd.
    env = dict(os.environ)
    env.setdefault("HOME", "/home/ubuntu")

    p = subprocess.run(cmd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        sys.stderr.write(p.stdout)
        return p.returncode
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="OpenClaw ops heartbeat sender")
    ap.add_argument("--channel", default="telegram")
    ap.add_argument("--target", required=True, help="Telegram chat id / @username")
    ap.add_argument("--silent", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    msg = build_message()
    return send_message(channel=args.channel, target=args.target, silent=args.silent, message=msg, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
