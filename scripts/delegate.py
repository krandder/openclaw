#!/usr/bin/env python3
"""CLI equivalent of the MCP `delegate` tool.

Creates a tracked task via the taskcore HTTP API (POST /tasks).
Works via exec for agents without MCP support.

Usage:
    python3 delegate.py --title "Review T500" --task "Review the changes..." \
        --assignee coder --reviewer overseer

    python3 delegate.py --title "Research pricing" --task "..." \
        --assignee analyst --priority high --consulted hermes

    python3 delegate.py --title "Depends on T100" --task "..." \
        --assignee coder --depends-on 100
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
REGISTRY_JSON = WORKSPACE / "agents" / "registry.json"
TASKCORE_PORT = int(os.getenv("ORCHESTRATOR_PORT", "18800"))
TASKCORE_BASE = f"http://127.0.0.1:{TASKCORE_PORT}"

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


def _taskcore_post(path: str, body: dict) -> dict:
    """POST JSON to taskcore HTTP API and return parsed response."""
    url = f"{TASKCORE_BASE}{path}"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(err_body)
            msg = err_json.get("message", err_body)
        except json.JSONDecodeError:
            msg = err_body
        raise SystemExit(f"Taskcore API error ({exc.code}): {msg}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach taskcore daemon at {url}: {exc.reason}") from exc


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
    depends_on: list[str] | None = None,
) -> dict:
    body: dict = {
        "title": title,
        "description": task,
        "assignee": assignee,
        "reviewer": reviewer,
        "consulted": consulted,
        "priority": priority,
        "informed": _normalize_informed(informed),
    }

    if depends_on:
        body["dependsOn"] = depends_on

    result = _taskcore_post("/tasks", body)

    task_id = result.get("taskId", "?")
    msg = result.get("message", f"Task T{task_id} created: {title}")

    return {
        "taskId": task_id,
        "status": "created",
        "assignee": result.get("assignee", assignee),
        "priority": result.get("priority", priority),
        "dependsOn": result.get("dependsOn"),
        "condition": result.get("condition", "ready"),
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
    ap.add_argument(
        "--depends-on",
        action="append",
        default=None,
        help=(
            "Task ID(s) that this task depends on. "
            "The new task will start in 'waiting' condition until dependencies complete. "
            "Repeat for multiple deps: --depends-on 100 --depends-on 101"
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
        depends_on=args.depends_on,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
