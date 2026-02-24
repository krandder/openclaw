#!/usr/bin/env python3
"""Taskmaster dashboard (read/write).

Security model:
- Binds to Tailscale IP only (DASH_BIND).
- Write operations require a shared token via header: X-Auth-Token == DASH_TOKEN.

This intentionally keeps scope small: status changes + append-only notes.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import time
import subprocess
import threading
import html
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, quote
from collections import deque

ROOT = Path("/home/ubuntu/.openclaw/workspace")
EXPORTER = ROOT / "scripts/task_state_export.py"
STATE = ROOT / "data/task-dashboard/state.json"
STATE_LASTGOOD = ROOT / "data/task-dashboard/state.lastgood.json"
TASKMASTER = ROOT / ".taskmaster/tasks/tasks.json"
TASK_LOG = ROOT / "TASK_LOG.md"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"
EVENTS = ROOT / "data/task-dashboard/events.jsonl"
TASK_META = ROOT / "data/task-dashboard/task_meta.json"
SESS_TAGS = ROOT / "data/sessions/tags.json"
SYNC = ROOT / "scripts/taskmaster_sync.py"
APP_JS = ROOT / "scripts/task_dashboard_app.js"
SNAPSHOT_ADMIN_HTML = ROOT / "apps/snapshot-admin/index.html"
STARTUP_HEALTH = ROOT / "data/task-dashboard/startup_health.json"
LANE_LEASES = ROOT / "data/lane-runtime/leases.json"
LANE_RUN_MAP = ROOT / "data/lane-runtime/run_task_map.jsonl"
WORKER_KICK_OUTCOMES = ROOT / "data/worker_kick/outcomes.jsonl"
AGENT_MAP = ROOT / "data/task-dashboard/agent_map.json"
CRON_JOBS = Path("/home/ubuntu/.openclaw/cron/jobs.json")
WORKER_RUNS_DIR = Path("/home/ubuntu/.openclaw/cron/runs")
LEGACY_WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"
SAFE_MODE_STATE = ROOT / "data/safe_mode.json"
WORKER_ENVELOPE_GUARD_STATE = ROOT / "data/lane-runtime/worker_envelope_guard_state.json"
ORCH_SESSIONS = Path('/home/ubuntu/.openclaw/agents/orchestrator/sessions')
PAUSE_NEW_TASKS_JSON = ROOT / "data/control/pause_new_tasks.json"

# Canonical ordered status list — single source of truth for server, frontend, and scripts.
ALLOWED_STATUS_LIST = ["pending", "in-progress", "blocked", "stuck", "backlog", "review", "done"]
ALLOWED_STATUS = set(ALLOWED_STATUS_LIST)

# Workstream / epic ordering for dashboard visualization.
WORKSTREAM_ORDER = ["ceo-ops", "dashboard", "futarchy", "telegram", "infra", "other"]
WORKSTREAM_LABELS = {
    "ceo-ops": "CEO/Ops",
    "dashboard": "Dashboard",
    "futarchy": "Futarchy",
    "telegram": "Telegram",
    "infra": "Infra",
    "other": "Other",
}
WORKSTREAM_PRIORITY = {name: i for i, name in enumerate(WORKSTREAM_ORDER)}

_EXPORT_LOCK = threading.Lock()
_LAST_EXPORT_TS = 0.0
_LAST_STATE_BYTES: bytes | None = None
_LAST_STATE_TS = 0.0
_DEFAULT_API_BUDGET_MS = 250
MEMORY_FILES = [ROOT / "MEMORY.md", ROOT / "memory"]


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utcnow_ms() -> int:
    return int(time.time() * 1000)


def load_task_meta() -> dict[str, Any]:
    if not TASK_META.exists():
        return {}
    try:
        obj = json.loads(TASK_META.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_task_meta(obj: dict[str, Any]) -> None:
    TASK_META.parent.mkdir(parents=True, exist_ok=True)
    tmp = TASK_META.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(TASK_META)


def _release_lane_for_task(task_id: int) -> None:
    try:
        if not LANE_LEASES.exists():
            return
        obj = json.loads(LANE_LEASES.read_text(encoding="utf-8"))
        items = obj.get("items") if isinstance(obj, dict) else []
        if not isinstance(items, list):
            return
        now = utcnow_ms()
        needle = f"T{int(task_id)}"
        changed = False
        for it in items:
            if not isinstance(it, dict):
                continue
            lp = str(it.get("lanePath") or "")
            if lp != needle and not lp.startswith(needle + "/"):
                continue
            it["status"] = "released"
            it["releasedAtMs"] = now
            it["expiresAtMs"] = now
            changed = True
        if changed:
            LANE_LEASES.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        return


def _lane_claim_active_for_task(task_id: int) -> bool:
    """Return True when there is an active, non-expired lane lease for task lane T<id>."""
    try:
        obj = json.loads(LANE_LEASES.read_text(encoding="utf-8"))
        items = obj.get("items") if isinstance(obj, dict) else []
        if not isinstance(items, list):
            return False
        now = utcnow_ms()
        needle = f"T{int(task_id)}"
        for it in items:
            if not isinstance(it, dict):
                continue
            if str(it.get("status") or "") != "active":
                continue
            lp = str(it.get("lanePath") or "")
            if lp != needle and not lp.startswith(needle + "/"):
                continue
            exp = it.get("expiresAtMs")
            try:
                exp_i = int(exp) if exp is not None else 0
            except Exception:
                exp_i = 0
            if exp_i and exp_i >= now:
                return True
        return False
    except Exception:
        return False


def _format_ts_ms(ts_ms: object) -> str:
    try:
        ts = int(ts_ms)
    except Exception:
        return "unknown"
    try:
        return datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat(timespec="seconds")
    except Exception:
        return "unknown"


def _lane_run_entries(task_id: int, limit: int = 6) -> list[dict[str, Any]]:
    try:
        if not LANE_RUN_MAP.exists():
            return []
        lines = LANE_RUN_MAP.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for ln in lines:
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("taskId")) != str(task_id):
            continue
        out.append(obj)
    if not out:
        return []
    out.sort(key=lambda x: int(x.get("tsMs") or 0))
    return out[-limit:]


def _format_duration_ms(duration_ms: int | None) -> str:
    try:
        ms = int(duration_ms) if duration_ms is not None else 0
    except Exception:
        ms = 0
    if ms <= 0:
        return "n/a"
    secs = ms // 1000
    if secs < 60:
        return f"{secs}s"
    mins, rem = divmod(secs, 60)
    if mins < 60:
        return f"{mins}m{rem:02d}s"
    hrs, mins = divmod(mins, 60)
    return f"{hrs}h{mins:02d}m"


def _task_id_from_lane_path(lane_path: str) -> int | None:
    txt = str(lane_path or "").strip()
    if not txt.startswith("T"):
        return None
    rest = txt[1:]
    if "/" in rest:
        rest = rest.split("/", 1)[0]
    try:
        return int(rest)
    except Exception:
        return None


def _latest_runs(limit: int = 20, task_id: int | None = None) -> list[dict[str, Any]]:
    lim = max(1, min(100, int(limit or 20)))
    target = int(task_id) if task_id is not None else None

    rows: list[dict[str, Any]] = []
    fallback_idx = 0

    for ln in reversed(_tail_lines(LANE_RUN_MAP, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("state") or "") != "worker_envelope":
            continue

        tid: int | None = None
        try:
            maybe_tid = int(obj.get("taskId")) if obj.get("taskId") is not None else None
            if maybe_tid is not None and maybe_tid >= 0:
                tid = maybe_tid
        except Exception:
            tid = None
        if tid is None:
            tid = _task_id_from_lane_path(str(obj.get("lanePath") or ""))

        if target is not None and tid != target:
            continue

        try:
            end_ms = int(obj.get("tsMs") or 0)
        except Exception:
            end_ms = 0
        try:
            duration_ms = int(obj.get("durationMs") or 0)
        except Exception:
            duration_ms = 0

        start_ms = end_ms - duration_ms if end_ms > 0 and duration_ms > 0 else None

        try:
            run_at_ms = int(obj.get("runAtMs")) if obj.get("runAtMs") is not None else None
        except Exception:
            run_at_ms = None

        exec_id = str(obj.get("execId") or "").strip()
        try:
            exec_seq = int(obj.get("execSeq")) if obj.get("execSeq") is not None else None
        except Exception:
            exec_seq = None
        if not exec_id:
            fallback_idx += 1
            exec_id = f"fallback:{str(obj.get('runId') or 'n/a')}:{run_at_ms or end_ms}:{fallback_idx}"

        rows.append(
            {
                "execId": exec_id,
                "execSeq": exec_seq,
                "runId": str(obj.get("runId") or "").strip() or "n/a",
                "runAtMs": run_at_ms,
                "taskId": tid,
                "lanePath": str(obj.get("lanePath") or ""),
                "startedAtMs": start_ms,
                "endedAtMs": end_ms if end_ms > 0 else None,
                "startedAtIso": _format_ts_ms(start_ms) if start_ms is not None else "unknown",
                "endedAtIso": _format_ts_ms(end_ms) if end_ms > 0 else "unknown",
                "durationMs": duration_ms,
                "durationText": _format_duration_ms(duration_ms),
                "outcome": str(obj.get("envelopeStatus") or "unknown"),
                "reason": str(obj.get("reason") or ""),
                "blocker": str(obj.get("blocker") or ""),
                "source": str(obj.get("source") or ""),
            }
        )

        if len(rows) >= lim:
            break

    return rows


def _render_latest_runs_card_html(
    runs: list[dict[str, Any]], *, title: str = "Latest runs", show_task: bool = True
) -> str:
    if not runs:
        body = "No worker run history found for this scope."
    else:
        lines: list[str] = []
        for r in runs:
            task_txt = ""
            if show_task:
                tid = r.get("taskId")
                task_txt = f"task=T{tid} | " if isinstance(tid, int) and tid >= 0 else "task=n/a | "
            outcome_raw = str(r.get("outcome") or "unknown")
            outcome = outcome_raw.lower()
            reason = str(r.get("blocker") or r.get("reason") or "").strip()
            outcome_txt = f"{outcome_raw} ({reason})" if reason else outcome_raw
            exec_txt = str(r.get("execId") or "n/a")
            run_txt = str(r.get("runId") or "n/a")
            line_txt = (
                f"execId={exec_txt} | {task_txt}runId={run_txt} | start={r.get('startedAtIso')} | "
                f"end={r.get('endedAtIso')} | dur={r.get('durationText')} | outcome={outcome_txt}"
            )
            esc_line = html.escape(line_txt)
            if outcome in {"done", "blocked"}:
                lines.append(f"<span class='bad'>🔴 {esc_line}</span>")
            else:
                lines.append(esc_line)
        body = "<br>".join(lines)

    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        f"<div class='label'>{html.escape(title)}</div>"
        f"<div class='val ctx'>{body}</div>"
        "</div>"
    )


def _kick_entry_matches_task(entry: dict[str, Any], task_id: int) -> bool:
    target = int(task_id)

    try:
        tid = int(entry.get("taskId")) if entry.get("taskId") is not None else None
    except Exception:
        tid = None
    if tid == target:
        return True

    lane_paths: list[str] = []
    lane_snapshot = entry.get("laneSnapshot") if isinstance(entry.get("laneSnapshot"), dict) else {}
    if isinstance(lane_snapshot, dict):
        for key in ("activeLanePaths", "freshHeartbeatLanePaths", "expiredActiveLanePaths"):
            arr = lane_snapshot.get(key)
            if isinstance(arr, list):
                for item in arr:
                    lane_paths.append(str(item or ""))

    lane_paths.append(str(entry.get("lanePath") or ""))

    for lp in lane_paths:
        lp = lp.strip()
        if not lp:
            continue
        if lp == f"T{target}" or lp.startswith(f"T{target}/"):
            return True
    return False


def _latest_worker_kicks(limit: int = 20, task_id: int | None = None) -> list[dict[str, Any]]:
    lim = max(1, min(200, int(limit or 20)))
    target = int(task_id) if task_id is not None else None

    rows: list[dict[str, Any]] = []
    for ln in reversed(_tail_lines(WORKER_KICK_OUTCOMES, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue

        if target is not None and not _kick_entry_matches_task(obj, target):
            continue

        try:
            ts_ms = int(obj.get("tsMs")) if obj.get("tsMs") is not None else int(obj.get("ts") or 0)
        except Exception:
            ts_ms = 0
        try:
            duration_ms = int(obj.get("durationMs") or 0)
        except Exception:
            duration_ms = 0

        lane_snapshot = obj.get("laneSnapshot") if isinstance(obj.get("laneSnapshot"), dict) else {}
        if not isinstance(lane_snapshot, dict):
            lane_snapshot = {}

        try:
            active_lanes = int(obj.get("activeLanes")) if obj.get("activeLanes") is not None else int(
                lane_snapshot.get("activeCount") or 0
            )
        except Exception:
            active_lanes = 0
        try:
            fresh_lanes = int(obj.get("freshHeartbeatLanes")) if obj.get("freshHeartbeatLanes") is not None else int(
                lane_snapshot.get("freshHeartbeatCount") or 0
            )
        except Exception:
            fresh_lanes = 0
        try:
            target_lanes = int(obj.get("targetLanes") or 0)
        except Exception:
            target_lanes = 0
        try:
            missing_lanes = int(obj.get("missingLanes") or 0)
        except Exception:
            missing_lanes = 0

        outcome = str(obj.get("outcome") or "error").strip().lower()
        if outcome not in {"ran", "already-running", "not-due", "timeout", "error"}:
            outcome = "error"

        rows.append(
            {
                "tsMs": ts_ms if ts_ms > 0 else None,
                "tsIso": _format_ts_ms(ts_ms) if ts_ms > 0 else "unknown",
                "startedAtMs": obj.get("startedAtMs"),
                "kickIndex": obj.get("kickIndex"),
                "kicksPlanned": obj.get("kicksPlanned"),
                "attemptType": str(obj.get("attemptType") or "cron.run"),
                "outcome": outcome,
                "reason": str(obj.get("reason") or "").strip(),
                "durationMs": duration_ms,
                "durationText": _format_duration_ms(duration_ms),
                "activeLanes": active_lanes,
                "freshHeartbeatLanes": fresh_lanes,
                "targetLanes": target_lanes,
                "missingLanes": missing_lanes,
                "forceKick": bool(obj.get("forceKick")),
                "forceReason": str(obj.get("forceReason") or "").strip(),
                "runningNow": bool(obj.get("runningNow")),
                "activeLanePaths": lane_snapshot.get("activeLanePaths") if isinstance(lane_snapshot.get("activeLanePaths"), list) else [],
                "laneSnapshot": lane_snapshot,
            }
        )

        if len(rows) >= lim:
            break

    return rows


def _render_worker_kicks_card_html(
    kicks: list[dict[str, Any]], *, title: str = "Latest kick attempts", show_task_hint: bool = False
) -> str:
    if not kicks:
        body = "No worker kick telemetry found yet."
    else:
        lines: list[str] = []
        for row in kicks:
            outcome = str(row.get("outcome") or "error")
            reason = str(row.get("reason") or "").strip()
            outcome_txt = f"{outcome} ({reason})" if reason else outcome
            idx = row.get("kickIndex")
            total = row.get("kicksPlanned")
            idx_txt = ""
            if isinstance(idx, int) and isinstance(total, int) and total > 0:
                idx_txt = f" | idx={idx}/{total}"
            active_paths = row.get("activeLanePaths") if isinstance(row.get("activeLanePaths"), list) else []
            lane_txt = ",".join(str(x) for x in active_paths[:4])
            if len(active_paths) > 4:
                lane_txt += ",..."
            lines.append(
                f"{row.get('tsIso')} | outcome={outcome_txt}{idx_txt} | dur={row.get('durationText')} | "
                f"lanes={row.get('activeLanes')}/{row.get('targetLanes')} missing={row.get('missingLanes')} "
                f"freshHb={row.get('freshHeartbeatLanes')} force={row.get('forceKick')}" +
                (f" | active={lane_txt}" if lane_txt else "")
            )
        body = "\n".join(lines)

    muted = "Telemetry source: data/worker_kick/outcomes.jsonl"
    if show_task_hint:
        muted = "Filtered by lane snapshot for this task. " + muted

    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        f"<div class='label'>{html.escape(title)}</div>"
        f"<div class='val ctx'>{html.escape(body)}</div>"
        f"<div class='muted' style='margin-top:6px'>{html.escape(muted)}</div>"
        "</div>"
    )


def _parse_task_envelope_from_summary(summary: str) -> dict[str, Any] | None:
    txt = str(summary or "")
    m = re.search(r"TASK_ENVELOPE:\s*(\{.*\})", txt, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(1))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _parse_selected_task_id_from_summary(summary: str) -> int | None:
    txt = str(summary or "")
    m = re.search(r"SELECTED_TASK:\s*T(\d+)", txt)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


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

    try:
        jobs_obj = json.loads(CRON_JOBS.read_text(encoding="utf-8"))
    except Exception:
        jobs_obj = {}
    out: list[str] = []
    for job in jobs_obj.get("jobs", []) if isinstance(jobs_obj, dict) else []:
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


def _worker_run_paths() -> list[Path]:
    out: list[Path] = []
    for job_id in _worker_job_ids():
        path = WORKER_RUNS_DIR / f"{job_id}.jsonl"
        if path not in out:
            out.append(path)
    return out


def _iter_worker_run_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in _worker_run_paths():
        job_id = path.stem
        if not path.exists():
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for ln in lines:
            ln = (ln or "").strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if "workerJobId" not in obj:
                obj["workerJobId"] = job_id
            rows.append(obj)
    return rows


def _read_json_obj(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _read_task_state_dict() -> dict[str, Any]:
    data, _, _ = _read_state_snapshot()
    if not data:
        return {}
    try:
        payload = json.loads(data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _format_ms_duration(ms: int | None) -> str:
    try:
        return _format_duration_ms(int(ms))
    except Exception:
        return "n/a"


def _format_ms_delta(ms_delta: int | None) -> str:
    try:
        d = int(ms_delta)
    except Exception:
        return "n/a"
    if d <= 0:
        return f"{_format_duration_ms(-d)} ago"
    return f"in {_format_duration_ms(d)}"


def _worker_cadence_from_state() -> tuple[str, str]:
    state = _read_task_state_dict()
    wc = state.get("workerCadence") if isinstance(state, dict) else None
    if not isinstance(wc, dict):
        return "unknown", "muted"

    if wc.get("ok") is False:
        reason = str(wc.get("reason") or "unknown").strip()
        if not reason:
            reason = "unknown"
        return f"unavailable ({reason})", "bad"

    every_ms = _safe_int(wc.get("everyMs"))
    interval_p50 = _safe_int(wc.get("intervalP50Ms"))
    running_jobs = _safe_int(wc.get("runningJobs"))
    worker_jobs = _safe_int(wc.get("workerJobCount"))
    stale = wc.get("stale")
    stale_txt = "stale" if stale is True else "fresh"

    parts: list[str] = []
    if every_ms is not None:
        parts.append(f"every={_format_ms_duration(every_ms)}")
    if interval_p50 is not None:
        parts.append(f"observed={_format_ms_duration(interval_p50)}")
    if worker_jobs is not None:
        parts.append(f"jobs={worker_jobs}")
    if running_jobs is not None:
        parts.append(f"running={running_jobs}")
    if stale is not None:
        parts.append(stale_txt)

    if not parts:
        return "data exists (no cadence fields)", "muted"

    return " | ".join(parts), "bad" if stale is True else "ok"


def _render_task_gate_strip_html() -> str:
    safe_mode_obj = _read_json_obj(SAFE_MODE_STATE)
    if isinstance(safe_mode_obj, dict):
        safe_level = str(safe_mode_obj.get("level") or "").strip().upper() or "UNKNOWN"
        safe_active = bool(safe_mode_obj.get("safeMode")) if "safeMode" in safe_mode_obj else safe_level not in {"", "CLEAR"}
        safe_has_data = True
    else:
        safe_level = "unknown"
        safe_active = False
        safe_has_data = False

    force_obj = _read_json_obj(WORKER_ENVELOPE_GUARD_STATE)
    force_obj = force_obj if isinstance(force_obj, dict) else {}
    force_has_data = bool(force_obj)
    force_reason = str(force_obj.get("forceKickReason") or "none").strip()
    force_until_ms = _safe_int(force_obj.get("forceKickUntilMs"))
    now_ms = int(time.time() * 1000)
    force_active = bool(force_until_ms and force_until_ms > now_ms)

    if force_until_ms:
        force_until_iso = _format_ts_ms(force_until_ms)
        force_delta = _format_ms_delta(force_until_ms - now_ms)
        until_txt = f"{force_until_iso} ({force_delta})"
    else:
        until_txt = "n/a"

    cadence_txt, cadence_cls = _worker_cadence_from_state()

    safe_mode_cls = "ok" if not safe_active else "bad"
    if not safe_has_data:
        safe_mode_cls = "muted"
    safe_mode_value = html.escape(f"{safe_level} ({'active' if safe_active else 'inactive'})")
    force_cls = "bad" if force_active else ("ok" if force_has_data else "muted")
    force_value = f"reason={html.escape(force_reason)} | until={html.escape(until_txt)}"

    return (
        "<div class='gate-strip' style='display:flex;gap:8px;flex-wrap:wrap;margin:0 0 8px 0'>"
        f"<div class='card' style='min-width:220px;flex:1'><div class='label'>Safe mode</div><div class='val {safe_mode_cls}'>{safe_mode_value}</div></div>"
        f"<div class='card' style='min-width:320px;flex:2'><div class='label'>forceKick</div><div class='val {force_cls}'>{force_value}</div></div>"
        f"<div class='card' style='min-width:260px;flex:1'><div class='label'>worker-kick cadence</div><div class='val {cadence_cls}'>" + html.escape(cadence_txt) + "</div></div>"
        "</div>"
    )


def _task_outcome_scoreboard(task_id: int, window_minutes: int = 60) -> dict[str, Any]:
    now_ms = utcnow_ms()
    since_ms = now_ms - max(1, int(window_minutes)) * 60 * 1000
    counts = {"done": 0, "blocked": 0, "continue": 0, "runtime_error": 0}
    blocker_reasons: dict[str, int] = {}
    total = 0

    try:
        rows = _iter_worker_run_rows()
        if not rows:
            return {"windowMinutes": window_minutes, "total": 0, "counts": counts, "topReasons": []}

        for obj in rows:
            run_at = int(obj.get('runAtMs') or 0)
            if run_at < since_ms:
                continue

            summary_txt = str(obj.get('summary') or '')
            selected_tid = _parse_selected_task_id_from_summary(summary_txt)
            if selected_tid != int(task_id):
                continue

            total += 1

            if str(obj.get('status') or '') != 'ok':
                counts['runtime_error'] += 1
                continue

            env = _parse_task_envelope_from_summary(summary_txt)
            if not isinstance(env, dict):
                counts['runtime_error'] += 1
                continue

            try:
                env_tid = int(env.get('taskId') or -1)
            except Exception:
                env_tid = -1
            if env_tid != int(task_id):
                counts['runtime_error'] += 1
                continue

            st = str(env.get('status') or '').strip().lower()
            if st in counts:
                counts[st] += 1
            else:
                counts['runtime_error'] += 1
                continue

            if st == 'blocked':
                reason = str(env.get('blocker') or '').strip() or str(env.get('reasonCode') or '').strip() or str(env.get('reason') or '').strip()
                reason_key = reason or 'blocked'
                blocker_reasons[reason_key] = blocker_reasons.get(reason_key, 0) + 1
    except Exception:
        pass

    top = sorted(blocker_reasons.items(), key=lambda kv: kv[1], reverse=True)[:5]
    return {
        "windowMinutes": window_minutes,
        "total": total,
        "counts": counts,
        "topReasons": [{"reason": k, "count": v} for k, v in top],
    }


def _task_outcome_scoreboard_card(task_id: int, window_minutes: int = 60) -> str:
    """Render compact scoreboard card HTML for the given task."""
    scoreboard = _task_outcome_scoreboard(task_id, window_minutes=window_minutes)
    counts = scoreboard.get("counts") if isinstance(scoreboard.get("counts"), dict) else {}
    top_reasons = scoreboard.get("topReasons") if isinstance(scoreboard.get("topReasons"), list) else []

    top_lines: list[str] = []
    for item in top_reasons:
        if not isinstance(item, dict):
            continue
        reason = str(item.get("reason") or "").strip()
        count = item.get("count")
        top_lines.append(f"{reason}: {count}")

    top_txt = html.escape("\n".join(top_lines) or "none")
    sc_summary_txt = html.escape(
        f"window={window_minutes}m total={scoreboard.get('total',0)} | "
        f"done={counts.get('done',0)} blocked={counts.get('blocked',0)} "
        f"continue={counts.get('continue',0)} runtime_error={counts.get('runtime_error',0)}"
    )

    return (
        f"<div class='card' style='flex:1;min-width:360px'><div class='label'>Run outcomes (last {window_minutes}m)</div>"
        f"<div class='val ctx'>{sc_summary_txt}</div>"
        f"<div class='label' style='margin-top:6px'>Top blocker reasons</div>"
        f"<div class='val ctx'>{top_txt}</div></div>"
    )


def _task_looping_detector(task_id: int, window_minutes: int = 15, min_cycles: int = 5) -> dict[str, Any]:
    """Detect selected+continue churn loops from recent lane runtime events."""
    base: dict[str, Any] = {
        "taskId": None,
        "isLooping": False,
        "windowMinutes": int(window_minutes),
        "minCycles": int(min_cycles),
        "cycles": 0,
        "firstSeenMs": None,
        "firstSeenReason": None,
    }
    try:
        base["taskId"] = int(task_id)
        try:
            window_ms = max(1, int(window_minutes)) * 60 * 1000
        except Exception:
            window_ms = 15 * 60 * 1000
        try:
            need = max(1, int(min_cycles))
            base["minCycles"] = need
        except Exception:
            need = 5
            base["minCycles"] = 5

        threshold_ms = utcnow_ms() - window_ms
        rows: list[tuple[int, str, str, str]] = []
        for ln in _tail_lines(LANE_RUN_MAP, max_lines=50000):
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("taskId") or "") != str(task_id):
                continue

            try:
                ts_ms = int(obj.get("tsMs") or 0)
            except Exception:
                continue
            if ts_ms < threshold_ms:
                continue

            state = str(obj.get("state") or "").strip()
            if state not in {"selected", "worker_envelope"}:
                continue

            envelope_status = str(obj.get("envelopeStatus") or "").strip().lower()
            reason = str(obj.get("reason") or "").strip()
            rows.append((ts_ms, state, envelope_status, reason))

        if not rows:
            return base

        rows.sort(key=lambda row: row[0])

        selected_pending = 0
        cycles = 0
        reason_counts: dict[str, int] = {}
        first_seen_ms: int | None = None

        for ts_ms, state, envelope_status, reason in rows:
            if state == "selected":
                selected_pending += 1
                continue

            if state == "worker_envelope" and envelope_status == "continue":
                if selected_pending > 0:
                    cycles += 1
                    if cycles == need and first_seen_ms is None:
                        first_seen_ms = ts_ms
                    if reason:
                        reason_counts[reason] = reason_counts.get(reason, 0) + 1
            selected_pending = 0

        if not reason_counts:
            best_reason = None
        else:
            best_reason = max(reason_counts.items(), key=lambda item: (item[1], item[0]))[0]

        base.update(
            {
                "cycles": cycles,
                "firstSeenMs": first_seen_ms,
                "firstSeenReason": best_reason,
            }
        )

        if cycles >= need:
            base["isLooping"] = True

        return base
    except Exception:
        return base


def _render_task_looping_detector_card(task_id: int, window_minutes: int = 15, min_cycles: int = 5) -> str:
    detection = _task_looping_detector(task_id, window_minutes=window_minutes, min_cycles=min_cycles)
    if not detection.get("isLooping"):
        return ""

    cycles = int(detection.get("cycles") or 0)
    reason = str(detection.get("firstSeenReason") or "selected+continue churn").strip()
    first_seen = _format_ts_ms(detection.get("firstSeenMs"))
    reason_txt = html.escape(reason or "selected+continue churn")
    first_seen_txt = html.escape(first_seen)

    return (
        f"<div class='card' style='flex:1;min-width:360px;background:#fff7ed;border-color:#fdba74'>"
        f"<div class='label'>LOOPING detector</div>"
        f"<div class='val'><span style='background:#b45309;color:#fff;padding:2px 6px;border-radius:999px;font-size:11px;font-weight:700'>LOOPING</span>"
        f" <span class='muted'>(selected+continue churn)</span></div>"
        f"<div class='label' style='margin-top:6px'>Detected cycles</div>"
        f"<div class='val'>{cycles} / {detection.get('minCycles')} in last {window_minutes}m</div>"
        f"<div class='label' style='margin-top:6px'>Reason</div>"
        f"<div class='val ctx'>{reason_txt}</div>"
        f"<div class='label' style='margin-top:6px'>First seen</div>"
        f"<div class='val'>{first_seen_txt}</div>"
        f"</div>"
    )


def _parse_iso_utc_to_ms(ts_txt: str) -> int | None:
    txt = str(ts_txt or "").strip()
    if not txt:
        return None
    try:
        if txt.endswith("Z"):
            txt = txt[:-1] + "+00:00"
        return int(datetime.fromisoformat(txt).timestamp() * 1000)
    except Exception:
        return None


def _task_time_progression(task_id: int, min_window_minutes: int = 20, max_window_minutes: int = 200) -> dict[str, Any]:
    task: dict[str, Any] | None = None
    try:
        task = find_task(load_tasks(), task_id)
    except Exception:
        task = None

    def _as_int(value: object) -> int | None:
        try:
            return int(value) if value is not None else None
        except Exception:
            return None

    started_ms = _as_int(task.get("startedAtMs")) if isinstance(task, dict) else None
    updated_ms = _as_int(task.get("updatedAtMs")) if isinstance(task, dict) else None
    completed_ms = _as_int(task.get("completedAtMs")) if isinstance(task, dict) else None
    task_status = str(task.get("status") or "").strip().lower() if isinstance(task, dict) else ""

    marker = f"| T{int(task_id)} |"
    minute_counts: dict[int, int] = {}
    first_log_ms: int | None = None
    last_log_ms: int | None = None
    last_terminal_transition_ms: int | None = None

    terminal_statuses = {"done", "blocked"}
    prev_status: str | None = None
    for ln in _tail_lines(TASK_LOG, max_lines=20000):
        if marker not in ln:
            continue
        ts_txt = ln.split(" | ", 1)[0].strip()
        ts_ms = _parse_iso_utc_to_ms(ts_txt)
        if ts_ms is None:
            continue
        if first_log_ms is None or ts_ms < first_log_ms:
            first_log_ms = ts_ms
        if last_log_ms is None or ts_ms > last_log_ms:
            last_log_ms = ts_ms
        minute_ms = (ts_ms // 60000) * 60000
        minute_counts[minute_ms] = minute_counts.get(minute_ms, 0) + 1

        status_match = re.search(r"\|\s*status=([^|]+)\s*(?:\||$)", ln, re.IGNORECASE)
        if status_match:
            current_status = str(status_match.group(1)).strip().lower()
            if current_status in terminal_statuses and prev_status != current_status:
                if prev_status is not None:
                    if last_terminal_transition_ms is None or ts_ms > last_terminal_transition_ms:
                        last_terminal_transition_ms = ts_ms
            prev_status = current_status

    start_candidates = [v for v in (started_ms, first_log_ms) if isinstance(v, int)]
    last_candidates = [v for v in (updated_ms, completed_ms, last_log_ms, started_ms) if isinstance(v, int)]
    task_start_ms = min(start_candidates) if start_candidates else None
    task_last_ms = max(last_candidates) if last_candidates else None

    now_ms = utcnow_ms()
    if isinstance(task_start_ms, int):
        age_minutes = max(1, int((now_ms - task_start_ms) // 60000) + 1)
    else:
        age_minutes = int(max_window_minutes)

    min_w = max(1, int(min_window_minutes))
    max_w = max(min_w, int(max_window_minutes))
    window_minutes = max(min_w, min(max_w, age_minutes))
    window_span_ms = window_minutes * 60 * 1000

    # For terminal tasks, avoid showing unlimited time after completion/blocking.
    # Cap the right edge at terminal_ts + 100 minutes (or now, whichever is earlier).
    terminal_ms: int | None = None
    if task_status == "done":
        terminal_ms = completed_ms if isinstance(completed_ms, int) else updated_ms
    elif task_status == "blocked":
        terminal_ms = updated_ms

    if isinstance(terminal_ms, int):
        window_end_ms = min(now_ms, terminal_ms + (100 * 60 * 1000))
    else:
        window_end_ms = now_ms

    window_start_ms = window_end_ms - window_span_ms

    points = sorted(
        (ms, c)
        for ms, c in minute_counts.items()
        if window_start_ms <= ms <= window_end_ms
    )

    return {
        "taskStatus": task_status,
        "taskStartMs": task_start_ms,
        "taskLastMs": task_last_ms,
        "taskStartIso": _format_ts_ms(task_start_ms) if task_start_ms is not None else "unknown",
        "taskLastIso": _format_ts_ms(task_last_ms) if task_last_ms is not None else "unknown",
        "terminalTransitionMs": last_terminal_transition_ms,
        "terminalTransitionIso": _format_ts_ms(last_terminal_transition_ms) if last_terminal_transition_ms is not None else "unknown",
        "windowStartMs": window_start_ms,
        "windowEndMs": window_end_ms,
        "windowStartIso": _format_ts_ms(window_start_ms),
        "windowEndIso": _format_ts_ms(window_end_ms),
        "windowMinutes": window_minutes,
        "activeMinutes": len(points),
        "totalEvents": sum(int(c) for _, c in points),
        "minuteCounts": points,
    }


def _render_time_progression_panel_html(progress: dict[str, Any]) -> str:
    window_start_ms = progress.get("windowStartMs")
    window_end_ms = progress.get("windowEndMs")
    task_start_ms = progress.get("taskStartMs")
    task_last_ms = progress.get("taskLastMs")
    task_status = str(progress.get("taskStatus") or "").strip().lower()
    terminal_transition_ms = progress.get("terminalTransitionMs")

    task_start_txt = html.escape(str(progress.get("taskStartIso") or "unknown"))
    task_last_txt = html.escape(str(progress.get("taskLastIso") or "unknown"))
    window_start_txt = html.escape(str(progress.get("windowStartIso") or "unknown"))
    window_end_txt = html.escape(str(progress.get("windowEndIso") or "unknown"))

    window_minutes = int(progress.get("windowMinutes") or 0)
    active_minutes = int(progress.get("activeMinutes") or 0)
    total_events = int(progress.get("totalEvents") or 0)

    if not isinstance(window_start_ms, int) or not isinstance(window_end_ms, int) or window_end_ms <= window_start_ms:
        return (
            "<div class='card' style='flex:1;min-width:420px'>"
            "<div class='label'>Time progression (minute scale)</div>"
            "<div class='val'>No timing evidence available yet for this task.</div>"
            "</div>"
        )

    raw_points = progress.get("minuteCounts") if isinstance(progress.get("minuteCounts"), list) else []
    points: list[tuple[int, int]] = []
    for item in raw_points:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        try:
            points.append((int(item[0]), int(item[1])))
        except Exception:
            continue

    sampled = False
    max_markers = 5000
    if len(points) > max_markers:
        sampled = True
        step = max(1, len(points) // max_markers)
        points = points[::step]

    window_span_ms = max(1, window_end_ms - window_start_ms)
    max_count = max((count for _, count in points), default=1)

    markers: list[str] = []
    for minute_ms, count in points:
        left_pct = ((minute_ms - window_start_ms) / window_span_ms) * 100.0
        left_pct = max(0.0, min(100.0, left_pct))
        bar_h = 8 + int((count / max_count) * 24)
        title_txt = html.escape(f"{_format_ts_ms(minute_ms)} | minute_events={count}", quote=True)
        markers.append(
            f"<div title='{title_txt}' style='position:absolute;left:{left_pct:.4f}%;bottom:0;width:2px;height:{bar_h}px;background:#16a34a;opacity:0.92;transform:translateX(-1px);'></div>"
        )

    grid_lines: list[str] = []
    tick_labels: list[str] = []
    for idx, frac in enumerate((0.0, 0.25, 0.5, 0.75, 1.0)):
        pct = frac * 100.0
        tick_ms = int(window_start_ms + (window_span_ms * frac))
        tick_iso = _format_ts_ms(tick_ms)
        try:
            dt = datetime.fromtimestamp(tick_ms / 1000, timezone.utc)
            tick_short = dt.strftime("%m-%d %H:%M")
        except Exception:
            tick_short = tick_iso

        title_txt = html.escape(tick_iso, quote=True)
        grid_lines.append(
            f"<div title='{title_txt}' style='position:absolute;left:{pct:.4f}%;top:0;bottom:0;width:1px;background:#dbe2ea;opacity:0.9;'></div>"
        )

        if idx == 0:
            pos_style = "left:0;transform:none;text-align:left;"
        elif idx == 4:
            pos_style = "right:0;transform:none;text-align:right;"
        else:
            pos_style = f"left:{pct:.4f}%;transform:translateX(-50%);text-align:center;"

        tick_labels.append(
            f"<div title='{title_txt}' style='position:absolute;{pos_style}top:0;white-space:nowrap;font-size:11px;color:#6b7280'>{html.escape(tick_short)}</div>"
        )

    show_terminal_marker = task_status in {"done", "blocked"} and isinstance(terminal_transition_ms, int)
    if show_terminal_marker:
        terminal_clamped_ms = max(window_start_ms, min(window_end_ms, int(terminal_transition_ms)))
        terminal_pct = ((terminal_clamped_ms - window_start_ms) / window_span_ms) * 100.0
        terminal_title = html.escape(_format_ts_ms(int(terminal_transition_ms)), quote=True)
        last_line = f"<div title='terminal transition ({task_status}): {terminal_title}' style='position:absolute;left:{terminal_pct:.4f}%;top:0;bottom:0;width:2px;background:#ef4444;transform:translateX(-1px);z-index:3'></div>"
    else:
        last_line = ""

    if isinstance(task_start_ms, int) and window_start_ms <= task_start_ms <= window_end_ms:
        start_pct = ((task_start_ms - window_start_ms) / window_span_ms) * 100.0
        start_title = html.escape(_format_ts_ms(task_start_ms), quote=True)
        start_line = f"<div title='task start: {start_title}' style='position:absolute;left:{start_pct:.4f}%;top:0;bottom:0;width:2px;background:#2563eb;transform:translateX(-1px);z-index:3'></div>"
    else:
        start_line = ""

    sampled_txt = "yes" if sampled else "no"
    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        "<div class='label'>Time progression (minute scale)</div>"
        f"<div class='val'>task_start={task_start_txt}\nlast_update={task_last_txt}\nwindow_start={window_start_txt} window_end={window_end_txt}\nwindow_minutes={window_minutes} active_minutes={active_minutes} total_events={total_events} sampled={sampled_txt}</div>"
        "<div style='margin-top:8px'>"
        "<div style='position:relative;height:46px;border:1px solid #e5e7eb;border-radius:6px;background:#f8fafc'>"
        "<div style='position:absolute;left:0;right:0;bottom:0;height:1px;background:#cbd5e1'></div>"
        f"{''.join(grid_lines)}"
        f"{start_line}"
        f"{last_line}"
        f"{''.join(markers)}"
        "</div>"
        "<div style='position:relative;height:16px;margin-top:4px'>"
        f"{''.join(tick_labels)}"
        "</div>"
        "</div>"
        "<div class='muted' style='margin-top:6px'>Rolling window is clamped to 20..200 minutes. For done/blocked tasks, right edge is capped at +100 minutes after terminal timestamp.</div>"
        "<div class='muted' style='margin-top:4px'>Blue=task start marker (only when within visible window), red=terminal transition marker (done/blocked only). Gaps near the right edge mean recent inactivity.</div>"
        "<div class='muted' style='margin-top:4px'>Each green bar is one active minute from TASK_LOG (height reflects event count in that minute).</div>"
        "</div>"
    )


def _append_agent_map_assignment(task_id: int, session_key: str, session_file: str, label: str = "", agent_id: str = "orchestrator") -> None:
    try:
        amap = json.loads(AGENT_MAP.read_text(encoding="utf-8")) if AGENT_MAP.exists() else {}
        if not isinstance(amap, dict):
            amap = {}
        now = utcnow_ms()
        key = str(int(task_id))
        entry = amap.get(key) if isinstance(amap.get(key), dict) else {"taskId": int(task_id)}
        assignment = {
            "taskId": int(task_id),
            "subTaskId": None,
            "sessionKey": session_key,
            "sessionFile": session_file,
            "label": label or f"T{int(task_id)} orchestrator-worker",
            "agentId": agent_id or "orchestrator",
            "updatedAtMs": now,
        }
        arr = entry.get("assignments") if isinstance(entry.get("assignments"), list) else []
        dedup = [a for a in arr if not (isinstance(a, dict) and str(a.get("sessionKey") or "") == session_key)]
        dedup.append(assignment)
        entry.update({
            "taskId": int(task_id),
            "sessionKey": session_key,
            "sessionFile": session_file,
            "label": assignment["label"],
            "agentId": assignment["agentId"],
            "subTaskId": None,
            "updatedAtMs": now,
            "assignments": dedup[-20:],
        })
        amap[key] = entry
        AGENT_MAP.parent.mkdir(parents=True, exist_ok=True)
        tmp = AGENT_MAP.with_suffix('.tmp')
        tmp.write_text(json.dumps(amap, indent=2, ensure_ascii=False) + "\n", encoding='utf-8')
        tmp.replace(AGENT_MAP)
    except Exception:
        return


def _latest_task_run_map_entry(task_id: int, state: str) -> dict[str, Any] | None:
    """Return latest run-task-map row for task+state."""
    try:
        target = int(task_id)
    except Exception:
        return None

    for ln in reversed(_tail_lines(LANE_RUN_MAP, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("state") or "") != str(state or ""):
            continue

        tid = None
        try:
            if obj.get("taskId") is not None:
                tid = int(obj.get("taskId"))
        except Exception:
            tid = None
        if tid is None:
            tid = _task_id_from_lane_path(str(obj.get("lanePath") or ""))
        if tid != target:
            continue

        return obj

    return None


def _latest_task_run_envelope(task_id: int) -> tuple[str | None, str | None, str | None, int | None]:
    """Resolve the latest worker_envelope linkage for a task from run_task_map.

    Returns (sessionKey, sessionFile, runId, tsMs).
    """
    obj = _latest_task_run_map_entry(int(task_id), "worker_envelope")
    if not isinstance(obj, dict):
        return None, None, None, None

    skey = str(obj.get("sessionKey") or "").strip()
    sid = str(obj.get("sessionId") or "").strip()
    if not skey and sid:
        worker_job_id = str(obj.get("workerJobId") or LEGACY_WORKER_JOB_ID).strip() or LEGACY_WORKER_JOB_ID
        skey = f"agent:orchestrator:cron:{worker_job_id}:run:{sid}"
    if not skey:
        return None, None, None, None

    sfile = str(ORCH_SESSIONS / f"{sid}.jsonl") if sid else ""
    if sfile and not Path(sfile).exists():
        sfile = ""

    run_id = str(obj.get("runId") or "").strip() or None
    ts_ms = None
    try:
        raw_ts = obj.get("tsMs")
        if raw_ts is not None:
            ts_ms = int(raw_ts)
    except Exception:
        ts_ms = None

    return skey, (sfile or None), run_id, ts_ms


def _latest_task_spawn_prepared_entry(task_id: int) -> dict[str, Any] | None:
    return _latest_task_run_map_entry(int(task_id), "taskmaster_spawn_prepared")


def _latest_task_session_from_run_map(task_id: int) -> tuple[str | None, str | None]:
    """Resolve the most recent worker session for a task from run_task_map worker_envelope rows.

    This was previously the task->session primary source and is still exposed here for compatibility.
    """
    skey, sfile, _, _ = _latest_task_run_envelope(task_id)
    return skey, sfile


def _agent_map_session(task_id: int) -> tuple[str | None, str | None]:
    """Resolve mapped session from agent_map for a task if present."""
    try:
        data = json.loads((ROOT / "data/task-dashboard/agent_map.json").read_text(encoding="utf-8"))
        ent = data.get(str(int(task_id))) if isinstance(data, dict) else None
        if not isinstance(ent, dict):
            return None, None
        skey = str(ent.get("sessionKey") or "").strip()
        sfile = str(ent.get("sessionFile") or "").strip()
        if (not skey or not sfile) and isinstance(ent.get("assignments"), list):
            arr = ent.get("assignments")
            if arr:
                last = arr[-1]
                if isinstance(last, dict):
                    if not skey:
                        skey = str(last.get("sessionKey") or "").strip()
                    if not sfile:
                        sfile = str(last.get("sessionFile") or "").strip()
        return (skey or None), (sfile or None)
    except Exception:
        return None, None


def _auto_resolve_task_session(task_id: int) -> tuple[str | None, str | None]:
    """Best-effort task->session resolver when agent_map is missing (for parent tasks)."""
    try:
        entries = _lane_run_entries(task_id, limit=30)
        if not entries:
            return None, None
        # Prefer selection/claim evidence; fallback to latest task evidence.
        preferred = {"claimed_started", "selected", "heartbeat"}
        candidates = [e for e in reversed(entries) if str(e.get("state") or "") in preferred]
        if not candidates:
            candidates = list(reversed(entries))
        marker = candidates[0]
        marker_ts = int(marker.get("tsMs") or 0)
    except Exception:
        return None, None

    try:
        rows = _iter_worker_run_rows()
        if not rows:
            return None, None
        best = None
        best_delta = None
        for obj in rows:
            run_at = int(obj.get('runAtMs') or 0)
            sid = str(obj.get('sessionId') or '').strip()
            skey = str(obj.get('sessionKey') or '').strip()
            if not sid and not skey:
                continue
            delta = abs(run_at - marker_ts)
            # Keep mappings local in time to avoid wrong old sessions.
            if delta > 45 * 60 * 1000:
                continue
            if best_delta is None or delta < best_delta:
                best_delta = delta
                best = obj
        if not best:
            return None, None
        sid = str(best.get('sessionId') or '').strip()
        skey = str(best.get('sessionKey') or '').strip()
        if not skey and sid:
            worker_job_id = str(best.get("workerJobId") or LEGACY_WORKER_JOB_ID).strip() or LEGACY_WORKER_JOB_ID
            skey = f"agent:orchestrator:cron:{worker_job_id}:run:{sid}"
        sfile = str(ORCH_SESSIONS / f"{sid}.jsonl") if sid else ''
        if sfile and not Path(sfile).exists():
            sfile = ''
        if not skey:
            return None, None
        _append_agent_map_assignment(task_id, skey, sfile, label=f"T{int(task_id)} orchestrator-worker", agent_id="orchestrator")
        return skey, sfile or None
    except Exception:
        return None, None


def load_session_tags() -> dict[str, Any]:
    if not SESS_TAGS.exists():
        return {}
    try:
        obj = json.loads(SESS_TAGS.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_session_tags(obj: dict[str, Any]) -> None:
    SESS_TAGS.parent.mkdir(parents=True, exist_ok=True)
    tmp = SESS_TAGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(SESS_TAGS)


def run_export() -> None:
    """Best-effort exporter with timeout/backpressure.

    Avoid hanging request handlers when exporter stalls.
    """
    global _LAST_EXPORT_TS
    now = time.time()
    # If we have a recent snapshot, avoid re-export storm.
    if STATE.exists() and (now - _LAST_EXPORT_TS) < 2.0:
        return
    if not _EXPORT_LOCK.acquire(blocking=False):
        return
    try:
        subprocess.run(["python3", str(EXPORTER)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)
        _LAST_EXPORT_TS = time.time()
    except subprocess.TimeoutExpired:
        # Keep serving last known state instead of blocking.
        pass
    finally:
        _EXPORT_LOCK.release()


def _read_state_snapshot() -> tuple[bytes | None, bool, str | None]:
    """Return state bytes, degraded flag, and fallback reason."""
    global _LAST_STATE_BYTES, _LAST_STATE_TS
    try:
        data = STATE.read_bytes()
        if data:
            _LAST_STATE_BYTES = data
            _LAST_STATE_TS = time.time()
            return data, False, None
    except Exception:
        pass

    # First fallback: durable last-good snapshot maintained by exporter.
    try:
        data = STATE_LASTGOOD.read_bytes()
        if data:
            _LAST_STATE_BYTES = data
            _LAST_STATE_TS = time.time()
            return data, True, "state_lastgood"
    except Exception:
        pass

    # Second fallback: in-memory cache from prior successful reads.
    if _LAST_STATE_BYTES:
        return _LAST_STATE_BYTES, True, "memory_cache"
    return None, False, "state_missing"


def _state_meta(degraded: bool, fallback_reason: str | None, started_ts: float | None = None) -> dict[str, Any]:
    now = time.time()
    age = max(0.0, now - _LAST_STATE_TS) if _LAST_STATE_TS else None
    budget_ms = int(os.environ.get("DASH_API_BUDGET_MS", str(_DEFAULT_API_BUDGET_MS)) or _DEFAULT_API_BUDGET_MS)
    elapsed_ms = int((now - started_ts) * 1000) if started_ts else 0
    return {
        "freshnessAgeSec": round(age, 3) if age is not None else None,
        "degraded": bool(degraded),
        "fallbackReason": fallback_reason,
        "responseBudgetMs": budget_ms,
        "responseElapsedMs": elapsed_ms,
        "responseCeilingBreached": elapsed_ms > budget_ms if started_ts else False,
    }


def _pause_new_tasks_enabled() -> bool:
    env = os.environ.get("PAUSE_NEW_TASKS", "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True
    if env in {"0", "false", "no", "off"}:
        return False
    try:
        if PAUSE_NEW_TASKS_JSON.exists():
            obj = json.loads(PAUSE_NEW_TASKS_JSON.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                return bool(obj.get("pauseNewTasks", False))
    except Exception:
        pass
    return False


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except Exception:
        return None


def _load_taskmaster_index() -> dict[int, dict[str, Any]]:
    index: dict[int, dict[str, Any]] = {}
    try:
        obj = load_tasks()
        if not isinstance(obj, dict):
            return index
        tasks = obj.get("master", {}).get("tasks")
        if not isinstance(tasks, list):
            return index
        for t in tasks:
            if not isinstance(t, dict):
                continue
            tid = _safe_int(t.get("id"))
            if tid is None:
                continue
            index[tid] = t
    except Exception:
        pass
    return index


def _normalize_workstream_name(value: Any) -> str:
    if value is None:
        return "other"
    raw = str(value).strip().lower()
    if not raw:
        return "other"
    for canonical in WORKSTREAM_ORDER:
        if raw == canonical:
            return canonical
    if "ceo" in raw and ("ops" in raw or "op" in raw):
        return "ceo-ops"
    if "dashboard" in raw:
        return "dashboard"
    if "fut" in raw or "dao" in raw:
        return "futarchy"
    if "telegram" in raw:
        return "telegram"
    if "infra" in raw:
        return "infra"
    return "other"


def _taskmaster_metadata_for_state(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        return
    task_master = _load_taskmaster_index()
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return

    for item in tasks:
        if not isinstance(item, dict):
            continue
        tid = _safe_int(item.get("id"))
        if tid is None:
            continue
        master = task_master.get(tid)
        if not isinstance(master, dict):
            continue

        md = item.get("metadata")
        if not isinstance(md, dict):
            md = {}
        meta_src = master.get("metadata")
        if isinstance(meta_src, dict):
            merged = dict(md)
            for k, v in meta_src.items():
                if k not in merged:
                    merged[k] = v
            if merged:
                item["metadata"] = merged


def _inject_state_meta(data: bytes, meta: dict[str, Any]) -> bytes:
    try:
        obj = json.loads(data.decode("utf-8"))
        if isinstance(obj, dict):
            _taskmaster_metadata_for_state(obj)
            # Keep structured metadata under _meta while also exposing the
            # three degraded-schema compatibility fields at top level.
            obj["_meta"] = meta
            for k in ("freshnessAgeSec", "degraded", "fallbackReason"):
                obj[k] = meta.get(k)
            obj["pauseNewTasks"] = _pause_new_tasks_enabled()
            obj["allowedStatuses"] = ALLOWED_STATUS_LIST
            return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    except Exception:
        pass
    return data


def _task_log_lines(task_id: int, max_lines: int = 4000) -> list[str]:
    token = f"| T{int(task_id)} |"
    out: list[str] = []
    for ln in _tail_lines(TASK_LOG, max_lines=max_lines):
        if token in ln:
            out.append(ln)
    return out


def _task_log_tail(task_id: int, *, max_lines: int = 4000) -> str:
    lines = _task_log_lines(task_id, max_lines=max_lines)
    if not lines:
        return "No task-log entries"
    return lines[-1]


def _task_log_excerpt(task_id: int, *, max_lines: int = 4000, max_chars: int = 240) -> str:
    ln = _task_log_tail(task_id, max_lines=max_lines)
    if ln == "No task-log entries":
        return ln

    msg: str
    parts = ln.split("|", 3)
    if len(parts) >= 4:
        msg = parts[3]
    elif len(parts) >= 3:
        msg = parts[2]
    else:
        msg = ln

    msg = msg.strip()
    if max_chars > 0 and len(msg) > max_chars:
        msg = msg[: max_chars - 1] + "…"
    return msg


def _truncate_for_matrix(value: Any, max_chars: int = 220) -> str:
    text = str(value or "")
    if max_chars > 0 and len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return html.escape(text)


def _task_status_from_record(task_id: int, tasks_payload: dict[str, Any] | None = None) -> str | None:
    if tasks_payload is None:
        tasks_payload = load_tasks() if task_id else {"master": {"tasks": []}}
    t = find_task(tasks_payload, task_id)
    if isinstance(t, dict):
        st = str(t.get("status") or "").strip().lower()
        if st:
            return st
    return None


def _task_is_done(task_id: int, tasks_payload: dict[str, Any] | None = None) -> bool:
    st = _task_status_from_record(task_id, tasks_payload)
    if st == "done":
        return True

    token = f"| T{int(task_id)} |"
    for ln in _task_log_lines(task_id, max_lines=6000):
        if token in ln and "status=done" in ln:
            return True
    return False


def _load_parent_children(task_id: int, tasks_payload: dict[str, Any] | None = None) -> list[int]:
    if tasks_payload is None:
        tasks_payload = load_tasks()

    out: list[int] = []
    if not isinstance(tasks_payload, dict):
        return out

    parent = find_task(tasks_payload, task_id)
    split_task_ids = parent.get("splitTaskIds") if isinstance(parent, dict) else None
    if isinstance(split_task_ids, list) and split_task_ids:
        for sid in split_task_ids:
            try:
                out.append(int(sid))
            except Exception:
                pass
        return sorted(set(out))

    for t in tasks_payload.get("master", {}).get("tasks", []):
        if not isinstance(t, dict):
            continue

        pid = t.get("parentTaskId")
        try:
            if int(pid) == int(task_id):
                cid = t.get("id")
                try:
                    out.append(int(cid))
                except Exception:
                    pass
        except Exception:
            continue
    return sorted(set(out))


def _child_map_info(task_id: int) -> tuple[set[int], int, bool]:
    latest = _latest_task_spawn_prepared_entry(task_id)
    if not isinstance(latest, dict):
        return set(), 0, False

    mapped_ids: set[int] = set()
    for item in latest.get("mapped", []) if isinstance(latest, dict) else []:
        if isinstance(item, dict):
            try:
                mapped_ids.add(int(item.get("taskId")))
            except Exception:
                continue
        else:
            try:
                mapped_ids.add(int(item))
            except Exception:
                continue

    raw_mapped = latest.get("mappedCount")
    try:
        mapped_count = int(raw_mapped)
    except Exception:
        mapped_count = 0

    return mapped_ids, mapped_count, True


def _render_child_lane_matrix_html(task_id: int, child_ids: list[int], tasks_payload: dict[str, Any] | None = None) -> str:
    if tasks_payload is None:
        tasks_payload = load_tasks()

    if not child_ids:
        return "<div class='card' style='flex:1;min-width:420px'><div class='label'>Parent child-lane matrix</div><div class='val'>No split child lanes found.</div></div>"

    mapped_ids, mapped_count, has_spawn = _child_map_info(task_id)

    rows: list[str] = []
    for cid in child_ids:
        cid = int(cid)
        status = _task_status_from_record(cid, tasks_payload) or "unknown"

        session_key, _ = _agent_map_session(cid)
        if not session_key:
            sk, _ = _latest_task_session_from_run_map(cid)
            if sk:
                session_key = sk
        session_txt = html.escape(session_key or "(unassigned)")

        envelope_runs = _latest_runs(limit=1, task_id=cid)
        if envelope_runs:
            run = envelope_runs[0]
            outcome = str(run.get("outcome") or "unknown")
            reason = str(run.get("reason") or run.get("blocker") or "").strip()
            env_bits = [f"runId={run.get('runId')}", f"status={outcome}", f"at={run.get('endedAtIso')}"]
            if reason:
                env_bits.append(f"reason={reason}")
            envelope_txt = " | ".join(env_bits)
        else:
            envelope_txt = "(no envelope yet)"

        log_txt = _task_log_excerpt(cid, max_lines=120, max_chars=180)

        if has_spawn and mapped_ids:
            mapped_txt = str(mapped_count) if cid in mapped_ids else "0"
        elif has_spawn:
            mapped_txt = str(mapped_count)
        else:
            mapped_txt = "n/a"

        rows.append(
            "<tr>"
            f"<td><a href='/tasks/{cid}'>T{cid}</a></td>"
            f"<td>{_truncate_for_matrix(status)}</td>"
            f"<td>{session_txt}</td>"
            f"<td>{_truncate_for_matrix(envelope_txt, 180)}</td>"
            f"<td>{_truncate_for_matrix(log_txt, 220)}</td>"
            f"<td style='text-align:right'>{_truncate_for_matrix(mapped_txt, 40)}</td>"
            "</tr>"
        )

    return (
        "<div class='card' style='flex:1;min-width:420px'><div class='label'>Parent child-lane matrix</div>"
        "<div class='val' style='overflow:auto'><table style='border-collapse:collapse;width:100%;font-size:12px;min-width:640px'>"
        "<thead><tr><th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Child</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Status</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Session assignment</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Last envelope</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Last task log</th>"
        "<th style='text-align:right;padding:4px 6px;border-bottom:1px solid #e5e7eb'>mappedCount</th></tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table></div></div>"
    )


def _build_parent_acceptance_items(task_id: int, tasks_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if tasks_payload is None:
        tasks_payload = load_tasks()

    children = _load_parent_children(task_id, tasks_payload)
    payload: dict[str, Any] = {
        "isParent": len(children) > 0,
        "items": [],
        "children": children,
        "summary": {
            "mapping_present": False,
            "child_evidence_present": False,
            "parent_acceptance_merged": False,
        },
        "errors": [],
    }

    if not payload["isParent"]:
        return payload

    lines_parent = _task_log_lines(task_id, max_lines=8000)
    token = f"| T{int(task_id)} |"

    mapping_present = False
    for ln in lines_parent:
        if token in ln and ("taskmaster_spawn_prepared" in ln or "taskmaster_spawn" in ln or "mappedCount=" in ln):
            mapping_present = True
            break
    if not mapping_present and children:
        mapping_present = True

    child_ok: list[int] = []
    for child_id in children:
        if _task_is_done(child_id, tasks_payload):
            child_ok.append(child_id)

    child_evidence_present = bool(children) and len(child_ok) == len(children)

    parent_done_status = (_task_status_from_record(task_id, tasks_payload) or "").strip().lower() == "done"
    parent_acceptance_merged = bool(parent_done_status)
    for ln in lines_parent:
        low = ln.lower()
        if token in ln and ("auto_parent_done" in ln or "all split children done" in low or "parent acceptance" in low):
            parent_acceptance_merged = True
            break

    payload["summary"]["mapping_present"] = bool(mapping_present)
    payload["summary"]["child_evidence_present"] = bool(child_evidence_present)
    payload["summary"]["parent_acceptance_merged"] = bool(parent_acceptance_merged)

    payload["items"] = [
        {
            "label": "Mapping present",
            "status": "pass" if payload["summary"]["mapping_present"] else "fail",
            "details": (
                f"split tasks mapped in log + master task graph ({len(children)} children)"
                if mapping_present
                else "No taskmaster split mapping found for this parent task."
            ),
        },
        {
            "label": "Child evidence present",
            "status": "pass" if payload["summary"]["child_evidence_present"] else "fail",
            "details": f"{len(child_ok)} of {len(children)} child tasks have DONE evidence" if children else "N/A",
        },
        {
            "label": "Parent acceptance merged",
            "status": "pass" if payload["summary"]["parent_acceptance_merged"] else "fail",
            "details": ("Auto-parent completion detected (all split children done / auto_parent_done)"
                        if parent_acceptance_merged
                        else "No evidence of merged auto-acceptance yet."),
        },
    ]
    return payload


def _render_acceptance_checklist_html(task_id: int, items: list[dict[str, Any]]) -> str:
    if not items:
        return ("<div class='card'><div class='label'>Acceptance checklist (parent task)</div>"
                "<div class='val muted'>No checklist items available.</div></div>")

    li: list[str] = []
    for item in items:
        status = str(item.get("status") or "fail").lower()
        cls = "ok" if status == "pass" else "bad"
        glyph = "✅" if status == "pass" else "❌"
        li.append(
            f"<li class='{cls}'>"
            f"{glyph} <b>{html.escape(str(item.get('label') or ''))}</b>: "
            f"{html.escape(str(item.get('details') or ''))}"
            "</li>"
        )

    return (f"<div class='card'><div class='label'>Acceptance checklist for T{task_id}</div>"
            "<ul style='margin:6px 0 0 18px;padding:0'>"
            + ''.join(li)
            + "</ul></div>")


def run_sync() -> None:
    os.system(f"python3 {SYNC} >/dev/null 2>&1")


def backup_file(path: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    bak = path.with_suffix(path.suffix + f".bak.{ts}")
    bak.write_bytes(path.read_bytes())
    return bak


def load_tasks() -> dict[str, Any]:
    return json.loads(TASKMASTER.read_text(encoding="utf-8"))


def save_tasks(obj: dict[str, Any]) -> None:
    tmp = TASKMASTER.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(TASKMASTER)


def append_task_log(line: str) -> None:
    TASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with TASK_LOG.open("a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")


def _last_lane_run(task_id: int) -> tuple[str | None, str | None]:
    if not LANE_RUN_MAP.exists():
        return None, None
    for ln in reversed(_tail_lines(LANE_RUN_MAP, max_lines=2000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        try:
            if int(obj.get("taskId") or -1) != int(task_id):
                continue
        except Exception:
            continue
        run_id = str(obj.get("runId") or "").strip() or None
        lane_path = str(obj.get("lanePath") or "").strip() or None
        return run_id, lane_path
    return None, None


def _append_structured_transition(*, task_id: int, status: str, old_status: str, who: str, reason_code: str | None = None) -> None:
    if not TASK_LOG_APPEND.exists():
        return
    run_id, lane_path = _last_lane_run(task_id)
    now_ms = utcnow_ms()
    run_id = run_id or f"dashboard-{task_id}-{now_ms}"
    lane_path = lane_path or f"T{task_id}"
    evidence = f"Dashboard status change {old_status} -> {status} by {who}."
    next_step = "Proceed to next runnable task." if status == "done" else "Continue task execution."
    cmd = [
        "python3",
        str(TASK_LOG_APPEND),
        "--task-id",
        str(task_id),
        "--action",
        "status_transition",
        "--evidence",
        evidence,
        "--status",
        status,
        "--run-id",
        run_id,
        "--lane-path",
        lane_path,
        "--owner-session-key",
        f"dashboard:{who}",
        "--phase",
        "phase4",
        "--next",
        next_step,
    ]
    if reason_code:
        cmd += ["--reason-code", reason_code]
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def append_event(evt: dict[str, Any]) -> None:
    EVENTS.parent.mkdir(parents=True, exist_ok=True)
    with EVENTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(evt, ensure_ascii=False) + "\n")


def find_task(obj: dict[str, Any], task_id: int) -> dict[str, Any] | None:
    for t in obj.get("master", {}).get("tasks", []):
        if int(t.get("id")) == int(task_id):
            return t
    return None


def _norm_q(q: str) -> str:
    return re.sub(r"\s+", " ", (q or "").strip())


def _match(text: str, q: str) -> bool:
    if not q:
        return False
    return q.lower() in (text or "").lower()


def _tail_lines(path: Path, max_lines: int = 1200) -> list[str]:
    try:
        dq: deque[str] = deque(maxlen=max_lines)
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                dq.append(ln.rstrip("\n"))
        return list(dq)
    except Exception:
        return []


def global_search(q: str, limit: int = 30) -> dict[str, Any]:
    """Search across: tasks (state.json), TASK_LOG tail, and 5WHY incident chunks.

    This is intentionally simple and fast; it is not meant to be a full-text engine.
    """

    qn = _norm_q(q)
    if not qn:
        return {"q": qn, "results": []}

    results: list[dict[str, Any]] = []

    # Tasks: use exported dashboard state if present (cheap).
    st: dict[str, Any] = {}
    try:
        if STATE.exists():
            st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}

    for t in (st.get("tasks") or []):
        if len(results) >= limit:
            break
        hay = f"T{t.get('id')} {t.get('title','')} {t.get('description','')} {t.get('details','')}"
        if _match(hay, qn):
            results.append(
                {
                    "kind": "task",
                    "ref": f"T{t.get('id')}",
                    "title": t.get("title") or "",
                    "snippet": (t.get("details") or t.get("description") or "")[:260],
                }
            )

    # TASK_LOG tail (bounded)
    for ln in _tail_lines(TASK_LOG, max_lines=1600):
        if len(results) >= limit:
            break
        if _match(ln, qn):
            results.append({"kind": "tasklog", "ref": "TASK_LOG", "title": "TASK_LOG.md", "snippet": ln[:360]})

    # 5WHY incident chunks (exported by scripts/5why_export_incidents.py)
    chunks = ROOT / "data/5why/incident_chunks.jsonl"
    if chunks.exists():
        try:
            with chunks.open("r", encoding="utf-8", errors="replace") as f:
                for raw in f:
                    if len(results) >= limit:
                        break
                    try:
                        obj = json.loads(raw)
                    except Exception:
                        continue
                    txt = obj.get("text") or ""
                    if _match(txt, qn) or _match(obj.get("title") or "", qn) or _match(obj.get("incidentId") or "", qn):
                        iid = obj.get("incidentId") or ""
                        title = obj.get("title") or ""
                        snippet = txt.strip().splitlines()[0:6]
                        results.append(
                            {
                                "kind": "5why",
                                "ref": iid,
                                "title": title,
                                "snippet": "\n".join(snippet)[:420],
                            }
                        )
        except Exception:
            pass

    return {"q": qn, "results": results}




def _iter_memory_markdown_files() -> list[Path]:
    files: list[Path] = []
    for p in MEMORY_FILES:
        if p.is_file() and p.suffix.lower() == ".md":
            files.append(p)
            continue
        if p.is_dir():
            for f in sorted(p.rglob("*.md")):
                if f.is_file():
                    files.append(f)
    return files


def _memory_file_category(path: Path) -> str:
    name = path.name
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", name):
        return "daily"
    if name in {"MEMORY.md", "TASK_SNAPSHOT.md"}:
        return "core"
    return "specialized"


def _find_term_spans(haystack: str, needle: str) -> list[tuple[int, int]]:
    if not needle:
        return []
    spans: list[tuple[int, int]] = []
    low_h = haystack.lower()
    low_n = needle.lower()
    start = 0
    step = max(1, len(low_n))
    while True:
        idx = low_h.find(low_n, start)
        if idx < 0:
            break
        spans.append((idx, idx + len(low_n)))
        start = idx + step
    return spans


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    spans = sorted((tuple(map(int, s)) for s in spans if s and s[1] > s[0]), key=lambda x: x[0])
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        cur_s, cur_e = merged[-1]
        if start <= cur_e:
            if end > cur_e:
                merged[-1] = (cur_s, end)
        else:
            merged.append((start, end))
    return merged


def _count_occurrences(haystack: str, needle: str) -> int:
    if not needle:
        return 0
    c = 0
    start = 0
    low_h = haystack.lower()
    low_n = needle.lower()
    step = max(1, len(low_n))
    while True:
        idx = low_h.find(low_n, start)
        if idx < 0:
            break
        c += 1
        start = idx + step
    return c


def _memory_path_recency_bonus(st_mtime_ms: int | None, now_ms: int) -> float:
    if st_mtime_ms is None:
        return 0.0
    age_ms = max(0.0, now_ms - st_mtime_ms)
    age_days = age_ms / 86_400_000
    # Newer notes get a mild boost; effect vanishes after ~90 days.
    return 0.15 * max(0.0, 1.0 - min(1.0, age_days / 90.0))


def memory_search(q: str, limit: int = 50) -> dict[str, Any]:
    qn = _norm_q(q)
    if not qn:
        return {"q": qn, "results": [], "totalFiles": 0}

    raw_limit = max(1, min(200, int(limit or 50)))
    results: list[dict[str, Any]] = []
    files = _iter_memory_markdown_files()
    terms: list[str] = []
    for raw_term in qn.split():
        t = re.sub(r"^\W+|\W+$", "", raw_term.lower())
        if t and t not in terms:
            terms.append(t)
    if not terms:
        return {"q": qn, "results": [], "totalFiles": len(files)}

    phrase = qn.lower()
    now_ms = utcnow_ms()

    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            mtime_ms = int(f.stat().st_mtime * 1000)
        except Exception:
            continue
        rel = str(f.relative_to(ROOT)) if f.is_absolute() else str(f)
        category = _memory_file_category(f)

        for idx, ln in enumerate(lines, start=1):
            low_line = (ln or "").lower()
            term_hit_counts: list[int] = []
            matched_terms = 0
            for term in terms:
                c = _count_occurrences(low_line, term)
                term_hit_counts.append(c)
                if c > 0:
                    matched_terms += 1

            phrase_hits = _count_occurrences(low_line, phrase) if phrase else 0
            if phrase_hits == 0 and not any(v > 0 for v in term_hit_counts):
                continue

            line_term_freq = sum(term_hit_counts)
            term_ratio = matched_terms / len(terms)
            is_heading = bool(re.match(r"^\s*#", ln or ""))

            # --- TF-IDF-lite scoring ---
            score = float(line_term_freq)
            score += term_ratio * 1.4
            if phrase_hits > 0:
                score += 1.8 + (phrase_hits - 1) * 0.3
            if is_heading:
                score += 0.9
            score += _memory_path_recency_bonus(mtime_ms, now_ms)

            start = max(1, idx - 1)
            end = min(len(lines), idx + 1)
            snippet = "\n".join(lines[start - 1 : end])[:420]
            snippet_low = snippet.lower()
            spans: list[tuple[int, int]] = []
            if phrase:
                spans.extend(_find_term_spans(snippet_low, phrase))
            for term in terms:
                spans.extend(_find_term_spans(snippet_low, term))
            spans = _merge_spans(spans)

            results.append({
                "kind": "memory",
                "ref": f"{rel}#L{idx}",
                "path": rel,
                "line": idx,
                "snippet": snippet,
                "category": category,
                "score": score,
                "highlights": [[int(s), int(e)] for s, e in spans],
            })

    results.sort(key=lambda x: (x.get("score", 0.0), x.get("line", 0)), reverse=True)

    if results:
        max_score = max(float(r.get("score", 0.0)) for r in results)
        if max_score <= 0:
            max_score = 1.0
        for r in results:
            r["score"] = min(1.0, float(r.get("score", 0.0)) / max_score)

    return {
        "q": qn,
        "results": results[:raw_limit],
        "totalFiles": len(files),
    }


def memory_status() -> dict[str, Any]:
    """Return aggregate status for the memory dashboard Phase 1."""
    files = _iter_memory_markdown_files()
    now_ms = utcnow_ms()
    total_lines = 0
    total_bytes = 0
    oldest_mtime = None
    newest_mtime = None
    file_list: list[dict[str, Any]] = []
    categories: dict[str, int] = {"daily_notes": 0, "long_term": 0, "specialized": 0, "state": 0}

    for f in files:
        try:
            st = f.stat()
            sz = st.st_size
            mtime_ms = int(st.st_mtime * 1000)
            lc = f.read_text(encoding="utf-8", errors="replace").count("\n") + 1
        except Exception:
            continue
        total_lines += lc
        total_bytes += sz
        if oldest_mtime is None or mtime_ms < oldest_mtime:
            oldest_mtime = mtime_ms
        if newest_mtime is None or mtime_ms > newest_mtime:
            newest_mtime = mtime_ms
        rel = str(f.relative_to(ROOT)) if f.is_absolute() else str(f)
        name = f.name
        # categorize
        cat = "specialized"
        if re.match(r"^\d{4}-\d{2}-\d{2}\.md$", name):
            cat = "daily_notes"
        elif name == "MEMORY.md":
            cat = "long_term"
        elif name == "TASK_SNAPSHOT.md":
            cat = "long_term"
        elif name.endswith(".json"):
            cat = "state"
        categories[cat] = categories.get(cat, 0) + 1
        file_list.append({
            "path": rel,
            "name": name,
            "category": cat,
            "lines": lc,
            "bytes": sz,
            "mtimeMs": mtime_ms,
        })

    # also scan for json state files in memory dir
    mem_dir = ROOT / "memory"
    json_files: list[dict[str, Any]] = []
    if mem_dir.is_dir():
        for jf in sorted(mem_dir.glob("*.json")):
            if not jf.is_file():
                continue
            try:
                jst = jf.stat()
                rel = str(jf.relative_to(ROOT))
                json_files.append({
                    "path": rel,
                    "name": jf.name,
                    "category": "state",
                    "lines": 0,
                    "bytes": jst.st_size,
                    "mtimeMs": int(jst.st_mtime * 1000),
                })
                categories["state"] = categories.get("state", 0) + 1
            except Exception:
                continue

    # capability health: check key files exist and are fresh
    health: list[dict[str, Any]] = []
    mem_md = ROOT / "MEMORY.md"
    if mem_md.is_file():
        try:
            age_h = (now_ms - int(mem_md.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "MEMORY.md", "status": "ok" if age_h < 72 else "stale", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "MEMORY.md", "status": "error", "ageHours": None})
    else:
        health.append({"name": "MEMORY.md", "status": "missing", "ageHours": None})

    snap = ROOT / "memory" / "TASK_SNAPSHOT.md"
    if snap.is_file():
        try:
            age_h = (now_ms - int(snap.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "TASK_SNAPSHOT.md", "status": "ok" if age_h < 168 else "stale", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "TASK_SNAPSHOT.md", "status": "error", "ageHours": None})
    else:
        health.append({"name": "TASK_SNAPSHOT.md", "status": "missing", "ageHours": None})

    # check today's daily note
    today_file = ROOT / "memory" / (datetime.now(timezone.utc).strftime("%Y-%m-%d") + ".md")
    if today_file.is_file():
        try:
            age_h = (now_ms - int(today_file.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "daily_note_today", "status": "ok", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "daily_note_today", "status": "error", "ageHours": None})
    else:
        health.append({"name": "daily_note_today", "status": "missing", "ageHours": None})

    # orchestrator sqlite
    orch_db = ROOT / "memory" / "orchestrator.sqlite"
    if orch_db.is_file():
        try:
            age_h = (now_ms - int(orch_db.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "orchestrator.sqlite", "status": "ok" if age_h < 48 else "stale", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "orchestrator.sqlite", "status": "error", "ageHours": None})
    else:
        health.append({"name": "orchestrator.sqlite", "status": "absent", "ageHours": None})

    return {
        "totalFiles": len(files) + len(json_files),
        "totalMarkdownFiles": len(files),
        "totalLines": total_lines,
        "totalBytes": total_bytes,
        "oldestMtimeMs": oldest_mtime,
        "newestMtimeMs": newest_mtime,
        "categories": categories,
        "health": health,
        "files": sorted(file_list + json_files, key=lambda x: x.get("mtimeMs", 0), reverse=True),
        "generatedAtMs": now_ms,
    }



def memory_file_read(rel_path: str) -> dict[str, Any]:
    """Read a single memory file by relative path, with path-traversal protection."""
    if not rel_path:
        return {"error": "empty path"}
    try:
        resolved = (ROOT / rel_path).resolve()
    except Exception as exc:
        return {"error": f"bad path: {exc}"}

    # Security: resolved path must be inside one of the allowed roots
    allowed_roots = [
        str((ROOT / "MEMORY.md").resolve()),
        str((ROOT / "memory").resolve()),
    ]
    if not any(
        str(resolved) == ar or str(resolved).startswith(ar + "/")
        for ar in allowed_roots
    ):
        return {"error": "access denied – path outside memory boundaries"}

    if not resolved.is_file():
        return {"error": f"file not found: {rel_path}"}

    try:
        text = resolved.read_text(encoding="utf-8", errors="replace")
        st = resolved.stat()
        return {
            "path": rel_path,
            "name": resolved.name,
            "content": text,
            "lines": text.count("\n") + 1,
            "bytes": st.st_size,
            "mtimeMs": int(st.st_mtime * 1000),
        }
    except Exception as exc:
        return {"error": f"read error: {exc}"}


def build_export_payload(state: dict[str, Any], mode: str = "full") -> dict[str, Any]:
    """Build a stable dashboard export payload for external integrations.

    mode=full  -> include full state payload under `state`
    mode=tasks -> include only task rows + compact summary counters
    """
    tasks = state.get("tasks") or []
    summary = {
        "total": len(tasks),
        "pending": 0,
        "inProgress": 0,
        "blocked": 0,
        "stuck": 0,
        "backlog": 0,
        "review": 0,
        "done": 0,
    }
    for t in tasks:
        st = str(t.get("status") or "").strip().lower()
        if st == "pending":
            summary["pending"] += 1
        elif st == "in-progress":
            summary["inProgress"] += 1
        elif st == "blocked":
            summary["blocked"] += 1
        elif st == "stuck":
            summary["stuck"] += 1
        elif st == "backlog":
            summary["backlog"] += 1
        elif st == "review":
            summary["review"] += 1
        elif st == "done":
            summary["done"] += 1

    base: dict[str, Any] = {
        "generatedAt": utcnow_iso(),
        "mode": mode,
        "summary": summary,
    }

    if mode == "tasks":
        base["tasks"] = tasks
    else:
        base["state"] = state
    return base


def _coalesce_status(task: dict[str, Any]) -> str:
    if not isinstance(task, dict):
        return "pending"
    st = str(task.get("status") or "pending").strip().lower()
    if st:
        return st
    return "pending"


def _normalize_priority(value: Any) -> str:
    v = (str(value) if value is not None else "")
    if not v:
        return "medium"
    v = v.strip().lower()
    if v in {"high", "medium", "low"}:
        return v
    return "medium"


def _status_to_attention_type(status: str) -> str:
    st = str(status or "").strip().lower()
    if st == "review":
        return "review"
    if st == "blocked":
        return "blocked"
    return "other"


def _build_workstream_payload(state_obj: dict[str, Any]) -> dict[str, Any]:
    source_tasks = state_obj.get("tasks") if isinstance(state_obj, dict) else []
    if not isinstance(source_tasks, list):
        source_tasks = []

    master_index = _load_taskmaster_index()
    by_id: dict[int, dict[str, Any]] = {}

    for t in source_tasks:
        if not isinstance(t, dict):
            continue
        tid = _safe_int(t.get("id"))
        if tid is None:
            continue
        merged = dict(t)
        master_task = master_index.get(tid)
        if isinstance(master_task, dict):
            if not isinstance(merged.get("metadata"), dict) and isinstance(master_task.get("metadata"), dict):
                merged["metadata"] = dict(master_task["metadata"])
            elif isinstance(merged.get("metadata"), dict) and isinstance(master_task.get("metadata"), dict):
                md = dict(merged.get("metadata") or {})
                for mk, mv in master_task.get("metadata", {}).items():
                    if mk not in md:
                        md[mk] = mv
                merged["metadata"] = md
            if "title" not in merged and master_task.get("title"):
                merged["title"] = master_task.get("title")
            if merged.get("status") in (None, "", "unknown") and master_task.get("status"):
                merged["status"] = master_task.get("status")
            if merged.get("priority") in (None, "") and master_task.get("priority"):
                merged["priority"] = master_task.get("priority")
        by_id[tid] = merged

    for tid, master_task in master_index.items():
        if not isinstance(master_task, dict):
            continue
        if tid in by_id:
            continue
        merged = {
            "id": tid,
            "title": master_task.get("title") or f"Task {tid}",
            "status": master_task.get("status") or "pending",
            "priority": master_task.get("priority") or "medium",
        }
        if isinstance(master_task.get("metadata"), dict):
            merged["metadata"] = dict(master_task.get("metadata"))
        by_id[tid] = merged

    groups: dict[str, list[dict[str, Any]]] = {key: [] for key in WORKSTREAM_ORDER}
    status_buckets = {
        "total": 0,
        "done": 0,
        "blocked": 0,
        "review": 0,
        "active": 0,
    }

    tasks = list(by_id.values())
    for task in tasks:
        if not isinstance(task, dict):
            continue
        metadata = task.get("metadata")
        ws_raw = task.get("metadataTriages") if isinstance(task, dict) else None
        if isinstance(metadata, dict):
            ws_raw = metadata.get("triageWave")
        workstream = _normalize_workstream_name(ws_raw)
        groups.setdefault(workstream, [])
        groups[workstream].append(task)

        st = _coalesce_status(task)
        status_buckets["total"] += 1
        if st == "done":
            status_buckets["done"] += 1
        if st == "blocked":
            status_buckets["blocked"] += 1
        if st == "review":
            status_buckets["review"] += 1
        if st != "done":
            status_buckets["active"] += 1

    status_rank_map = {
        "in-progress": 0,
        "review": 1,
        "pending": 2,
        "backlog": 2,
        "stuck": 3,
        "blocked": 4,
        "done": 5,
    }
    priority_rank = {"high": 0, "medium": 1, "low": 2}

    rows = []
    for key in WORKSTREAM_ORDER:
        tasks_ws = groups.get(key, []) if isinstance(groups, dict) else []

        total = len(tasks_ws)
        done_count = 0
        blocked_count = 0
        review_count = 0
        active_count = 0
        for t in tasks_ws:
            st = _coalesce_status(t)
            if st == "done":
                done_count += 1
            else:
                active_count += 1
            if st == "blocked":
                blocked_count += 1
            if st == "review":
                review_count += 1

        def _next_candidate(task: dict[str, Any]) -> tuple[int, int, int]:
            task_status = _coalesce_status(task)
            if task_status == "done":
                return (99, 99, int(task.get("id") or 10**18))
            return (
                status_rank_map.get(task_status, 50),
                priority_rank.get(_normalize_priority(task.get("priority")), 3),
                int(_safe_int(task.get("id")) or 10**18)
            )

        sorted_ws = sorted(tasks_ws, key=lambda t: _next_candidate(t))
        next_up = None
        for t in sorted_ws:
            if _coalesce_status(t) != "done":
                next_up = {
                    "id": _safe_int(t.get("id")),
                    "title": str(t.get("title") or f"Task {t.get('id')}").strip() or f"Task {t.get('id')}",
                    "status": _coalesce_status(t),
                    "priority": _normalize_priority(t.get("priority")),
                }
                break

        milestones = []
        if total:
            for threshold in (25, 50, 75, 100):
                needed = (total * threshold + 99) // 100
                if done_count >= needed:
                    milestones.append(threshold)

        row = {
            "key": key,
            "label": WORKSTREAM_LABELS.get(key, key),
            "priority": WORKSTREAM_PRIORITY.get(key, 999),
            "total": total,
            "done": done_count,
            "active": active_count,
            "blocked": blocked_count,
            "review": review_count,
            "progress": round((done_count * 100.0 / total), 2) if total else 0.0,
            "nextUp": next_up,
            "milestones": milestones,
        }
        rows.append(row)

    attention_review = []
    attention_blocked = []
    attention_milestones: list[dict[str, Any]] = []

    for row in rows:
        for t in groups.get(row["key"], []):
            st = _coalesce_status(t)
            tid = _safe_int(t.get("id"))
            if tid is None:
                continue
            item = {
                "id": tid,
                "title": str(t.get("title") or f"Task {tid}"),
                "workstream": row["key"],
            }
            if st == "review":
                attention_review.append(item)
            elif st == "blocked":
                b = str(t.get("blocker") or t.get("stuckReason") or "").strip()
                if b and b.lower() != "none":
                    item["blocker"] = b
                    attention_blocked.append(item)

        for threshold in row.get("milestones", []):
            if row["done"] > 0:
                attention_milestones.append({
                    "workstream": row["key"],
                    "label": row["label"],
                    "threshold": threshold,
                    "done": row["done"],
                    "total": row["total"],
                })

    if not attention_milestones:
        attention_milestones = []

    return {
        "generatedAt": utcnow_iso(),
        "statusBuckets": status_buckets,
        "streams": sorted(
            rows,
            key=lambda x: (int(x.get("priority", 999)), x.get("label", ""))
        ),
        "attention": {
            "reviewTasks": attention_review,
            "blockedWithBlocker": attention_blocked,
            "milestones": attention_milestones,
        },
    }


HTML = """<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Taskmaster Dashboard</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, -apple-system; margin: 18px; }
    .row { display:flex; gap:14px; flex-wrap:wrap; align-items:stretch; }
    .card { border:1px solid #ddd; border-radius:10px; padding:12px 14px; }
    .k { font-size: 12px; color:#666; }
    .v { font-size: 22px; font-weight: 650; }
    table { border-collapse: collapse; width: 100%; margin-top: 14px; }
    th, td { border-bottom:1px solid #eee; padding:8px 6px; text-align:left; font-size: 13px; vertical-align:top; }
    th { position: sticky; top: 0; background: #fff; }
    .badge { display:inline-block; padding:2px 8px; border-radius:999px; border:1px solid #ddd; font-size: 12px; }
    .done { background:#ecfdf5; border-color:#a7f3d0; }
    .blocked { background:#fff1f2; border-color:#fecdd3; }
    .inprogress { background:#eff6ff; border-color:#bfdbfe; }
    .pending { background:#fafafa; }
    .stuck { background:#fff7ed; border-color:#fdba74; }
    pre { white-space: pre-wrap; background:#fafafa; border:1px solid #eee; padding:10px; border-radius:10px; }
    input[type=password], input[type=text], textarea, select { width: 100%; box-sizing: border-box; padding: 6px 8px; border-radius: 8px; border:1px solid #ddd; }
    textarea { min-height: 54px; }
    button { padding: 6px 10px; border-radius: 8px; border: 1px solid #ddd; background: #fff; cursor:pointer; }
    button.primary { background: #111827; border-color:#111827; color:#fff; }
    .controls { display:flex; gap:8px; align-items:center; }
    .muted { color:#6b7280; font-size:12px; }
    .toast { position: fixed; right: 18px; bottom: 18px; border:1px solid #ddd; background:#fff; padding: 10px 12px; border-radius: 10px; max-width: 420px; box-shadow: 0 6px 18px rgba(0,0,0,.08); display:none; }

    .tabs { display:flex; gap:8px; flex-wrap:wrap; margin: 10px 0 14px; }
    .tabbtn { padding: 6px 10px; border-radius: 999px; border:1px solid #ddd; background:#fff; font-size: 13px; cursor:pointer; }
    .tabbtn.active { background:#111827; border-color:#111827; color:#fff; }
    .tab { display:none; }
    .tab.active { display:block; }

    .memory-meta { margin: 4px 0 8px; color: #6b7280; font-size: 12px; }
    .memory-result-card {
      border: 1px solid #e5e7eb;
      border-radius: 8px;
      padding: 8px 10px;
      margin-bottom: 8px;
      background: #fff;
    }
    .memory-result-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
    .memory-result-path {
      color: #111827;
      font-weight: 600;
      text-decoration: none;
      word-break: break-word;
    }
    .memory-result-path:hover { text-decoration: underline; }
    .memory-result-meta { display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top: 4px; }
    .memory-result-score {
      height: 8px;
      border-radius: 999px;
      background: #e5e7eb;
      overflow: hidden;
      flex: 1;
      min-width: 120px;
    }
    .memory-result-score-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #22c55e, #84cc16); }
    .memory-score-label {
      font-size: 11px;
      min-width: 46px;
      text-align: right;
      color: #4b5563;
    }
    .memory-category {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      border: 1px solid #d1d5db;
      background: #f9fafb;
    }
    .memory-category.daily { color: #1d4ed8; border-color: #bfdbfe; background: #eff6ff; }
    .memory-category.core { color: #047857; border-color: #a7f3d0; background: #ecfdf5; }
    .memory-category.specialized { color: #92400e; border-color: #fde68a; background: #fffbeb; }
    .memory-snippet {
      margin-top: 6px;
      background: #fafafa;
      border: 1px solid #eef2f7;
      border-radius: 6px;
      padding: 6px;
      font-size: 12px;
      line-height: 1.35;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .memory-snippet mark {
      background: #facc15;
      color: inherit;
      border-radius: 2px;
      padding: 0 2px;
    }
  </style>
</head>
<body>
  <h2>Taskmaster Dashboard</h2>

  <div class="tabs">
    <button id="tabbtn-overview" class="tabbtn" onclick="setTab('overview')">Overview</button>
    <button id="tabbtn-tasks" class="tabbtn" onclick="setTab('tasks')">Tasks</button>
    <button id="tabbtn-activity" class="tabbtn" onclick="setTab('activity')">Activity</button>
    <button id="tabbtn-automations" class="tabbtn" onclick="setTab('automations')">Automations</button>
    <button id="tabbtn-memory" class="tabbtn" onclick="setTab('memory')">Memory</button>
    <button id="tabbtn-models" class="tabbtn" onclick="setTab('models')">Models</button>
  </div>

  <div id="tab-overview" class="tab">
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Generated</div>
      <div id=\"meta\" class=\"v\" style=\"font-size:14px; font-weight:500\"></div>
      <div class=\"muted\" style=\"margin-top:8px\">Edits are enabled (protected by Tailscale-only bind). If a token is enabled, it will be saved in this browser.</div>
      <div id=\"tokenWrap\" style=\"margin-top:10px; display:none;\">
        <label class=\"k\">Auth token</label>
        <input id=\"token\" type=\"password\" placeholder=\"token\" />
        <div class=\"controls\" style=\"justify-content:flex-end; margin-top:6px;\">
          <button onclick=\"clearToken()\">Clear token</button>
        </div>
      </div>
      <div class=\"controls\" style=\"margin-top:10px\">
        <button class=\"primary\" onclick=\"load()\">Refresh</button>
      </div>
    </div>
    <div class=\"card\" id=\"counts\"></div>
    <div class=\"card\" id=\"hostHealth\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"concurrency\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"llmUsage\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"modelHealthBanner\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"opsContractPanel\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"faosalePanel\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"latestRunsPanel\" style=\"min-width:420px\"></div>
    <div class=\"card\" id=\"latestKickPanel\" style=\"min-width:420px\"></div>
  </div>


  <div class="row" style="margin-bottom:10px">
    <div class="card" style="min-width:360px; flex:1">
      <div class="k">Agent ownership matrix</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:150px; flex:1">
          <label class="k">agent</label>
          <select id="owner_agent">
            <option value="">all</option>
          </select>
        </div>
        <div style="min-width:150px; flex:1">
          <label class="k">task status</label>
          <select id="owner_status">
            <option value="">all</option>
            <!-- populated dynamically from allowedStatuses -->
          </select>
        </div>
      </div>
      <div id="ownershipMeta" class="muted" style="margin-top:8px">No active assignments.</div>
      <pre id="ownershipRows" style="margin-top:8px; max-height:220px; overflow:auto">NO_DATA</pre>
    </div>
  </div>

  </div> <!-- /tab-overview -->

  <div id="tab-memory" class="tab">
  <h3>Memory</h3>

  <!-- Phase 1: Status cards -->
  <div class="row" style="margin-bottom:10px; align-items:stretch;">
    <div class="card" style="min-width:200px">
      <div class="k">Corpus</div>
      <div id="mem_corpus" style="font-size:14px; font-weight:500">Loading...</div>
    </div>
    <div class="card" style="min-width:200px">
      <div class="k">Source breakdown</div>
      <div id="mem_sources" style="font-size:13px">Loading...</div>
    </div>
    <div class="card" style="min-width:280px">
      <div class="k">Capability health</div>
      <div id="mem_health" style="font-size:13px">Loading...</div>
    </div>
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">File inventory</div>
      <div class="muted">Most recently modified first</div>
      <div class="controls" style="margin:6px 0">
        <button onclick="loadMemoryStatus()">Refresh</button>
        <button class="primary" onclick="reindexMemory()">Reindex</button>
      </div>
      <pre id="mem_files" style="margin-top:6px; max-height:240px; overflow:auto; font-size:12px">Loading...</pre>
      <div id="mem_viewer" style="display:none; margin-top:10px; border-top:1px solid #ddd; padding-top:10px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div class="k" id="mem_viewer_title">File viewer</div>
          <button onclick="closeMemViewer()" style="font-size:12px">Close</button>
        </div>
        <pre id="mem_viewer_content" style="margin-top:6px; max-height:400px; overflow:auto; font-size:12px; white-space:pre-wrap; word-break:break-word"></pre>
      </div>
    </div>
  </div>

  <!-- Existing search cards -->
  <div class="row" style="margin-bottom:10px; align-items:stretch;">
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">Memory search</div>
      <div class="muted">Search MEMORY.md + memory/*.md as document snippets</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:220px; flex:2">
          <label class="k">query</label>
          <input id="memory_q" type="text" placeholder="e.g. decision, blocker, kas" />
        </div>
      </div>
      <div id="memory_search_meta" class="memory-meta" style="margin-top:8px"></div>
      <div id="memory_results" style="margin-top:8px; max-height: 320px; overflow:auto"></div>
      <div class="muted">Searches local memory corpus and returns line-aware snippets.</div>
    </div>
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">Global search</div>
      <div class="muted">Search across tasks + TASK_LOG tail + 5WHY incidents</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:220px; flex:2">
          <label class="k">query</label>
          <input id="global_q" type="text" placeholder="e.g. timeout, device_token_mismatch, T147" />
        </div>
      </div>
      <pre id="global_results" style="margin-top:8px; max-height: 320px; overflow:auto">Type to search…</pre>
      <div class="muted">Tip: <b>⌘/Ctrl+Shift+K</b> to focus global search. Requests auto-cancel while typing.</div>
    </div>
  </div>
  </div> <!-- /tab-memory -->

  <div id="tab-automations" class="tab">
    <h3>Automations</h3>
    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron jobs</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">search</label>
            <input id="cron_q" type="text" placeholder="name/id (e.g. worker, progress, ef5d)" />
          </div>
          <div style="min-width:180px; flex:1">
            <label class="k">filter</label>
            <select id="cron_filter">
              <option value="">all</option>
              <option value="errors">errors only</option>
              <option value="enabled">enabled only</option>
              <option value="disabled">disabled only</option>
            </select>
          </div>
        </div>
        <div class="muted" style="margin-top:8px">Sort: errors desc → status (error first) → last-run age desc.</div>
        <div style="overflow:auto; margin-top:10px; max-height: 520px;">
          <table id="cronTable" style="margin-top:0">
            <thead>
              <tr>
                <th>Name</th>
                <th style="width:80px">Enabled</th>
                <th style="width:150px">Cadence</th>
                <th style="width:130px">Last run</th>
                <th style="width:90px">Dur</th>
                <th style="width:90px">Status</th>
                <th style="width:90px">Errs</th>
                <th style="width:130px">Next run</th>
                <th style="width:90px">Timeout</th>
                <th style="width:200px">Model</th>
                <th style="width:120px">Raw</th>
              </tr>
            </thead>
            <tbody id="cronTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Concurrency / utilization</div>
        <pre id="concurrency" style="margin-top:8px; max-height: 220px; overflow:auto">NO_DATA</pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron runtime telemetry</div>
        <pre id="cronTelemetry" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Model health / fallback observability</div>
        <pre id="modelObservability" style="margin-top:8px; max-height: 160px; overflow:auto"></pre>
        <div style="overflow:auto; margin-top:8px; max-height: 160px;">
          <table style="margin-top:0">
            <thead>
              <tr>
                <th>Job</th>
                <th style="width:70px">Status</th>
                <th style="width:50px">CE</th>
                <th style="width:70px">Age</th>
                <th>Error excerpt</th>
              </tr>
            </thead>
            <tbody id="modelObservabilityTableBody"></tbody>
          </table>
        </div>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">5WHY incident timeline (headings)</div>
        <pre id="incidents" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Sessions (recent)</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:180px; flex:1">
            <label class="k">agent</label>
            <select id="sess_agent">
              <option value="">all</option>
            </select>
          </div>
        </div>
        <pre id="sessions" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">sessionKey</label>
            <input id="sess_key" type="text" placeholder="agent:main:..." />
          </div>
          <div style="min-width:140px; flex:1">
            <label class="k">tag</label>
            <input id="sess_tag" type="text" placeholder="Kas DM" />
          </div>
        </div>
        <div class="controls" style="justify-content:flex-end; margin-top:8px">
          <button onclick="clearSessionTag()">Clear tag</button>
          <button class="primary" onclick="saveSessionTag()">Save tag</button>
        </div>
        <div class="muted" style="margin-top:8px">Best-effort: reads local agent session index; no message contents.</div>
      </div>
    </div>
  </div> <!-- /tab-automations -->

  <div id="tab-tasks" class="tab">
  <h3>Tasks</h3>
  <div id="taskCounts" class="row" style="margin-bottom:8px"></div>
  <div class="row" style="margin-bottom:10px; align-items:center; gap:8px;">
    <div style="max-width:280px; width:100%;">
      <input id="task_q" type="text" placeholder="Search tasks..." oninput="applyTaskFilters()" />
    </div>
    <button onclick="clearTaskFilters()">Clear</button>
    <div class="muted">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus search.</div>
  </div>
  <div class="row" style="align-items:flex-start; gap:12px;">
    <div style="flex:2; min-width:620px;">
      <table>
        <thead>
          <tr><th style=\"width:70px\">ID</th><th>Title</th><th style=\"width:130px\">Status</th><th style=\"width:90px\">Priority</th><th style=\"width:520px\">Actions</th></tr>
        </thead>
        <tbody id=\"tasks\"></tbody>
      </table>
    </div>
    <div id="taskDetailPane" class="card" style="flex:1; min-width:340px; position:sticky; top:12px; max-height:70vh; overflow:auto;">
      <div class="k">Task details</div>
      <div class="muted" style="margin-top:8px">Select a task row to inspect full payload + metadata.</div>
    </div>
  </div>
  </div> <!-- /tab-tasks -->

  <div id="tab-activity" class="tab">
  <h3>Activity feed</h3>
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Filters (persisted in URL)</div>
      <div class=\"row\" style=\"margin-top:8px\">
        <div style=\"min-width:140px; flex:1\">
          <label class=\"k\">kind</label>
          <select id=\"f_kind\">
            <option value=\"\">all</option>
            <option value=\"status\">status</option>
            <option value=\"note\">note</option>
            <option value=\"tasklog\">tasklog</option>
            <option value=\"cron\">cron</option>
            <option value=\"session\">session</option>
          </select>
        </div>
        <div style=\"min-width:160px; flex:2\">
          <label class=\"k\">task</label>
          <input id=\"f_task\" type=\"text\" placeholder=\"e.g. T133\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">since (UTC)</label>
          <input id=\"f_since\" type=\"date\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">until (UTC)</label>
          <input id=\"f_until\" type=\"date\" />
        </div>
      </div>
      <div class=\"controls\" style=\"justify-content:flex-end; margin-top:10px\">
        <button onclick=\"clearActivityFilters()\">Clear</button>
        <button class=\"primary\" onclick=\"applyActivityFilters()\">Apply</button>
      </div>
      <div class=\"muted\" style=\"margin-top:8px\">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus the task filter.</div>
    </div>
    <div class=\"card\" style=\"flex: 1; min-width:320px\">
      <div class=\"k\">Latest events</div>
      <pre id=\"activity\" style=\"margin-top:8px; max-height: 320px; overflow:auto\"></pre>
    </div>
  </div>

  <h3>Recent TASK_LOG tail</h3>
  <pre id=\"log\"></pre>
  </div> <!-- /tab-activity -->

  <div id="tab-models" class="tab">
    <div id="models-content"></div>
  </div> <!-- /tab-models -->

  <div id=\"toast\" class=\"toast\"></div>

<script src="/app.js"></script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # quieter
        return

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict[str, Any]) -> None:
        self._send(code, (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"), "application/json")

    def _require_token(self) -> bool:
        expected = os.environ.get("DASH_TOKEN", "").strip()
        # Safety default: if DASH_TOKEN is not configured, keep POST endpoints disabled.
        if not expected:
            return False
        got = (self.headers.get("X-Auth-Token") or "").strip()
        return got == expected

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query or "")

        if path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        m_task_short = re.match(r"^/tasks/(\d+)$", path)
        if m_task_short:
            task_id = int(m_task_short.group(1))

            tasks_payload = None
            try:
                tasks_payload = load_tasks()
            except Exception:
                tasks_payload = {"master": {"tasks": []}}
            acceptance_payload = _build_parent_acceptance_items(task_id, tasks_payload)
            is_parent_task = bool(acceptance_payload.get("isParent"))
            acceptance_items = acceptance_payload.get("items") if isinstance(acceptance_payload.get("items"), list) else []
            acceptance_card = _render_acceptance_checklist_html(task_id, acceptance_items) if is_parent_task else ""
            child_ids = acceptance_payload.get("children") or []
            child_matrix_html = _render_child_lane_matrix_html(task_id, child_ids, tasks_payload)

            latest_run_session_key, latest_run_session_file, latest_run_id, latest_run_ts = _latest_task_run_envelope(task_id)
            mapped_session_key, mapped_session_file = _agent_map_session(task_id)

            # If explicit agent_map entry exists, use it as the mapped session.
            # If no mapping exists, auto-resolve once as a best-effort fallback.
            if not (mapped_session_key or mapped_session_file):
                sk_auto, sf_auto = _auto_resolve_task_session(task_id)
                if sk_auto:
                    mapped_session_key = sk_auto
                if sf_auto:
                    mapped_session_file = sf_auto

            # Default embed source uses mapped session when present; otherwise use latest run session as a fallback.
            session_key = mapped_session_key or latest_run_session_key
            session_file = mapped_session_file or latest_run_session_file
            embed_session_source = "mapped" if (mapped_session_key or mapped_session_file) else ("latest_run" if (latest_run_session_key or latest_run_session_file) else "none")

            latest_run_meta_bits: list[str] = []
            if latest_run_id:
                latest_run_meta_bits.append(f"runId={latest_run_id}")
            if latest_run_ts is not None:
                latest_run_meta_bits.append(f"latestRunTs={_format_ts_ms(latest_run_ts)}")
            latest_run_meta_txt = " | ".join(latest_run_meta_bits) if latest_run_meta_bits else "No latest run timing metadata available"

            mapped_key_txt = mapped_session_key or ""
            mapped_file_txt = mapped_session_file or ""
            latest_key_txt = latest_run_session_key or ""
            latest_file_txt = latest_run_session_file or ""

            freshness_status = "FRESH"
            freshness_class = "ok"
            if (not latest_key_txt and not latest_file_txt):
                freshness_status = "NO_RUN_EVIDENCE"
                freshness_class = "muted"
            elif not (mapped_key_txt or mapped_file_txt):
                freshness_status = "STALE"
                freshness_class = "bad"
            elif latest_key_txt and mapped_key_txt and mapped_key_txt != latest_key_txt:
                freshness_status = "STALE"
                freshness_class = "bad"
            elif latest_file_txt and mapped_file_txt and mapped_file_txt != latest_file_txt:
                freshness_status = "STALE"
                freshness_class = "bad"

            mapping_freshness_card = (
                "<div class='card' style='flex:1;min-width:360px'><div class='label'>Session mapping freshness</div>"
                f"<div class='val {freshness_class}'>STATUS: {freshness_status}</div>"
                f"<div class='val'>Mapped session: {html.escape(mapped_key_txt or '(no mapped session)')}</div>"
                f"<div class='muted'>mapped sessionFile: {html.escape(mapped_file_txt or '(no mapped session file)')}</div>"
                f"<div class='val'>Latest run session: {html.escape(latest_key_txt or '(no latest run session)')}</div>"
                f"<div class='muted'>latest run sessionFile: {html.escape(latest_file_txt or '(no latest run session file)')} | {html.escape(latest_run_meta_txt)}</div>"
                "</div>"
            )

            gate_strip_html = _render_task_gate_strip_html()
            if session_file or session_key:
                q = f"sessionFile={quote(session_file, safe='')}" if session_file else f"sessionKey={quote(session_key, safe='')}"

                first_user_context = ""
                task_marker_found = False
                task_marker_excerpt = ""
                marker_re = re.compile(rf"(?i)(\bT{task_id}\b|\btask\s*{task_id}\b|\blanePath\b[^\n]*\bT{task_id}\b)")
                try:
                    p = Path(session_file) if session_file else None
                    if p and p.exists():
                        with p.open("r", encoding="utf-8", errors="replace") as f:
                            for i, ln in enumerate(f):
                                if i > 1200:
                                    break
                                ln = (ln or "").strip()
                                if not ln:
                                    continue
                                obj = json.loads(ln)
                                if not isinstance(obj, dict) or obj.get("type") != "message":
                                    continue
                                msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
                                role = str(msg.get("role") or "")
                                parts = msg.get("content") if isinstance(msg.get("content"), list) else []
                                texts: list[str] = []
                                for c in parts:
                                    if not isinstance(c, dict):
                                        continue
                                    if c.get("type") == "text":
                                        t = str(c.get("text") or "").strip()
                                        if t:
                                            texts.append(t)
                                joined = "\n".join(texts).strip()
                                if role == "user" and (not first_user_context) and joined:
                                    first_user_context = joined
                                if joined and marker_re.search(joined):
                                    task_marker_found = True
                                    if not task_marker_excerpt:
                                        task_marker_excerpt = joined[:1000]
                                if first_user_context and task_marker_found:
                                    break
                except Exception:
                    first_user_context = ""

                session_id_txt = html.escape(session_key or "")
                session_file_txt = html.escape(session_file or "")
                context_txt = html.escape(first_user_context or "(No user context extracted from session file yet)")
                marker_status_txt = "FOUND" if task_marker_found else "NOT_FOUND"
                marker_excerpt_txt = html.escape(task_marker_excerpt or f"No explicit T{task_id}/task {task_id}/lanePath marker found in scanned session messages.")

                lane_entries = _lane_run_entries(task_id, limit=6)
                lane_lines: list[str] = []
                for it in lane_entries:
                    ts_iso = _format_ts_ms(it.get("tsMs"))
                    state = str(it.get("state") or "")
                    lane = str(it.get("lanePath") or "")
                    run_id = str(it.get("runId") or "")
                    source = str(it.get("source") or "")
                    parts = [ts_iso]
                    if state:
                        parts.append(f"state={state}")
                    if lane:
                        parts.append(f"lane={lane}")
                    if run_id:
                        parts.append(f"runId={run_id}")
                    if source:
                        parts.append(f"source={source}")
                    lane_lines.append(" | ".join(parts))
                lane_evidence_txt = html.escape("\n".join(lane_lines) or "No lane-runtime entries yet (run_task_map.jsonl empty or missing).")
                progress_panel_html = _render_time_progression_panel_html(_task_time_progression(task_id))
                task_runs_panel_html = _render_latest_runs_card_html(
                    _latest_runs(limit=12, task_id=task_id),
                    title=f"Latest runs (T{task_id})",
                    show_task=False,
                )
                task_kicks_panel_html = _render_worker_kicks_card_html(
                    _latest_worker_kicks(limit=12, task_id=task_id),
                    title=f"Latest kick attempts (T{task_id})",
                    show_task_hint=True,
                )

                outcome_card_html = _task_outcome_scoreboard_card(task_id, window_minutes=60)
                looping_card_html = _render_task_looping_detector_card(task_id, window_minutes=15, min_cycles=5)

                body = (
                    "<!doctype html><html><head><meta charset='utf-8'/>"
                    f"<title>Task {task_id} session</title>"
                    "<meta name='viewport' content='width=device-width, initial-scale=1'/>"
                    "<style>html,body{margin:0;height:100%;font-family:ui-sans-serif,system-ui} .top{padding:10px 12px;border-bottom:1px solid #e5e7eb;background:#fff} .muted{color:#6b7280;font-size:12px}.row{display:flex;gap:10px;flex-wrap:wrap;margin-top:8px}.card{border:1px solid #e5e7eb;border-radius:8px;padding:8px 10px;background:#fafafa;max-width:100%;min-width:280px}.label{font-size:12px;color:#4b5563;margin-bottom:4px}.val{font-family:ui-monospace,monospace;font-size:12px;white-space:pre-wrap;word-break:break-word}.ctx{max-height:130px;overflow:auto}.ok{color:#065f46}.bad{color:#991b1b}.iframeWrap{height:calc(100% - 290px)} iframe{border:0;width:100%;height:100%}</style>"
                    "</head><body>"
                    f"<div class='top'><b>Task T{task_id}</b> <span class='muted'>Session view embedded (URL preserved)</span>"
                    " <span class='muted' style='margin-left:10px'><a href='/' style='text-decoration:none'>← Back to dashboard</a></span>"
                    f"{gate_strip_html}"
                    "<div class='row'>"
                    f"{mapping_freshness_card}"
                    f"<div class='card'><div class='label'>Session embedded in iframe ({embed_session_source})</div><div class='val'>{session_id_txt or '(missing sessionKey in map)'}</div><div class='muted'>sessionFile: {session_file_txt or '(not mapped)'}</div></div>"
                    f"<div class='card'><div class='label'>Task marker in session context (T{task_id})</div><div class='val {'ok' if task_marker_found else 'bad'}'>{marker_status_txt}</div></div>"
                    f"{progress_panel_html}"
                    f"<div class='card' style='flex:1;min-width:360px'><div class='label'>Lane runtime evidence</div><div class='val ctx'>{lane_evidence_txt}</div></div>"
                    f"{outcome_card_html}"
                    f"{looping_card_html}"
                    f"{task_runs_panel_html}"
                    f"{task_kicks_panel_html}"
                    f"<div class='card' style='flex:1;min-width:360px'><div class='label'>Initial context (first user message)</div><div class='val ctx'>{context_txt}</div></div>"
                    f"<div class='card' style='flex:1;min-width:360px'><div class='label'>First explicit task marker excerpt</div><div class='val ctx'>{marker_excerpt_txt}</div></div>"
                    f"{child_matrix_html if is_parent_task else '<div class="card" style="flex:1;min-width:360px"><div class="label">Children</div><div class="val">No children mapped</div></div>'}"
                    f"{acceptance_card}"
                    "</div>"
                    f"<div class='muted' style='margin-top:6px'>sessionFile: {session_file_txt or '(not mapped)'} | scanned up to first ~1200 message lines for task marker</div>"
                    "</div>"
                    f"<div class='iframeWrap'><iframe src='/api/session/view?{q}'></iframe></div>"
                    "</body></html>"
                ).encode("utf-8", errors="replace")
                self._send(200, body, "text/html; charset=utf-8")
                return

            # fallback to task details only when no session mapping is available.
            if is_parent_task:
                outcome_card_html = _task_outcome_scoreboard_card(task_id, window_minutes=60)
                looping_card_html = _render_task_looping_detector_card(task_id, window_minutes=15, min_cycles=5)
                body = (
                    "<!doctype html><html><head><meta charset='utf-8'/>"
                    f"<title>Task {task_id} acceptance</title>"
                    "<meta name='viewport' content='width=device-width, initial-scale=1'/>"
                    "<style>html,body{margin:0;height:100%;font-family:ui-sans-serif,system-ui;color:#111827}"
                    ".top{padding:10px 12px;border-bottom:1px solid #e5e7eb;background:#fff}"
                    ".muted{color:#6b7280;font-size:12px}.row{display:flex;gap:10px;flex-wrap:wrap;margin-top:8px}"
                    ".card{border:1px solid #e5e7eb;border-radius:8px;padding:8px 10px;background:#fafafa;min-width:260px;max-width:100%}"
                    ".label{font-size:12px;color:#4b5563;margin-bottom:4px}.val{font-family:ui-monospace,monospace;font-size:12px;white-space:pre-wrap;word-break:break-word}.ok{color:#065f46}.bad{color:#991b1b}.ctx{max-height:220px;overflow:auto}</style>"
                    "</head><body>"
                    f"<div class='top'><b>Task {task_id}</b> <span class='muted'>Acceptance checklist (no active session mapping found)</span>"
                    " <span class='muted' style='margin-left:10px'><a href='/' style='text-decoration:none'>← Back to dashboard</a></span></div>"
                    f"{gate_strip_html}"
                    "<div class='row' style='padding:10px'>"
                    f"{acceptance_card}"
                    f"{outcome_card_html}"
                    f"{looping_card_html}"
                    f"{child_matrix_html if is_parent_task else '<div class="card" style="min-width:360px"><div class="label">Children</div><div class="val">No children mapped</div></div>'}"
                    "</div>"
                    "</body></html>"
                ).encode("utf-8", errors="replace")
                self._send(200, body, "text/html; charset=utf-8")
            else:
                self.send_response(302)
                self.send_header("Location", f"/?tab=tasks&taskId={task_id}")
                self.end_headers()
            return
        if path == "/app.js":
            body = APP_JS.read_bytes() if APP_JS.exists() else b"// missing app.js\n"
            self._send(200, body, "application/javascript; charset=utf-8")
            return
        if path in {"/snapshot-admin", "/snapshot-admin/", "/snapshot-admin/index.html", "/snapshot-link-registry-admin", "/snapshot-link-registry-admin/", "/snapshot-link-registry-admin/index.html"}:
            body = SNAPSHOT_ADMIN_HTML.read_bytes() if SNAPSHOT_ADMIN_HTML.exists() else b"missing snapshot-admin html\n"
            self._send(200, body, "text/html; charset=utf-8")
            return
        if path in {"/api/runs/latest", "/api/runs/latest.json"}:
            raw_limit = ((qs.get("limit") or ["20"])[0] or "20").strip()
            try:
                limit = int(raw_limit)
            except Exception:
                limit = 20
            limit = max(1, min(100, limit))

            raw_task = ((qs.get("taskId") or [""])[0] or "").strip()
            task_id: int | None = None
            if raw_task:
                try:
                    task_id = int(raw_task)
                except Exception:
                    self._json(400, {"error": "invalid taskId"})
                    return

            runs = _latest_runs(limit=limit, task_id=task_id)
            self._json(
                200,
                {
                    "ok": True,
                    "generatedAt": utcnow_iso(),
                    "limit": limit,
                    "taskId": task_id,
                    "count": len(runs),
                    "runs": runs,
                },
            )
            return
        if path in {"/api/worker-kicks/latest", "/api/worker-kicks/latest.json"}:
            raw_limit = ((qs.get("limit") or ["20"])[0] or "20").strip()
            try:
                limit = int(raw_limit)
            except Exception:
                limit = 20
            limit = max(1, min(200, limit))

            raw_task = ((qs.get("taskId") or [""])[0] or "").strip()
            task_id: int | None = None
            if raw_task:
                try:
                    task_id = int(raw_task)
                except Exception:
                    self._json(400, {"error": "invalid taskId"})
                    return

            kicks = _latest_worker_kicks(limit=limit, task_id=task_id)
            self._json(
                200,
                {
                    "ok": True,
                    "generatedAt": utcnow_iso(),
                    "limit": limit,
                    "taskId": task_id,
                    "count": len(kicks),
                    "kicks": kicks,
                },
            )
            return
        if path in {"/api/snapshot-link/resolve", "/api/snapshot-link/resolve.json"}:
            snapshot_id = ((qs.get("snapshotId") or [""])[0] or "").strip()
            futarchy_id = ((qs.get("futarchyId") or [""])[0] or "").strip()
            if not snapshot_id and not futarchy_id:
                self._json(400, {"ok": False, "error": "snapshotId_or_futarchyId_required"})
                return
            cmd = [
                "python3",
                str(ROOT / "scripts/snapshot_link_resolver.py"),
            ]
            if snapshot_id:
                cmd.extend(["--snapshot-id", snapshot_id])
            if futarchy_id:
                cmd.extend(["--futarchy-id", futarchy_id])
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
                if proc.returncode != 0:
                    self._json(502, {"ok": False, "error": "resolver_failed", "stderr": (proc.stderr or "")[:240]})
                    return
                payload = json.loads((proc.stdout or "{}").strip() or "{}")
                if not isinstance(payload, dict):
                    self._json(502, {"ok": False, "error": "invalid_resolver_payload"})
                    return

                # resolver owns telemetry persistence; API returns resolver payload verbatim
                self._json(200, payload)
                return
            except Exception as e:
                self._json(502, {"ok": False, "error": "resolver_exception", "detail": str(e)[:240]})
                return

        if path == "/api/healthz":
            has_state = STATE.exists() or (_LAST_STATE_BYTES is not None)
            age_ms = int((time.time() - _LAST_STATE_TS) * 1000) if _LAST_STATE_TS else None
            self._json(
                200 if has_state else 503,
                {
                    "ok": has_state,
                    "stateAvailable": has_state,
                    "stateAgeMs": age_ms,
                },
            )
            return
        if path == "/api/models":
            # Serve agent archetype + model health data for the Models tab.
            try:
                import json as _json
                oc_path = os.path.expanduser("~/.openclaw/openclaw.json")
                oc_data = _json.loads(open(oc_path, encoding="utf-8").read()) if os.path.isfile(oc_path) else {}
                agents_list = oc_data.get("agents", {}).get("list", [])
                defaults = oc_data.get("agents", {}).get("defaults", {})
                providers = oc_data.get("models", {}).get("providers", {})

                # Read modelsStatus from cached state if available
                state_data, _, _ = _read_state_snapshot()
                models_status = {}
                if state_data:
                    try:
                        parsed = _json.loads(state_data) if isinstance(state_data, (str, bytes)) else state_data
                        models_status = parsed.get("modelsStatus", {})
                    except Exception:
                        pass

                archetypes = []
                for agent in agents_list:
                    model = agent.get("model", {})
                    archetypes.append({
                        "id": agent.get("id"),
                        "default": agent.get("default", False),
                        "primary": model.get("primary"),
                        "fallbacks": model.get("fallbacks", []),
                        "subagents": agent.get("subagents"),
                        "thinkingDefault": defaults.get("thinkingDefault", "medium"),
                    })

                provider_info = {}
                for name, cfg in providers.items():
                    provider_info[name] = {
                        "models": [m.get("id") for m in cfg.get("models", [])],
                        "baseUrl": cfg.get("baseUrl"),
                    }
                # Add built-in providers
                provider_info["claude-cli"] = {
                    "models": ["opus", "sonnet", "haiku"],
                    "baseUrl": "local-cli",
                    "command": defaults.get("cliBackends", {}).get("claude-cli", {}).get("command", "claude"),
                }
                provider_info["openai-codex"] = {
                    "models": ["gpt-5.3-codex-spark", "gpt-5.3-codex", "gpt-5.1-mini"],
                    "baseUrl": "oauth",
                }

                resp = {
                    "archetypes": archetypes,
                    "providers": provider_info,
                    "modelsStatus": models_status,
                    "aliases": defaults.get("models", {}),
                    "thinkingDefault": defaults.get("thinkingDefault", "medium"),
                }
                self._json(200, resp)
            except Exception as e:
                self._json(500, {"error": str(e)[:240]})
            return

        if path == "/api/state.json":
            started_ts = time.time()
            # State refreshed by background thread every 30s.
            # run_export()  # moved to background thread
            data, degraded, fallback_reason = _read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            meta = _state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            payload = _inject_state_meta(data, meta)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-State-Fallback", "1" if degraded else "0")
            self.send_header("X-State-Fallback-Reason", fallback_reason or "none")
            self.send_header("X-State-Freshness-Age-Sec", str(meta.get("freshnessAgeSec")))
            self.send_header("X-Response-Ceiling-Breached", "1" if meta.get("responseCeilingBreached") else "0")
            self.end_headers()
            self.wfile.write(payload)
            return
        if path in {"/api/export", "/api/export.json"}:
            started_ts = time.time()
            # Keep export endpoint responsive; rely on last snapshot/fallback cache.
            data, degraded, fallback_reason = _read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            try:
                state = json.loads(data.decode("utf-8"))
            except Exception:
                self._json(500, {"error": "invalid state payload"})
                return
            mode = ((qs.get("mode") or ["full"])[0] or "full").strip().lower()
            if mode not in {"full", "tasks"}:
                self._json(400, {"error": "invalid mode", "allowed": ["full", "tasks"]})
                return
            payload = build_export_payload(state if isinstance(state, dict) else {}, mode=mode)
            payload["meta"] = _state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            self._json(200, payload)
            return
        if path == "/api/search":
            q = (qs.get("q") or [""])[0]
            self._json(200, global_search(str(q), limit=40))
            return
        if path == "/api/task-outcomes":
            tid_raw = (qs.get("taskId") or [""])[0]
            win_raw = (qs.get("minutes") or ["60"])[0]
            try:
                tid = int(str(tid_raw))
            except Exception:
                self._json(400, {"error": "invalid taskId"})
                return
            try:
                mins = max(1, min(24*60, int(str(win_raw))))
            except Exception:
                mins = 60
            self._json(200, {"taskId": tid, "scoreboard": _task_outcome_scoreboard(tid, window_minutes=mins)})
            return
        if path == "/api/memory/status":
            self._json(200, memory_status())
            return
        if path == "/api/memory/file":
            fpath = (qs.get("path") or [""])[0]
            if not fpath:
                self._json(400, {"error": "missing path parameter"})
                return
            result = memory_file_read(str(fpath))
            code = 200 if "error" not in result else (403 if "denied" in str(result.get("error","")).lower() else 404)
            self._json(code, result)
            return
        if path == "/api/memory/search":
            q = (qs.get("q") or [""])[0]
            limit_raw = (qs.get("limit") or ["50"])[0]
            try:
                limit = max(1, min(200, int(str(limit_raw))))
            except Exception:
                limit = 50
            self._json(200, memory_search(str(q), limit=limit))
            return
        if path == "/api/session/view":
            session_key = str((qs.get("sessionKey") or [""])[0] or "").strip()
            session_file_q = str((qs.get("sessionFile") or [""])[0] or "").strip()
            if not session_key and not session_file_q:
                self._send(400, b"missing sessionKey/sessionFile", "text/plain; charset=utf-8")
                return
            body = (
                "<!doctype html><html><head><meta charset='utf-8'/>"
                "<title>Session tail</title>"
                "<style>body{font-family:ui-monospace,monospace;padding:12px} pre{white-space:pre-wrap;word-break:break-word;border:1px solid #ddd;border-radius:8px;padding:10px;background:#fafafa;min-height:60vh} .muted{color:#666}</style>"
                "</head><body>"
                f"<h3>Session: {session_key}</h3>"
                "<div class='muted'>Live tail (auto-refresh every 2s)</div>"
                "<div style='margin:8px 0'><button id='pauseBtn'>Pause</button> <button id='resumeBtn'>Resume</button> <button id='jumpBtn'>Jump to bottom</button> <button id='modeBtn'>Mode: Readable</button> <span id='meta' class='muted'></span></div>"
                "<pre id='out'>Loading...</pre>"
                "<details style='margin-top:8px'><summary>Raw JSONL</summary><pre id='raw' style='max-height:28vh; overflow:auto'></pre></details>"
                "<script>"
                f"const sessionKey={json.dumps(session_key)}; const sessionFile={json.dumps(session_file_q)}; let offset=0; let paused=false; let readable=true; let rawBuf=''; const out=document.getElementById('out'); const raw=document.getElementById('raw'); const meta=document.getElementById('meta');"
                "function pickText(obj){ try{ const m=obj.message||{}; const c=m.content; if(typeof c==='string') return c; if(Array.isArray(c)){ return c.map(x=> (x&&typeof x==='object' && typeof x.text==='string')?x.text:'').filter(Boolean).join(' ');} }catch(e){} return ''; }"
                "function render(){ const lines=rawBuf.split(/\\n/).filter(Boolean); if(!readable){ out.textContent=lines.join('\\n'); return;} const rows=[]; const clean=(s)=> (s==null?'':String(s)); const tsOf=(o)=>{ let ts=(o.timestamp||o.ts||o.createdAt||o.time||((o.message||{}).createdAt)||'').toString(); if(!ts&&o.createdAtMs){ try{ ts=new Date(Number(o.createdAtMs)).toISOString(); }catch(e){} } if(!ts&&o.updatedAtMs){ try{ ts=new Date(Number(o.updatedAtMs)).toISOString(); }catch(e){} } return ts; }; const pickPrompt=(a)=>{ if(!a||typeof a!=='object') return ''; return a.prompt||a.message||a.task||a.query||a.text||a.command||''; }; let firstUser=''; for(const ln of lines){ try{ const o=JSON.parse(ln); const ts=tsOf(o); const p=ts?ts+' | ':''; if(o.type==='message' && o.message){ const m=o.message; const role=(m.role||'').toString(); const content=Array.isArray(m.content)?m.content:[]; if(role==='assistant' || role==='user'){ const txt=clean(pickText(m)); if(role==='user' && !firstUser && txt) firstUser=txt; if(txt) rows.push(p+role+': '+txt); for(const c of content){ if(c&&c.type==='toolCall'){ const nm=(c.name||'tool'); const argsObj=(c.arguments&&typeof c.arguments==='object')?c.arguments:{}; rows.push(p+'assistant.toolCall: '+nm); rows.push(p+'  args: '+JSON.stringify(argsObj)); const prm=pickPrompt(argsObj); if(prm) rows.push(p+'  prompt: '+clean(prm)); } } continue; } if(role==='toolResult'){ const name=(m.toolName||'tool'); const d=(m.details||{}); const code=(d.exitCode!=null)?(' exit='+d.exitCode):''; const err=(m.isError?' ERROR':''); const agg=clean(d.aggregated||pickText(m)||''); rows.push(p+'toolResult: '+name+code+err); if(agg) rows.push(p+'  output: '+agg); if(m.content&&Array.isArray(m.content)){ const full=m.content.filter(x=>x&&x.type==='text').map(x=>clean(x.text)).filter(Boolean).join('\\n'); if(full) rows.push(p+'  full_text: '+full); } continue; } const txt=clean(pickText(m)); if(txt) rows.push(p+role+': '+txt); continue; } const kind=(o.type||'event').toString(); if(kind==='thinking_level_change'){ rows.push(p+'thinking: level='+String(o.thinkingLevel||'')+' id='+String(o.id||'')); continue; } const txt=clean(o.text||o.summary||''); if(txt) rows.push(p+kind+': '+txt); }catch(e){ rows.push('parse_error: '+e.message); } } if(firstUser){ rows.unshift('initial_context: '+firstUser); } out.textContent=rows.join('\\n')||'No readable events yet'; raw.textContent=lines.join('\\n'); }"
                "document.getElementById('pauseBtn').onclick=()=>{paused=true}; document.getElementById('resumeBtn').onclick=()=>{paused=false; tick()}; document.getElementById('jumpBtn').onclick=()=>{window.scrollTo(0,document.body.scrollHeight)}; document.getElementById('modeBtn').onclick=()=>{readable=!readable; document.getElementById('modeBtn').textContent='Mode: '+(readable?'Readable':'Raw'); render();};"
                "async function tick(){ if(paused) return; try{ const nearBottom=(window.innerHeight + window.scrollY) >= (document.body.offsetHeight - 80); const q=sessionFile?('sessionFile='+encodeURIComponent(sessionFile)):('sessionKey='+encodeURIComponent(sessionKey)); const r=await fetch('/api/session/tail?'+q+'&offset='+offset+'&limit=131072',{cache:'no-store'}); const j=await r.json(); if(!r.ok){ meta.textContent=' error: '+(j.error||r.status); setTimeout(tick,2000); return;} if(j.chunk){ rawBuf += j.chunk; render(); if(nearBottom){ window.scrollTo(0,document.body.scrollHeight); } } offset = Number(j.nextOffset||offset); meta.textContent=' offset='+offset+' file='+String(j.fileSize||0)+' updatedAt='+String(j.updatedAt||'n/a')+' mode=full'; }catch(e){ meta.textContent=' fetch error'; } setTimeout(tick,2000);}"
                "tick();"
                "</script></body></html>"
            ).encode("utf-8", errors="replace")
            self._send(200, body, "text/html; charset=utf-8")
            return
        if path == "/api/session/tail":
            session_key = str((qs.get("sessionKey") or [""])[0] or "").strip()
            session_file_q = str((qs.get("sessionFile") or [""])[0] or "").strip()
            if not session_key and not session_file_q:
                self._json(400, {"error": "missing sessionKey/sessionFile"})
                return
            try:
                offset = int((qs.get("offset") or ["0"])[0] or "0")
            except Exception:
                offset = 0
            try:
                limit = int((qs.get("limit") or ["65536"])[0] or "65536")
            except Exception:
                limit = 65536
            offset = max(0, offset)
            limit = max(1024, min(limit, 512000))

            session_file = None
            if session_file_q:
                cand = Path(session_file_q)
                # allowlist: only session jsonl files under ~/.openclaw/agents/*/sessions/
                if cand.suffix == '.jsonl' and '/.openclaw/agents/' in str(cand).replace('\\\\','/') and '/sessions/' in str(cand).replace('\\\\','/'):
                    session_file = str(cand)
            if not session_file:
                data, _, _ = _read_state_snapshot()
                if not data:
                    self._json(500, {"error": "state not found"})
                    return
                try:
                    state = json.loads(data.decode("utf-8")) if isinstance(data, (bytes, bytearray)) else {}
                except Exception:
                    state = {}
                sessions = ((state.get("sessions") or {}).get("agents") or {}) if isinstance(state, dict) else {}
                for _, info in sessions.items():
                    items = info.get("items") if isinstance(info, dict) else None
                    if not isinstance(items, list):
                        continue
                    for it in items:
                        if not isinstance(it, dict):
                            continue
                        if str(it.get("sessionKey") or "") == session_key:
                            session_file = str(it.get("sessionFile") or "").strip() or None
                            break
                    if session_file:
                        break
            if not session_file:
                self._json(404, {"error": "session not found"})
                return
            p = Path(session_file)
            if not p.exists():
                self._json(404, {"error": "session file missing"})
                return
            try:
                size = p.stat().st_size
                if offset > size:
                    offset = size
                with p.open("rb") as f:
                    f.seek(offset)
                    blob = f.read(limit)
                chunk = blob.decode("utf-8", errors="replace")
                self._json(200, {"ok": True, "chunk": chunk, "nextOffset": offset + len(blob), "fileSize": size, "updatedAt": utcnow_iso()})
                return
            except Exception:
                self._json(500, {"error": "failed to read tail"})
                return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        if not self._require_token():
            self._json(401, {"error": "unauthorized"})
            return

        path = self.path.split("?", 1)[0]

        # ── Memory reindex endpoint ──
        if path == "/api/memory/reindex":
            try:
                result = memory_status()
                self._json(200, result)
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return

        m_status = re.match(r"^/api/task/(\d+)/status$", path)
        m_note = re.match(r"^/api/task/(\d+)/note$", path)
        m_tag = re.match(r"^/api/session/tag$", path)
        if not (m_status or m_note or m_tag):
            self._json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._json(400, {"error": "invalid json"})
            return

        who = "Kas (dashboard)"
        now = utcnow_iso()

        if m_tag:
            session_key = str((body.get("sessionKey") or "")).strip()
            tag_raw = body.get("tag")
            if not session_key:
                self._json(400, {"error": "sessionKey required"})
                return

            tags_obj = load_session_tags()
            old_val = tags_obj.get(session_key)

            # Normalize tag payload: string -> [string], array -> deduped array.
            tags: list[str] = []
            if isinstance(tag_raw, str):
                s = tag_raw.strip()
                if s:
                    tags = [s]
            elif isinstance(tag_raw, list):
                seen: set[str] = set()
                for x in tag_raw:
                    if not isinstance(x, str):
                        continue
                    s = x.strip()
                    if not s or s in seen:
                        continue
                    seen.add(s)
                    tags.append(s)

            if tags:
                tags_obj[session_key] = tags if len(tags) > 1 else tags[0]
            else:
                tags_obj.pop(session_key, None)

            save_session_tags(tags_obj)
            # run_export()  # moved to background thread
            append_event(
                {
                    "ts": now,
                    "kind": "session_tag",
                    "sessionKey": session_key,
                    "from": old_val,
                    "to": (tags if tags else None),
                    "by": who,
                    "source": "dashboard",
                    "sourceType": "human",
                }
            )
            self._json(200, {"ok": True, "sessionKey": session_key, "tag": (tags[0] if len(tags) == 1 else tags) if tags else None})
            return

        task_id = int((m_status or m_note).group(1))

        # Mutations are small; we keep it simple but safe: backup + atomic write.
        obj = load_tasks()
        task = find_task(obj, task_id)
        if not task:
            self._json(404, {"error": f"task {task_id} not found"})
            return

        backup_file(TASKMASTER)

        if m_status:
            status = (body.get("status") or "").strip()
            if status not in ALLOWED_STATUS:
                self._json(400, {"error": "invalid status"})
                return
            old = task.get("status", "pending")

            # Phase 4 gate: pending -> in-progress requires an active lane claim.
            if old == "pending" and status == "in-progress":
                if not _lane_claim_active_for_task(task_id):
                    self._json(
                        409,
                        {
                            "error": "session_claim_missing",
                            "reasonCode": "session_claim_missing",
                            "message": "Cannot move to in-progress without active lane claim/lease.",
                        },
                    )
                    return

            # Phase 4 gate: review-before-done by default.
            force_done = bool(body.get("forceDone") or body.get("force_done"))
            if status == "done" and old != "review" and not force_done:
                self._json(
                    409,
                    {
                        "error": "review_required_before_done",
                        "reasonCode": "review_required_before_done",
                        "message": "Move task to review before done (or set forceDone=true with reason).",
                    },
                )
                return

            task["status"] = status
            if status in {"blocked", "done", "backlog"}:
                _release_lane_for_task(task_id)

            now_ms = utcnow_ms()
            task["updatedAtMs"] = now_ms
            if old == "pending" and status == "in-progress" and task.get("startedAtMs") is None:
                task["startedAtMs"] = now_ms
            if status == "done":
                if task.get("completedAtMs") is None:
                    task["completedAtMs"] = now_ms
                if task.get("startedAtMs") is None:
                    task["startedAtMs"] = now_ms

            # Persist stable task metadata for UI even if TASK_LOG is trimmed.
            meta = load_task_meta()
            key = str(task_id)
            entry = meta.get(key) if isinstance(meta.get(key), dict) else {}
            if not isinstance(entry, dict):
                entry = {}
            entry.setdefault("createdAtMs", task.get("createdAtMs") or now_ms)
            entry["updatedAtMs"] = now_ms
            if task.get("startedAtMs") is not None:
                entry.setdefault("startedAtMs", task.get("startedAtMs"))
            if task.get("completedAtMs") is not None:
                entry.setdefault("completedAtMs", task.get("completedAtMs"))
            meta[key] = entry
            save_task_meta(meta)

            save_tasks(obj)
            run_sync()
            extra = ""
            if status == "done" and old != "review" and force_done:
                reason = str(body.get("reasonCode") or body.get("reason") or "force_done_override").strip()
                extra = f" | reasonCode={reason}"
            append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | action: status change | from: {old} | to: {status} | by: {who}{extra}")
            append_event({"ts": now, "kind": "status", "task": f"T{task_id}", "from": old, "to": status, "by": who, "source": "dashboard", "sourceType": "human", "reasonCode": (str(body.get("reasonCode") or "").strip() or None)})
            _append_structured_transition(task_id=task_id, status=status, old_status=old, who=who, reason_code=(str(body.get("reasonCode") or "").strip() or None))
            self._json(200, {"ok": True, "taskId": task_id, "from": old, "to": status})
            return

        if m_note:
            note = (body.get("note") or "").strip()
            if not note:
                self._json(400, {"error": "note empty"})
                return
            now_ms = utcnow_ms()
            task["updatedAtMs"] = now_ms

            meta = load_task_meta()
            key = str(task_id)
            entry = meta.get(key) if isinstance(meta.get(key), dict) else {}
            if not isinstance(entry, dict):
                entry = {}
            entry.setdefault("createdAtMs", task.get("createdAtMs") or now_ms)
            entry["updatedAtMs"] = now_ms
            if task.get("startedAtMs") is not None:
                entry.setdefault("startedAtMs", task.get("startedAtMs"))
            if task.get("completedAtMs") is not None:
                entry.setdefault("completedAtMs", task.get("completedAtMs"))
            meta[key] = entry
            save_task_meta(meta)

            save_tasks(obj)
            run_sync()
            append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | note: {note} | by: {who}")
            append_event({"ts": now, "kind": "note", "task": f"T{task_id}", "note": note, "by": who, "source": "dashboard", "sourceType": "human"})
            self._json(200, {"ok": True, "taskId": task_id})
            return


def _write_startup_health(ok: bool, host: str, port: int, checks: list[dict[str, Any]], remediation: list[str]) -> None:
    payload = {
        "ts": utcnow_iso(),
        "ok": bool(ok),
        "bind": host,
        "port": int(port),
        "checks": checks,
        "remediation": remediation,
    }
    STARTUP_HEALTH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STARTUP_HEALTH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(STARTUP_HEALTH)


def _tailscale_ipv4s() -> list[str]:
    try:
        out = subprocess.check_output(["tailscale", "ip", "-4"], text=True, stderr=subprocess.DEVNULL, timeout=3)
        vals = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if vals:
            return vals
    except Exception:
        pass
    try:
        out = subprocess.check_output(["ip", "-4", "addr", "show", "dev", "tailscale0"], text=True, stderr=subprocess.DEVNULL, timeout=3)
        vals: list[str] = []
        for ln in out.splitlines():
            m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)/", ln)
            if m:
                vals.append(m.group(1))
        return vals
    except Exception:
        return []


def validate_startup_or_exit(host: str, port: int) -> None:
    checks: list[dict[str, Any]] = []
    remediation: list[str] = []
    ok = True

    # Bind address must be a concrete IPv4 address (not wildcard/loopback).
    try:
        ip = ipaddress.ip_address(host)
        good = isinstance(ip, ipaddress.IPv4Address) and not ip.is_loopback and not ip.is_unspecified
        checks.append({"name": "bind_ipv4", "ok": good, "detail": host})
        if not good:
            ok = False
            remediation.append("Set DASH_BIND to a concrete Tailscale IPv4 (not 0.0.0.0/127.0.0.1).")
    except Exception:
        ok = False
        checks.append({"name": "bind_ipv4", "ok": False, "detail": host})
        remediation.append("Set DASH_BIND to a valid IPv4 address, e.g. your tailscale ip -4 value.")

    # Port must be usable and in range.
    port_ok = isinstance(port, int) and 1 <= port <= 65535
    checks.append({"name": "port_range", "ok": port_ok, "detail": port})
    if not port_ok:
        ok = False
        remediation.append("Set DASH_PORT to an integer between 1 and 65535.")

    # If tailscale is available, bind must match a local tailscale address.
    ts_ips = _tailscale_ipv4s()
    ts_check_ok = (not ts_ips) or (host in ts_ips)
    checks.append({"name": "tailscale_bind_match", "ok": ts_check_ok, "detail": {"bind": host, "tailscaleIps": ts_ips}})
    if not ts_check_ok:
        ok = False
        remediation.append("DASH_BIND is not present on tailscale0. Run 'tailscale ip -4' and update DASH_BIND.")

    # Ensure socket bindability before serving.
    sock_ok = False
    sock_detail: str | None = None
    if port_ok:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            sock_ok = True
        except Exception as exc:
            sock_detail = str(exc)
        finally:
            s.close()
    checks.append({"name": "bind_probe", "ok": sock_ok, "detail": sock_detail or f"{host}:{port}"})
    if not sock_ok:
        ok = False
        remediation.append("Address/port bind probe failed; verify interface exists and port is free.")

    _write_startup_health(ok=ok, host=host, port=port, checks=checks, remediation=remediation)
    if not ok:
        msg = {
            "error": "dashboard_startup_invariant_failed",
            "bind": host,
            "port": port,
            "checks": checks,
            "remediation": remediation,
            "healthFile": str(STARTUP_HEALTH),
        }
        print(json.dumps(msg, ensure_ascii=False), flush=True)
        raise SystemExit(2)


def _periodic_export_loop():
    """Background thread: re-export state.json every 30s."""
    while True:
        time.sleep(30)
        try:
            run_export()
        except Exception:
            pass

def main() -> None:
    host = os.environ.get("DASH_BIND", "100.71.71.17")
    try:
        port = int(os.environ.get("DASH_PORT", "3000"))
    except Exception:
        port = -1
    validate_startup_or_exit(host=host, port=port)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"listening on http://{host}:{port}")
    export_thread = threading.Thread(target=_periodic_export_loop, daemon=True)
    export_thread.start()
    print("Background export thread started (30s interval)", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
