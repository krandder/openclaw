#!/usr/bin/env python3
"""Deterministic split-task planner for Taskmaster.

Creates explicit child tasks for a parent before multi-agent fanout.
Idempotent by default: if parent already has splitTaskIds and those ids exist,
no new child tasks are created.
"""

from __future__ import annotations

import argparse
import copy
import json
import time
from pathlib import Path
from typing import Any


def now_ms() -> int:
    return int(time.time() * 1000)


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


def get_dep_list(task: dict[str, Any]) -> list[int]:
    deps = task.get("dependsOn")
    if isinstance(deps, list):
        return [int(x) for x in deps if isinstance(x, int)]
    deps = task.get("dependencies")
    if isinstance(deps, list):
        return [int(x) for x in deps if isinstance(x, int)]
    return []


def set_dep_list(task: dict[str, Any], deps: list[int]) -> None:
    task["dependencies"] = deps


def parse_split_specs(raw_specs: list[str]) -> list[tuple[str, str]]:
    specs: list[tuple[str, str]] = []
    for idx, raw in enumerate(raw_specs, start=1):
        if "::" in raw:
            title, acceptance = raw.split("::", 1)
            title = title.strip()
            acceptance = acceptance.strip()
        else:
            title = raw.strip()
            acceptance = ""
        if not title:
            raise ValueError(f"Invalid split spec #{idx}: missing title")
        if not acceptance:
            acceptance = f"Acceptance criteria: complete subgoal '{title}' with verifiable evidence."
        specs.append((title, acceptance))
    if not specs:
        raise ValueError("At least one --split is required")
    return specs


def existing_split_ids(parent: dict[str, Any]) -> list[int]:
    ids = parent.get("splitTaskIds")
    if not isinstance(ids, list):
        return []
    out: list[int] = []
    for x in ids:
        if isinstance(x, int):
            out.append(x)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Create explicit split subtasks for a parent task")
    ap.add_argument("--tasks", default="/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json")
    ap.add_argument("--parent-id", type=int, required=True)
    ap.add_argument("--split", action="append", default=[], help="Format: 'Title::Acceptance criteria'")
    ap.add_argument("--priority", choices=["high", "medium", "low"], help="Override child priority")
    ap.add_argument("--dry-run", action="store_true")
    ns = ap.parse_args()

    path = Path(ns.tasks)
    data, tasks = load_tasks(path)
    by_id = {int(t["id"]): t for t in tasks if isinstance(t.get("id"), int)}
    parent = by_id.get(ns.parent_id)
    if parent is None:
        raise ValueError(f"Parent task {ns.parent_id} not found")

    split_ids = existing_split_ids(parent)
    if split_ids and all(i in by_id for i in split_ids):
        print(json.dumps({"status": "noop", "reason": "split_exists", "parentId": ns.parent_id, "splitTaskIds": split_ids}))
        return 0

    specs = parse_split_specs(ns.split)
    created_ids: list[int] = []
    next_id = next_task_id(tasks)
    ts = now_ms()

    for idx, (title, acceptance) in enumerate(specs, start=1):
        child_id = next_id
        next_id += 1
        child = {
            "id": child_id,
            "priority": ns.priority or parent.get("priority") or "medium",
            "status": "pending",
            "title": f"T{child_id} — {title}",
            "description": acceptance,
            "details": f"Auto-split from parent T{ns.parent_id}. Lane {idx}/{len(specs)}.",
            "dependencies": get_dep_list(parent),
            "subtasks": [],
            "createdAtMs": ts,
            "updatedAtMs": ts,
        }
        tasks.append(child)
        created_ids.append(child_id)

    parent["splitTaskIds"] = created_ids
    parent["updatedAtMs"] = ts

    if not ns.dry_run:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "parentId": ns.parent_id,
                "created": created_ids,
                "count": len(created_ids),
                "dryRun": ns.dry_run,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
