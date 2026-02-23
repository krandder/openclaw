#!/usr/bin/env python3
"""Task timebox guard (deterministic).

Enforces a maximum no-progress window for tasks in status=in-progress.

If a task has no meaningful progress for longer than --max-minutes,
this script marks it as status=stuck and appends a TASK_LOG entry.

Design goals:
- Deterministic: no LLM work, no network calls.
- Cheap: bounded file reads; safe to run every worker tick.
- Forward-compatible: if startedAtMs is missing, we infer from TASK_LOG and
  backfill startedAtMs for future runs.

Output:
- Prints NO_REPLY when no tasks were modified (default).
- Otherwise prints one summary line per task marked stuck.

Exit codes:
- 0 on success.
- 2 if tasks.json is missing/unreadable.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG = WORKSPACE / "TASK_LOG.md"
APPEND = WORKSPACE / "scripts" / "task_log_append.py"
STALE_GUARD = WORKSPACE / "scripts" / "stale_inprogress_guard.py"
STUCK_INCIDENT = WORKSPACE / "scripts" / "5why_stuck_incident.py"
SAFE_MODE = WORKSPACE / "data" / "safe_mode.json"

LOG_RE = re.compile(
    r"^(?P<ts>\S+)\s+\|\s+T(?P<id>\d+)\s+\|\s+(?P<action>[^|]+)\|\s+(?P<rest>.*)$"
)
STATUS_RE = re.compile(r"\bstatus=(?P<status>[a-z-]+)\b")


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _dt_to_ms(x: dt.datetime) -> int:
    return int(x.timestamp() * 1000)


def _ms_to_dt(ms: int) -> dt.datetime:
    return dt.datetime.fromtimestamp(ms / 1000.0, tz=dt.timezone.utc)


def _parse_ts(ts: str) -> dt.datetime | None:
    ts = (ts or "").strip()
    if not ts:
        return None
    # Expected: 2026-02-15T03:00:00Z
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    try:
        return dt.datetime.fromisoformat(ts)
    except Exception:
        return None


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json_atomic(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _infer_in_progress_enter_times() -> dict[int, dt.datetime]:
    """Infer last-entered-in-progress time per task from TASK_LOG.

    We scan in chronological order and record transition edges:
      prev_status != in-progress AND status == in-progress

    Lines not matching the canonical pipe format are ignored.
    """

    enter: dict[int, dt.datetime] = {}
    last_status: dict[int, str] = {}

    if not TASK_LOG.exists():
        return enter

    for raw in TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LOG_RE.match(raw)
        if not m:
            continue
        tid = int(m.group("id"))
        ts = _parse_ts(m.group("ts"))
        if not ts:
            continue
        rest = m.group("rest")
        sm = STATUS_RE.search(rest)
        if not sm:
            continue
        st = sm.group("status")
        prev = last_status.get(tid)
        if st == "in-progress" and prev != "in-progress":
            enter[tid] = ts
        last_status[tid] = st

    return enter


def _is_meaningful_progress_action(action: str) -> bool:
    act = (action or "").strip().lower()
    if not act:
        return False

    if act in {
        "lane_selected",
        "lane_dispatch_filter",
        "watchdog",
        "timebox_stuck",
        "timebox_split",
    }:
        return False

    if act.startswith("worker_envelope_"):
        return act in {"worker_envelope_continue", "worker_envelope_pivot", "worker_envelope_done"}

    return act in {
        "verify",
        "implement",
        "fix",
        "build",
        "test",
        "investigate",
        "research",
        "patch",
        "refactor",
    }


def _infer_last_progress_times(enter: dict[int, dt.datetime]) -> dict[int, dt.datetime]:
    """Infer latest meaningful progress timestamp per in-progress task.

    Progress is intentionally stricter than activity: noisy selection-only events
    do not count, while worker envelope continue/pivot and concrete verify actions do.
    """

    progress: dict[int, dt.datetime] = dict(enter)

    if not TASK_LOG.exists():
        return progress

    for raw in TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LOG_RE.match(raw)
        if not m:
            continue
        tid = int(m.group("id"))
        ts = _parse_ts(m.group("ts"))
        if not ts:
            continue

        rest = m.group("rest")
        sm = STATUS_RE.search(rest)
        status = (sm.group("status") if sm else "")
        if status != "in-progress":
            continue

        start = enter.get(tid)
        if start and ts < start:
            continue

        action = str(m.group("action") or "")
        if not _is_meaningful_progress_action(action):
            continue

        prev = progress.get(tid)
        if prev is None or ts > prev:
            progress[tid] = ts

    return progress


def _append_task_log(*, task_id: int, evidence: str, max_minutes: int) -> None:
    if not APPEND.exists():
        return

    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(task_id),
            "--action",
            "timebox_stuck",
            "--evidence",
            evidence,
            "--status",
            "stuck",
            "--blocker",
            f"timebox_{max_minutes}m",
            "--next",
            "Select next runnable task (skip stuck + dependency-blocked).",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _append_split_log(*, task_id: int, split_ids: list[int]) -> None:
    if not APPEND.exists():
        return
    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(task_id),
            "--action",
            "timebox_split",
            "--evidence",
            f"Auto-split created follow-up tasks after timebox overrun: {', '.join('T'+str(x) for x in split_ids)}",
            "--status",
            "stuck",
            "--blocker",
            "timebox_40m",
            "--next",
            f"Continue execution on split tasks {', '.join('T'+str(x) for x in split_ids)}.",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _append_stuck_incident(*, task_id: int, title: str, reason: str, transition_key: str, evidence: str) -> None:
    if not STUCK_INCIDENT.exists():
        return
    subprocess.run(
        [
            "python3",
            str(STUCK_INCIDENT),
            "--task-id",
            str(task_id),
            "--task-title",
            title,
            "--reason",
            reason,
            "--component",
            "task_timebox_guard",
            "--transition-key",
            transition_key,
            "--evidence",
            evidence,
            "--quiet",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _safe_mode_active(block_level: str) -> bool:
    try:
        data = json.loads(SAFE_MODE.read_text(encoding="utf-8"))
    except Exception:
        return False

    safe_mode = bool(data.get("safeMode"))
    level = str(data.get("level") or "").strip().upper()
    mode = (block_level or "warn").strip().lower()
    if mode not in {"warn", "critical"}:
        mode = "warn"

    if mode == "warn":
        return safe_mode

    if level == "CRITICAL":
        return True
    if level == "WARN":
        return False
    return safe_mode


def _ensure_auto_split(*, tasks: list[dict[str, Any]], parent: dict[str, Any], now_ms: int) -> list[int]:
    """Create deterministic follow-up tasks for a timebox-stuck task once."""
    try:
        parent_id = int(parent.get("id"))
    except Exception:
        return []

    existing = [
        int(t.get("id"))
        for t in tasks
        if t.get("splitFromTaskId") == parent_id and isinstance(t.get("id"), int)
    ]
    if existing:
        parent.setdefault("splitTaskIds", existing)
        parent.setdefault("splitGeneratedAtMs", now_ms)
        return sorted(existing)

    max_id = max((int(t.get("id")) for t in tasks if isinstance(t.get("id"), int)), default=0)
    title = (parent.get("title") or f"T{parent_id}").strip()
    base_priority = (parent.get("priority") or "medium").lower()

    t1 = {
        "id": max_id + 1,
        "priority": base_priority,
        "status": "pending",
        "title": f"{title} — split A: isolate minimal reproducible unit",
        "description": f"Auto-created from T{parent_id} after 40m timebox overrun. Build minimal, verifiable slice with explicit acceptance criteria.",
        "details": f"Parent task T{parent_id} exceeded timebox. Produce smallest testable unit and validation command/output.",
        "splitFromTaskId": parent_id,
        "createdAtMs": now_ms,
        "updatedAtMs": now_ms,
    }
    t2 = {
        "id": max_id + 2,
        "priority": base_priority,
        "status": "pending",
        "title": f"{title} — split B: integrate + verify acceptance",
        "description": f"Auto-created from T{parent_id} after 40m timebox overrun. Integrate split A result and verify parent acceptance criteria.",
        "details": f"Depends on split A task T{max_id + 1}. Keep scope tight and include deterministic verification evidence.",
        "splitFromTaskId": parent_id,
        "dependsOn": [max_id + 1],
        "createdAtMs": now_ms,
        "updatedAtMs": now_ms,
    }

    tasks.extend([t1, t2])
    parent["splitTaskIds"] = [t1["id"], t2["id"]]
    parent["splitGeneratedAtMs"] = now_ms
    return [t1["id"], t2["id"]]


def main() -> int:
    ap = argparse.ArgumentParser(description="Mark long-running in-progress tasks as stuck")
    ap.add_argument("--max-minutes", type=int, default=40)
    ap.add_argument("--quiet", action="store_true", help="Print NO_REPLY when no changes (default behavior)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-safe-mode", action="store_true", help="Skip transitions when host safe-mode is active")
    ap.add_argument(
        "--safe-block-level",
        choices=["warn", "critical"],
        default="warn",
        help="Safety level threshold used by --skip-safe-mode",
    )
    args = ap.parse_args()

    max_minutes = max(1, int(args.max_minutes or 40))
    # Auto-split is disabled by default for now; enable explicitly with TASK_TIMEBOX_AUTOSPLIT=1
    auto_split_enabled = os.getenv("TASK_TIMEBOX_AUTOSPLIT", "0").strip().lower() in {"1", "true", "yes", "on"}

    if args.skip_safe_mode and _safe_mode_active(args.safe_block_level):
        print("NO_REPLY")
        return 0

    if not TASKS_JSON.exists():
        print(f"ERROR: missing {TASKS_JSON}")
        return 2

    now = _utc_now()
    now_ms = _dt_to_ms(now)

    obj = _load_json(TASKS_JSON)
    tasks = obj.get("master", {}).get("tasks", [])

    enter = _infer_in_progress_enter_times()
    progress = _infer_last_progress_times(enter)

    changed_lines: list[str] = []

    for t in tasks:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue

        if (t.get("status") or "pending") != "in-progress":
            continue

        start_dt: dt.datetime | None = None

        # Prefer explicit startedAtMs if present.
        started_ms = t.get("startedAtMs")
        if isinstance(started_ms, (int, float)):
            start_dt = _ms_to_dt(int(started_ms))

        # Otherwise infer from TASK_LOG transitions.
        inferred = enter.get(tid)
        if inferred and (start_dt is None or inferred > start_dt):
            start_dt = inferred
            # Backfill startedAtMs for future runs.
            t["startedAtMs"] = _dt_to_ms(inferred)

        # If we still cannot infer a start, initialize now (avoid false-stuck).
        if start_dt is None:
            t.setdefault("startedAtMs", now_ms)
            continue

        progress_dt = progress.get(tid) or start_dt
        if progress_dt < start_dt:
            progress_dt = start_dt

        last_progress_ms = _dt_to_ms(progress_dt)
        if int(t.get("lastProgressAtMs") or 0) != last_progress_ms:
            t["lastProgressAtMs"] = last_progress_ms

        idle_s = (now - progress_dt).total_seconds()
        if idle_s <= max_minutes * 60:
            continue

        idle_m = int(idle_s // 60)
        evidence = (
            f"Marked stuck after {idle_m}m without meaningful progress (threshold {max_minutes}m). "
            f"lastProgressAt={progress_dt.strftime('%Y-%m-%dT%H:%M:%SZ')}"
        )

        if args.dry_run:
            changed_lines.append(
                f"DRY_RUN: T{tid} would be stuck (no_progress={idle_m}m > {max_minutes}m)"
            )
            continue

        t["status"] = "stuck"
        t["stuckAtMs"] = now_ms
        t["stuckReason"] = f"no_progress_{max_minutes}m"
        t["updatedAtMs"] = now_ms

        changed_lines.append(f"T{tid} -> stuck (no_progress={idle_m}m > {max_minutes}m)")
        _append_task_log(task_id=tid, evidence=evidence, max_minutes=max_minutes)
        _append_stuck_incident(
            task_id=tid,
            title=(t.get("title") or f"T{tid}"),
            reason=f"no_progress_{max_minutes}m",
            transition_key=f"T{tid}:no_progress_{max_minutes}m:{now_ms}",
            evidence=evidence,
        )

        if auto_split_enabled:
            split_ids = _ensure_auto_split(tasks=tasks, parent=t, now_ms=now_ms)
            if split_ids:
                changed_lines.append(f"T{tid} -> split follow-ups created: {', '.join('T'+str(x) for x in split_ids)}")
                _append_split_log(task_id=tid, split_ids=split_ids)

    if args.dry_run:
        # Do not persist changes.
        if not changed_lines:
            print("NO_REPLY")
        else:
            print("\n".join(changed_lines))
        return 0

    # Also apply stale-in-progress recovery (no TASK_LOG activity) as a secondary guard.
    # This is intentionally called from the worker's timebox guard so Taskmaster writes
    # remain single-writer (the task worker).
    if STALE_GUARD.exists():
        subprocess.run(
            [
                "python3",
                str(STALE_GUARD),
                "--apply",
                "--quiet",
                "--stale-minutes",
                str(max(45, max_minutes)),
            ],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )

    if changed_lines:
        _save_json_atomic(TASKS_JSON, obj)
        print("\n".join(changed_lines))
        return 0

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
