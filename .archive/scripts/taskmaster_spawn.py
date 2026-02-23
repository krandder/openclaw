#!/usr/bin/env python3
"""Deterministic Taskmaster spawn wrapper.

Purpose:
- Enforce parent-driven fanout contract.
- Create/validate child Taskmaster tasks for split lanes.
- Persist deterministic task/session mapping evidence even when subagents are disabled.

This script does NOT call sessions_spawn; it prepares deterministic Taskmaster
state so the caller can spawn with explicit child lane mapping.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path("/home/ubuntu/.openclaw/workspace")
TASKS_JSON = ROOT / ".taskmaster" / "tasks" / "tasks.json"
AGENT_MAP_UPDATE = ROOT / "scripts" / "agent_map_update.py"
AGENT_MAP = ROOT / "data" / "task-dashboard" / "agent_map.json"
RUNMAP = ROOT / "data" / "lane-runtime" / "run_task_map.jsonl"
TASK_LOG_APPEND = ROOT / "scripts" / "task_log_append.py"


def now_ms() -> int:
    return int(time.time() * 1000)


def _truthy_env(name: str, default: str = "1") -> bool:
    raw = os.getenv(name, default)
    return str(raw or "").strip().lower() in {"1", "true", "yes", "on"}


def load_tasks(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    tasks = data.get("master", {}).get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("Invalid tasks.json: expected master.tasks list")
    return data, tasks


def next_task_id(tasks: list[dict[str, Any]]) -> int:
    max_id = 0
    for t in tasks:
        tid = t.get("id")
        if isinstance(tid, int) and tid > max_id:
            max_id = tid
    return max_id + 1


def parse_child_specs(raw_specs: list[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for idx, raw in enumerate(raw_specs, start=1):
        if "::" in raw:
            title, description = raw.split("::", 1)
            title = title.strip()
            description = description.strip()
        else:
            title = raw.strip()
            description = ""
        if not title:
            raise ValueError(f"Invalid --child spec #{idx}: missing title")
        if not description:
            description = f"Execution lane {idx}: complete '{title}' with deterministic evidence."
        out.append((title, description))
    if not out:
        raise ValueError("At least one --child is required")
    return out


def run_agent_map_update(
    task_id: int,
    session_key: str,
    label: str,
    agent_id: str,
    sub_task_id: int | None,
    session_file: str | None = None,
) -> None:
    if not AGENT_MAP_UPDATE.exists():
        return
    cmd = [
        "python3",
        str(AGENT_MAP_UPDATE),
        "--task-id",
        str(task_id),
        "--session-key",
        session_key,
        "--label",
        label,
        "--agent-id",
        agent_id,
    ]
    if sub_task_id is not None:
        cmd.extend(["--sub-task-id", str(sub_task_id)])
    if session_file:
        cmd.extend(["--session-file", str(session_file)])
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def append_runmap(event: dict[str, Any]) -> None:
    RUNMAP.parent.mkdir(parents=True, exist_ok=True)
    with RUNMAP.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def append_task_log(*, task_id: int, run_id: str, created: list[int], reused: bool, mapped_count: int) -> None:
    if not TASK_LOG_APPEND.exists():
        return
    evidence = (
        f"taskmaster_spawn prepared child lanes for T{task_id}; "
        f"splitTaskIds={created}; mode={'reused' if reused else 'created'}; "
        f"mappedCount={mapped_count}."
    )
    cmd = [
        "python3",
        str(TASK_LOG_APPEND),
        "--task-id",
        str(task_id),
        "--action",
        "taskmaster_spawn_prepared",
        "--status",
        "in-progress",
        "--run-id",
        run_id,
        "--lane-path",
        f"T{task_id}",
        "--reason-code",
        "taskmaster_spawn",
        "--evidence",
        evidence,
        "--next",
        "Spawn/route child sessions and finalize parent acceptance.",
    ]
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def load_parent_session_hint(parent_id: int) -> dict[str, str] | None:
    try:
        data = json.loads(AGENT_MAP.read_text(encoding="utf-8")) if AGENT_MAP.exists() else {}
    except Exception:
        data = {}
    if not isinstance(data, dict):
        return None
    ent = data.get(str(parent_id))
    if not isinstance(ent, dict):
        return None

    sk = str(ent.get("sessionKey") or "").strip()
    if not sk:
        return None

    sf = str(ent.get("sessionFile") or "").strip()
    aid = str(ent.get("agentId") or "orchestrator").strip() or "orchestrator"
    return {"sessionKey": sk, "sessionFile": sf, "agentId": aid}


def main() -> int:
    ap = argparse.ArgumentParser(description="Prepare deterministic child-task lanes for fanout")
    ap.add_argument("--tasks", default=str(TASKS_JSON))
    ap.add_argument("--parent-id", type=int, required=True)
    ap.add_argument("--child", action="append", default=[], help="Format: 'Title::Description'")
    ap.add_argument("--priority", choices=["high", "medium", "low"], help="Optional child priority override")
    ap.add_argument("--dry-run", action="store_true")

    # Optional mapping updates (one per child by index order)
    ap.add_argument("--session-key", action="append", default=[])
    ap.add_argument("--session-label", action="append", default=[])
    ap.add_argument("--agent-id", action="append", default=[])
    ap.add_argument("--session-file", action="append", default=[])

    ns = ap.parse_args()

    path = Path(ns.tasks)
    data, tasks = load_tasks(path)
    by_id = {int(t["id"]): t for t in tasks if isinstance(t.get("id"), int)}

    parent = by_id.get(ns.parent_id)
    if parent is None:
        raise ValueError(f"Parent task {ns.parent_id} not found")

    specs = parse_child_specs(ns.child)
    ts = now_ms()
    run_id = f"taskmaster-spawn-{ns.parent_id}-{ts}"

    existing_split = [x for x in (parent.get("splitTaskIds") or []) if isinstance(x, int)]
    created: list[int] = []
    reused = False

    if existing_split:
        if len(existing_split) != len(specs):
            raise ValueError(
                "Existing splitTaskIds count does not match --child count; "
                "pass exactly one --child per existing split lane"
            )
        created = existing_split
        reused = True
    else:
        nid = next_task_id(tasks)
        parent_deps = [d for d in (parent.get("dependsOn") or []) if isinstance(d, int)]
        for idx, (title, desc) in enumerate(specs, start=1):
            tid = nid
            nid += 1
            child = {
                "id": tid,
                "priority": ns.priority or parent.get("priority") or "medium",
                "status": "pending",
                "title": f"T{tid} — {title}",
                "description": desc,
                "details": f"Spawn wrapper lane {idx}/{len(specs)} from parent T{ns.parent_id}.",
                "dependsOn": parent_deps,
                "subtasks": [],
                "createdAtMs": ts,
                "updatedAtMs": ts,
                "splitFromTaskId": ns.parent_id,
                "parentTaskId": ns.parent_id,
            }
            tasks.append(child)
            created.append(tid)

        parent["splitTaskIds"] = created
        parent["dependsOn"] = sorted({*parent_deps, *created})
        parent["updatedAtMs"] = ts

    # Deterministic mapping updates for dashboard visibility.
    session_keys = ns.session_key or []
    session_labels = ns.session_label or []
    agent_ids = ns.agent_id or []
    session_files = ns.session_file or []
    mapped: list[dict[str, Any]] = []

    if session_keys:
        if len(session_keys) > len(created):
            raise ValueError("Too many --session-key values: expected at most one per child lane")
        for i, session_key in enumerate(session_keys):
            task_for_mapping = created[i]
            label = session_labels[i] if i < len(session_labels) else f"T{task_for_mapping} lane"
            agent_id = agent_ids[i] if i < len(agent_ids) else "subagent"
            session_file = session_files[i] if i < len(session_files) else ""
            payload = {
                "taskId": int(task_for_mapping),
                "sessionKey": session_key,
                "sessionFile": session_file,
                "label": label,
                "agentId": agent_id,
                "mappingMode": "explicit",
            }
            mapped.append(payload)
            if not ns.dry_run:
                run_agent_map_update(
                    task_for_mapping,
                    session_key,
                    label,
                    agent_id,
                    task_for_mapping,
                    session_file=session_file,
                )
    elif _truthy_env("TASKMASTER_SPAWN_INHERIT_PARENT_SESSION", "1"):
        hint = load_parent_session_hint(int(ns.parent_id))
        if hint:
            parent_session_key = hint.get("sessionKey", "")
            parent_session_file = hint.get("sessionFile", "")
            parent_agent = hint.get("agentId", "orchestrator")
            for task_for_mapping in created:
                label = f"T{task_for_mapping} via parent T{int(ns.parent_id)}"
                payload = {
                    "taskId": int(task_for_mapping),
                    "sessionKey": parent_session_key,
                    "sessionFile": parent_session_file,
                    "label": label,
                    "agentId": parent_agent,
                    "mappingMode": "inherited_parent_session",
                }
                mapped.append(payload)
                if not ns.dry_run:
                    run_agent_map_update(
                        task_for_mapping,
                        parent_session_key,
                        label,
                        parent_agent,
                        task_for_mapping,
                        session_file=parent_session_file,
                    )

    event = {
        "tsMs": ts,
        "runId": run_id,
        "taskId": int(ns.parent_id),
        "lanePath": f"T{int(ns.parent_id)}",
        "state": "taskmaster_spawn_prepared",
        "source": "taskmaster_spawn",
        "splitTaskIds": created,
        "createdCount": len(created),
        "reusedExistingSplit": reused,
        "mappedCount": len(mapped),
        "mapped": mapped,
        "dryRun": bool(ns.dry_run),
    }

    if not ns.dry_run:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        append_runmap(event)
        append_task_log(task_id=int(ns.parent_id), run_id=run_id, created=created, reused=reused, mapped_count=len(mapped))

    print(
        json.dumps(
            {
                "status": "ok",
                "parentId": ns.parent_id,
                "splitTaskIds": created,
                "createdCount": len(created),
                "reusedExistingSplit": reused,
                "mappedCount": len(mapped),
                "runId": run_id,
                "dryRun": ns.dry_run,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
