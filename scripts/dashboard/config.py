"""Shared constants, paths, and utility functions for the dashboard package."""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
HEARTBEAT = ROOT / "data/task-dashboard/exporter-heartbeat.json"
EXPORTER_LOG = ROOT / "logs/exporter-stderr.log"
WORKER_ENVELOPE_GUARD_STATE = ROOT / "data/lane-runtime/worker_envelope_guard_state.json"
ORCH_SESSIONS = Path('/home/ubuntu/.openclaw/agents/overseer/sessions')
AGENTS_DIR = Path('/home/ubuntu/.openclaw/agents')
CLAUDE_PROJECTS = Path('/home/ubuntu/.claude/projects')
LIFECYCLE_JSONL = ROOT / "data/task-dashboard/task_run_lifecycle.jsonl"
PAUSE_NEW_TASKS_JSON = ROOT / "data/control/pause_new_tasks.json"
INCIDENTS_DB = ROOT / "data" / "incidents" / "incidents.db"

_TASK_LOG_KV_RE = re.compile(r"^(?P<k>[A-Za-z][\w\s-]*)\s*[:=]\s*(?P<v>.*)$")

# Canonical ordered status list — single source of truth for server, frontend, and scripts.
ALLOWED_STATUS_LIST = ["pending", "in-progress", "blocked", "changes-requested", "stuck", "backlog", "review", "done"]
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

# Module-level mutable shared state
_EXPORT_LOCK = threading.Lock()
_LAST_STATE_BYTES: bytes | None = None
_LAST_STATE_TS = 0.0
_LAST_EXPORT_TS = 0.0
_DEFAULT_API_BUDGET_MS = 250
MEMORY_FILES = [ROOT / "MEMORY.md", ROOT / "memory"]


# ── Utility functions ──

def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utcnow_ms() -> int:
    return int(time.time() * 1000)


def _coerce_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coerce_task_id_list(value: Any) -> list[int]:
    if isinstance(value, list):
        result = []
        for v in value:
            try:
                result.append(int(v))
            except (TypeError, ValueError):
                pass
        return result
    if isinstance(value, str):
        result = []
        for part in value.split(","):
            part = part.strip()
            if part:
                try:
                    result.append(int(part))
                except (TypeError, ValueError):
                    pass
        return result
    return []


def _format_ts_ms(ts_ms: object) -> str:
    if ts_ms is None:
        return ""
    try:
        val = int(ts_ms)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(ts_ms)
    if val <= 0:
        return ""
    return datetime.fromtimestamp(val / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _format_duration_ms(duration_ms: int | None) -> str:
    if duration_ms is None or duration_ms < 0:
        return "-"
    secs = duration_ms // 1000
    if secs < 60:
        return f"{secs}s"
    if secs < 3600:
        return f"{secs // 60}m {secs % 60}s"
    hours = secs // 3600
    mins = (secs % 3600) // 60
    return f"{hours}h {mins}m"


def _format_ms_duration(ms: int | None) -> str:
    if ms is None or ms < 0:
        return "-"
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    return f"{s // 60}m{s % 60:02d}s"


def _format_ms_delta(ms_delta: int | None) -> str:
    if ms_delta is None:
        return ""
    sign = "+" if ms_delta >= 0 else "-"
    v = abs(ms_delta) // 1000
    if v < 60:
        return f"{sign}{v}s"
    return f"{sign}{v // 60}m{v % 60:02d}s"


def _normalize_status(value: Any) -> str:
    if not isinstance(value, str):
        return "pending"
    v = value.strip().lower()
    return v if v in ALLOWED_STATUS else "pending"


def _normalize_workstream_name(value: Any) -> str:
    if not isinstance(value, str):
        return "other"
    v = value.strip().lower()
    mapping = {
        "ceo-ops": "ceo-ops", "ceo_ops": "ceo-ops", "ceo": "ceo-ops", "ops": "ceo-ops",
        "dashboard": "dashboard", "dash": "dashboard",
        "futarchy": "futarchy",
        "telegram": "telegram", "tg": "telegram",
        "infra": "infra", "infrastructure": "infra",
    }
    return mapping.get(v, "other")


def _normalize_priority(value: Any) -> str:
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("high", "medium", "low", "backlog"):
            return v
    if isinstance(value, (int, float)):
        n = int(value)
        if n <= 1:
            return "high"
        if n <= 2:
            return "medium"
        if n <= 3:
            return "low"
        return "backlog"
    return "medium"


def _status_badge_class(status: str) -> str:
    return {
        "pending": "badge-pending",
        "in-progress": "badge-progress",
        "blocked": "badge-blocked",
        "changes-requested": "badge-changes",
        "stuck": "badge-stuck",
        "backlog": "badge-backlog",
        "review": "badge-review",
        "done": "badge-done",
    }.get(status, "badge-pending")


def _status_to_stage(status: str) -> str:
    return {
        "pending": "queued",
        "in-progress": "running",
        "blocked": "blocked",
        "stuck": "blocked",
        "changes-requested": "review",
        "review": "review",
        "done": "done",
        "backlog": "queued",
    }.get(status, "queued")


def _status_to_attention_type(status: str) -> str:
    return {
        "pending": "normal",
        "in-progress": "active",
        "blocked": "blocked",
        "stuck": "blocked",
        "changes-requested": "review",
        "review": "review",
        "done": "complete",
        "backlog": "dormant",
    }.get(status, "normal")


def _parse_iso_utc_to_ms(ts_txt: str) -> int | None:
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            dt = datetime.strptime(ts_txt.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue
    return None
