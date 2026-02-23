#!/usr/bin/env python3
"""TaskMaster status updater — update a task's status after subagent completion.

Usage:
    python3 taskmaster_update_status.py \
        --task-id 494 \
        --status done \
        [--evidence "Implemented auth middleware in src/auth.ts"] \
        [--blocker "none"]

This script:
1. Reads .taskmaster/tasks/tasks.json
2. Updates the specified task's status
3. Logs the status change to TASK_LOG.md via task_log_append.py
4. Prints JSON confirmation
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG_APPEND = Path(__file__).resolve().parent / "task_log_append.py"

# Canonical statuses (hyphenated). Underscore variants accepted and normalized on write.
CANONICAL_STATUSES = {"pending", "in-progress", "blocked", "stuck", "backlog", "review", "done"}
VALID_STATUSES = CANONICAL_STATUSES | {"in_progress"}  # accept underscore input too


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_tasks() -> tuple[dict | list, list]:
    """Supports both formats: flat list [] or nested {"master": {"tasks": []}}."""
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data, data
    tasks = data.get("master", {}).get("tasks", [])
    return data, tasks


def _save_tasks(data: dict) -> None:
    tmp = TASKS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(TASKS_JSON)


def _log_to_task_log(task_id: int, action: str, evidence: str, status: str, blocker: str | None = None) -> None:
    cmd = [
        sys.executable, str(TASK_LOG_APPEND),
        "--task-id", str(task_id),
        "--action", action,
        "--evidence", evidence,
        "--status", status,
    ]
    if blocker and blocker != "none":
        cmd.extend(["--blocker", blocker])
    try:
        subprocess.run(cmd, check=True, timeout=10, capture_output=True)
    except Exception as e:
        print(f"Warning: TASK_LOG append failed: {e}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description="Update a TaskMaster task status")
    ap.add_argument("--task-id", type=int, required=True, help="Task ID to update")
    ap.add_argument("--status", required=True, choices=sorted(VALID_STATUSES), help="New status")
    ap.add_argument("--evidence", default="", help="Description of what was done/why status changed")
    ap.add_argument("--blocker", default="none", help="Blocker description (if blocked/stuck)")
    ap.add_argument("--next", dest="next_step", default="", help="Next step description")
    args = ap.parse_args()

    # Load and find the task
    data, tasks = _load_tasks()
    target = None
    for t in tasks:
        if int(t.get("id", 0)) == args.task_id:
            target = t
            break

    if target is None:
        print(json.dumps({"error": f"Task {args.task_id} not found"}))
        return 1

    old_status = target.get("status", "?")
    now = _now_iso()

    # Normalize underscore variants to hyphenated (canonical form)
    canonical = args.status.replace("_", "-")

    # Update the task
    target["status"] = canonical

    # Update metadata
    meta = target.get("metadata", {})
    meta["lastUpdatedAt"] = now
    meta["lastUpdatedBy"] = "taskmaster_update_status"
    if canonical == "done":
        meta["completedAt"] = now
    target["metadata"] = meta

    # Save
    if isinstance(data, list):
        pass  # flat list — data IS tasks, already mutated
    else:
        data["master"]["tasks"] = tasks
    _save_tasks(data)

    # Determine action name for TASK_LOG
    if canonical == "done":
        action = "delegate_complete"
    elif canonical in ("blocked", "stuck"):
        action = "delegate_blocked"
    elif canonical == "review":
        action = "delegate_review"
    else:
        action = f"status_update_{canonical}"

    evidence = args.evidence or f"Status changed from '{old_status}' to '{canonical}'"

    # Log to TASK_LOG.md
    _log_to_task_log(
        task_id=args.task_id,
        action=action,
        evidence=evidence,
        status=canonical,
        blocker=args.blocker if args.blocker != "none" else None,
    )

    # Output confirmation
    result = {
        "taskId": args.task_id,
        "title": target.get("title", ""),
        "oldStatus": old_status,
        "newStatus": canonical,
        "agentId": meta.get("agentId", "unknown"),
        "updatedAt": now,
    }
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
