#!/usr/bin/env python3
"""CLI equivalent of the MCP `delegate` tool.

Creates a tracked task in tasks.json with the same schema and validation
as openclaw-mcp-server.mjs executeDelegateTool(). Works via exec for
agents without MCP support.

Usage:
    python3 delegate.py --title "Review T500" --task "Review the changes..." \
        --assignee coder --reviewer hermes

    python3 delegate.py --title "Research pricing" --task "..." \
        --assignee analyst --priority high --consulted hermes
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
REGISTRY_JSON = WORKSPACE / "agents" / "registry.json"

PRIORITIES = ("backlog", "low", "medium", "high", "critical")


def _load_registry() -> dict:
    """Load agent registry from agents/registry.json."""
    if REGISTRY_JSON.exists():
        return json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    return {"agents": [], "specialRoles": {"reviewer": ["human"], "consulted": []}}


def _agent_choices(field: str) -> tuple[str, ...]:
    """Derive valid choices for a field from the registry."""
    reg = _load_registry()
    agents = [a["id"] for a in reg.get("agents", []) if a.get(field)]
    extras = reg.get("specialRoles", {}).get(field, [])
    return tuple(agents + extras)


def load_tasks() -> tuple[dict | list, list]:
    """Load tasks, supporting both flat list and nested master format."""
    if not TASKS_JSON.exists():
        TASKS_JSON.parent.mkdir(parents=True, exist_ok=True)
        initial = {"master": {"tasks": []}}
        _save_atomic(initial)
        return initial, []
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data, data
    tasks = data.get("master", {}).get("tasks", [])
    return data, tasks


def _save_atomic(data: dict | list) -> None:
    tmp = TASKS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(TASKS_JSON)


def delegate(
    title: str,
    task: str,
    assignee: str | None = None,
    priority: str = "medium",
    reviewer: str | None = None,
    consulted: str | None = None,
) -> dict:
    data, tasks = load_tasks()
    max_id = max((int(t.get("id", 0)) for t in tasks), default=0)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    new_task = {
        "id": max_id + 1,
        "title": title,
        "description": task,
        "status": "pending",
        "priority": priority,
        "assignee": assignee,
        "reviewer": reviewer,
        "consulted": consulted,
        "dependencies": [],
        "subtasks": [],
        "metadata": {
            "createdAt": now,
            "createdBy": "delegate",
            "label": f"T{max_id + 1}",
        },
    }

    tasks.append(new_task)

    if not isinstance(data, list):
        data["master"]["tasks"] = tasks

    _save_atomic(data)

    msg = (
        f"Task T{new_task['id']} created. The executor will dispatch {assignee} automatically."
        if assignee
        else f"Task T{new_task['id']} created (unassigned). Assign an agent to dispatch."
    )

    return {
        "taskId": new_task["id"],
        "status": "pending",
        "assignee": assignee,
        "priority": priority,
        "message": msg,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Create a tracked task (CLI equivalent of MCP delegate tool)"
    )
    assignees = _agent_choices("assignable")
    reviewers = _agent_choices("reviewer")
    consulted = _agent_choices("consulted")

    ap.add_argument("--title", required=True, help="Short title for the task")
    ap.add_argument("--task", required=True, help="Detailed task description for the agent")
    ap.add_argument(
        "--assignee", choices=assignees, default=None,
        help=f"Agent to assign: {', '.join(assignees)}",
    )
    ap.add_argument(
        "--priority", choices=PRIORITIES, default="medium",
        help="Task priority (default: medium)",
    )
    ap.add_argument(
        "--reviewer", choices=reviewers, default=None,
        help=f"Agent that reviews completed work: {', '.join(reviewers)}",
    )
    ap.add_argument(
        "--consulted", choices=consulted, default=None,
        help=f"Agent to ask if assignee gets blocked: {', '.join(consulted)}",
    )
    args = ap.parse_args()

    result = delegate(
        title=args.title,
        task=args.task,
        assignee=args.assignee,
        priority=args.priority,
        reviewer=args.reviewer,
        consulted=args.consulted,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
