#!/usr/bin/env python3
"""stale_inprogress_guard.py

Detect Taskmaster tasks that are stuck in status=in-progress with no activity for
N minutes and optionally auto-recover them.

Design goals:
- Deterministic (no LLM calls)
- Safe-mode aware: if host is in safe-mode, exit quietly (NO_REPLY)
- Idempotent: repeated runs should not keep rewriting the same transitions
- Quiet by default: NO_REPLY when no action needed

Policies (instance defaults):
- If a task is in-progress and has had no TASK_LOG activity for > --stale-minutes,
  transition it to status=stuck with stuckReason=stale_no_task_log_activity.
  (This is conservative: it preserves evidence of interruption.)

Usage:
  python3 scripts/stale_inprogress_guard.py [--apply] [--stale-minutes 30] [--quiet]

Exit codes:
  0 ok
  2 error
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WORKSPACE = Path("/home/ubuntu/.openclaw/workspace")
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG = WORKSPACE / "TASK_LOG.md"
SAFE_MODE_FILE = WORKSPACE / "data" / "safe_mode.json"
APPEND = WORKSPACE / "scripts" / "task_log_append.py"
STUCK_INCIDENT = WORKSPACE / "scripts" / "5why_stuck_incident.py"

ISO_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})Z\s*\|")
TASK_ID_RE = re.compile(r"\|\s*T(\d+)\s*\|")


@dataclass
class Finding:
    task_id: int
    minutes_since: float
    last_ts: str | None


def _parse_iso_z(ts_prefix: str) -> dt.datetime | None:
    """Parse 'YYYY-MM-DDTHH:MM:SS' (no Z) as UTC."""
    try:
        return dt.datetime.fromisoformat(ts_prefix).replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def _safe_mode_enabled() -> bool:
    try:
        data = json.loads(SAFE_MODE_FILE.read_text())
        return bool(data.get("safeMode"))
    except FileNotFoundError:
        return False
    except Exception:
        # Fail closed: treat as safe mode if file is unreadable.
        return True


def _read_tasks() -> list[dict[str, Any]]:
    data = json.loads(TASKS_JSON.read_text())
    tasks = (data.get("master") or {}).get("tasks") or []
    if not isinstance(tasks, list):
        return []
    return tasks


def _write_tasks(tasks: list[dict[str, Any]]) -> None:
    data = json.loads(TASKS_JSON.read_text())
    data.setdefault("master", {})["tasks"] = tasks
    TASKS_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _last_tasklog_by_task() -> dict[int, dt.datetime]:
    """Return last UTC timestamp per task id seen in TASK_LOG.md."""
    last: dict[int, dt.datetime] = {}
    if not TASK_LOG.exists():
        return last

    # Parse from the end for speed; cap to last ~5000 lines.
    lines = TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-5000:]
    for line in reversed(lines):
        m_id = TASK_ID_RE.search(line)
        if not m_id:
            continue
        try:
            tid = int(m_id.group(1))
        except Exception:
            continue
        if tid in last:
            continue

        m_ts = ISO_TS_RE.match(line)
        if not m_ts:
            continue
        ts = _parse_iso_z(m_ts.group(1))
        if not ts:
            continue
        last[tid] = ts

    return last


def _stale_inprogress(*, stale_minutes: float) -> list[Finding]:
    tasks = _read_tasks()
    inprog = [t for t in tasks if t.get("status") == "in-progress"]
    if not inprog:
        return []

    last_by = _last_tasklog_by_task()
    now = dt.datetime.now(dt.timezone.utc)

    findings: list[Finding] = []
    for t in inprog:
        tid = int(t.get("id"))
        last_dt = last_by.get(tid)
        if last_dt is None:
            # If there's never been a log line for this task, fall back to updatedAtMs/startedAtMs.
            ref_ms = t.get("updatedAtMs") or t.get("startedAtMs")
            if isinstance(ref_ms, (int, float)):
                last_dt = dt.datetime.fromtimestamp(float(ref_ms) / 1000.0, tz=dt.timezone.utc)

        if last_dt is None:
            continue

        minutes = (now - last_dt).total_seconds() / 60.0
        if minutes > stale_minutes:
            findings.append(
                Finding(task_id=tid, minutes_since=minutes, last_ts=last_dt.strftime("%Y-%m-%dT%H:%M:%SZ"))
            )

    findings.sort(key=lambda f: (-f.minutes_since, f.task_id))
    return findings


def _append_task_log(*, task_id: int, evidence: str, stale_minutes: float) -> None:
    if not APPEND.exists():
        return
    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(task_id),
            "--action",
            "stale_inprogress_stuck",
            "--evidence",
            evidence,
            "--status",
            "stuck",
            "--blocker",
            f"stale_no_task_log_activity_{int(stale_minutes)}m",
            "--next",
            "Select next runnable task (skip stuck + dependency-blocked).",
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
            "stale_inprogress_guard",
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


def _apply_findings(findings: list[Finding], *, stale_minutes: float) -> list[int]:
    if not findings:
        return []

    tasks = _read_tasks()
    byid = {int(t.get("id")): t for t in tasks}
    now_ms = int(time.time() * 1000)

    changed: list[int] = []
    for f in findings:
        t = byid.get(f.task_id)
        if not t:
            continue
        if t.get("status") != "in-progress":
            continue

        t["status"] = "stuck"
        t["stuckAtMs"] = now_ms
        t["updatedAtMs"] = now_ms
        t["stuckReason"] = "stale_no_task_log_activity"
        changed.append(f.task_id)

        evidence = (
            f"Marked stuck due to stale in-progress (no TASK_LOG activity for >{stale_minutes:.0f}m). "
            f"lastActivity={f.last_ts or 'unknown'}"
        )
        _append_task_log(task_id=f.task_id, evidence=evidence, stale_minutes=stale_minutes)
        _append_stuck_incident(
            task_id=f.task_id,
            title=(t.get("title") or f"T{f.task_id}"),
            reason="stale_no_task_log_activity",
            transition_key=f"T{f.task_id}:stale_no_task_log_activity:{now_ms}",
            evidence=evidence,
        )

    if changed:
        _write_tasks(tasks)

    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description="Detect stale in-progress tasks and optionally auto-recover")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--stale-minutes", type=float, default=45.0)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if _safe_mode_enabled():
        print("NO_REPLY")
        return 0

    try:
        findings = _stale_inprogress(stale_minutes=float(args.stale_minutes))
        if not findings:
            print("NO_REPLY" if args.quiet else "OK")
            return 0

        if not args.apply:
            parts = [f"T{f.task_id}:{f.minutes_since:.1f}m" for f in findings[:10]]
            print("STALE_INPROGRESS " + " ".join(parts))
            return 0

        changed = _apply_findings(findings, stale_minutes=float(args.stale_minutes))
        if not changed:
            print("NO_REPLY" if args.quiet else "OK")
            return 0

        print("RECOVERED " + " ".join(f"T{x}" for x in changed))
        return 0

    except Exception as e:
        sys.stderr.write(f"ERROR stale_inprogress_guard: {type(e).__name__}: {e}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
