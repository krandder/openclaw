#!/usr/bin/env python3
"""CLI equivalent of the MCP `delegate` tool.

Creates a tracked task in tasks.json with the same schema and validation
as openclaw-mcp-server.mjs executeDelegateTool(). Works via exec for
agents without MCP support.

Usage:
    python3 delegate.py --title "Review T500" --task "Review the changes..." \
        --assignee coder --reviewer overseer

    python3 delegate.py --title "Research pricing" --task "..." \
        --assignee analyst --priority high --consulted hermes

    python3 delegate.py --title "Long-running task" --task "..." \
        --assignee overseer --informed session
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
REGISTRY_JSON = WORKSPACE / "agents" / "registry.json"

PRIORITIES = ("backlog", "low", "medium", "high", "critical")
EXPLICIT_EMPTY_INFORMED_MARKERS = {"none", "off", "false", "0", "-", "null"}
SESSION_INFORMED_MARKERS = {"session", "current-session", "telegram:session"}


def _load_registry() -> dict:
    """Load agent registry from agents/registry.json."""
    if REGISTRY_JSON.exists():
        return json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    return {"agents": [], "members": [], "specialRoles": {"reviewer": [], "consulted": []}}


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


def _current_session_key() -> str:
    return (os.getenv("OPENCLAW_SESSION_KEY", "") or os.getenv("SESSION_KEY", "")).strip()


def _parse_telegram_informed_from_session_key(session_key: str | None) -> str | None:
    if not session_key:
        return None
    parts = [p.strip() for p in str(session_key).split(":")]
    lowered = [p.lower() for p in parts]
    if "telegram" not in lowered:
        return None

    idx = lowered.index("telegram")
    scope = lowered[idx + 1] if idx + 1 < len(lowered) else ""
    if scope in {"direct", "group"}:
        target = ":".join(parts[idx + 2:]).strip()
        return f"telegram:{target}" if target else None

    account_id = parts[idx + 1] if idx + 1 < len(parts) else ""
    nested_scope = lowered[idx + 2] if idx + 2 < len(lowered) else ""
    if account_id and nested_scope in {"direct", "group"}:
        target = ":".join(parts[idx + 3:]).strip()
        return f"telegram:{account_id}:{target}" if target else None

    return None


def _split_informed_values(values: list[str] | None) -> list[str]:
    out: list[str] = []
    for value in values or []:
        if not isinstance(value, str):
            continue
        for chunk in value.split(","):
            token = chunk.strip()
            if token:
                out.append(token)
    return out


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def _default_informed_targets() -> list[str]:
    raw = (os.getenv("OPENCLAW_DELEGATE_INFORMED", "") or os.getenv("OPENCLAW_INFORMED", "")).strip()
    if not raw:
        return []
    return _normalize_informed([raw], allow_env_default=False)


def _normalize_informed(values: list[str] | None, *, allow_env_default: bool = True) -> list[str]:
    tokens = _split_informed_values(values)
    if not tokens:
        return _default_informed_targets() if allow_env_default else []

    explicit_empty = False
    out: list[str] = []
    for token in tokens:
        lowered = token.lower()
        if lowered in EXPLICIT_EMPTY_INFORMED_MARKERS:
            explicit_empty = True
            continue
        if lowered in SESSION_INFORMED_MARKERS:
            inferred = _parse_telegram_informed_from_session_key(_current_session_key())
            if inferred:
                out.append(inferred)
            continue
        out.append(token)

    if explicit_empty:
        return []
    return _dedupe(out)


def delegate(
    title: str,
    task: str,
    assignee: str | None = None,
    priority: str = "medium",
    reviewer: str | None = None,
    consulted: str | None = None,
    informed: list[str] | None = None,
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
        "informed": _normalize_informed(informed),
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
        "informed": new_task["informed"],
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
    ap.add_argument(
        "--informed",
        action="append",
        default=None,
        help=(
            "Optional notification target(s) to inform on review/blocked/done. "
            "Repeat or use comma-separated values. "
            "Examples: telegram:1129753305, telegram:ceo:-1003747485194, session. "
            "Use none for explicit fire-and-forget."
        ),
    )
    args = ap.parse_args()

    result = delegate(
        title=args.title,
        task=args.task,
        assignee=args.assignee,
        priority=args.priority,
        reviewer=args.reviewer,
        consulted=args.consulted,
        informed=args.informed,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
