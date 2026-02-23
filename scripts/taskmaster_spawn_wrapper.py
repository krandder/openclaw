#!/usr/bin/env python3
"""TaskMaster spawn wrapper — create a tracked task entry before delegating to a subagent.

Usage:
    python3 taskmaster_spawn_wrapper.py \
        --agent-id coder \
        --task "Implement authentication middleware" \
        [--parent-task-id 42] \
        [--priority high] \
        [--label "T494"]

Output (JSON):
    {"taskId": 494, "label": "T494", "agentId": "coder", "status": "in-progress"}

This script:
1. Reads .taskmaster/tasks/tasks.json to find the next available task ID
2. Creates a new task entry with status "in-progress" and the assigned agent
3. Logs the delegation to TASK_LOG.md via task_log_append.py
4. Prints JSON so the calling agent can reference the task ID
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG_APPEND = Path(__file__).resolve().parent / "task_log_append.py"


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_tasks() -> tuple[dict | list, list]:
    """Load tasks.json and return (full_data, tasks_list).
    Supports both formats: flat list [] or nested {"master": {"tasks": []}}."""
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data, data
    tasks = data.get("master", {}).get("tasks", [])
    return data, tasks


def _next_task_id(tasks: list) -> int:
    """Find the next available task ID."""
    max_id = 0
    for t in tasks:
        tid = int(t.get("id", 0))
        if tid > max_id:
            max_id = tid
    return max_id + 1


def _save_tasks(data: dict) -> None:
    """Atomically write tasks.json."""
    tmp = TASKS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(TASKS_JSON)


def _log_to_task_log(task_id: int, action: str, evidence: str, status: str, agent_id: str) -> None:
    """Append a structured line to TASK_LOG.md via task_log_append.py."""
    cmd = [
        sys.executable, str(TASK_LOG_APPEND),
        "--task-id", str(task_id),
        "--action", action,
        "--evidence", evidence,
        "--status", status,
        "--next", f"Delegated to agent '{agent_id}'",
    ]
    try:
        subprocess.run(cmd, check=True, timeout=10, capture_output=True)
    except Exception as e:
        print(f"Warning: TASK_LOG append failed: {e}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description="Create a TaskMaster task for subagent delegation")
    ap.add_argument("--agent-id", required=True, help="Target agent ID (coder, coder-lite, analyst, hermes)")
    ap.add_argument("--task", required=True, help="Task description/title")
    ap.add_argument("--parent-task-id", type=int, help="Parent task ID (for subtask linking)")
    ap.add_argument("--priority", default="medium", choices=["high", "medium", "low"], help="Task priority")
    ap.add_argument("--label", help="Custom label (auto-generated as T<id> if omitted)")
    ap.add_argument("--details", default="", help="Extended task details/context")
    args = ap.parse_args()

    # Load current tasks
    data, tasks = _load_tasks()
    new_id = _next_task_id(tasks)
    label = args.label or f"T{new_id}"
    now = _now_iso()

    # Build new task entry (matching TaskMaster schema)
    new_task = {
        "id": new_id,
        "title": args.task,
        "description": args.details or args.task,
        "status": "in-progress",
        "priority": args.priority,
        "dependencies": [],
        "subtasks": [],
        "metadata": {
            "agentId": args.agent_id,
            "label": label,
            "createdAt": now,
            "createdBy": "taskmaster_spawn_wrapper",
            "delegationType": "sessions_spawn",
        },
    }

    # Link as subtask if parent provided
    if args.parent_task_id:
        new_task["dependencies"].append(args.parent_task_id)
        # Also add to parent's subtasks list
        for t in tasks:
            if int(t.get("id", 0)) == args.parent_task_id:
                subs = t.get("subtasks", [])
                subs.append(new_id)
                t["subtasks"] = subs
                break

    # Append to tasks list and save
    tasks.append(new_task)
    if isinstance(data, list):
        # flat list format — data IS tasks, already mutated
        pass
    else:
        data["master"]["tasks"] = tasks
    _save_tasks(data)

    # Log to TASK_LOG.md
    _log_to_task_log(
        task_id=new_id,
        action="spawn_delegate",
        evidence=f"Created task '{args.task}' delegated to agent '{args.agent_id}' (priority={args.priority})",
        status="in-progress",
        agent_id=args.agent_id,
    )

    # Output JSON result
    result = {
        "taskId": new_id,
        "label": label,
        "agentId": args.agent_id,
        "status": "in-progress",
        "parentTaskId": args.parent_task_id,
        "priority": args.priority,
    }
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
