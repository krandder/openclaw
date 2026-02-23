#!/usr/bin/env python3
"""Backfill missing split tasks for legacy stuck timebox tasks.

Scans Taskmaster tasks and creates split A/B tasks for any parent task that:
- status == stuck
- stuckReason starts with timebox_exceeded_
- has no existing children with splitFromTaskId == parent id

Idempotent: never creates duplicates when split children already exist.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path
from typing import Any

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
APPEND = WORKSPACE / "scripts" / "task_log_append.py"


def _utc_now_ms() -> int:
    return int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _append_split_log(task_id: int, split_ids: list[int]) -> None:
    if not APPEND.exists():
        return
    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(task_id),
            "--action",
            "timebox_split_backfill",
            "--evidence",
            f"Backfill created missing split tasks for legacy timebox-stuck parent: {', '.join('T'+str(x) for x in split_ids)}",
            "--status",
            "stuck",
            "--blocker",
            "timebox_40m",
            "--next",
            f"Continue execution on backfilled split tasks {', '.join('T'+str(x) for x in split_ids)}.",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _create_split(tasks: list[dict[str, Any]], parent: dict[str, Any], now_ms: int) -> list[int]:
    pid = int(parent["id"])
    existing = [
        int(t["id"])
        for t in tasks
        if isinstance(t.get("id"), int) and t.get("splitFromTaskId") == pid
    ]
    if existing:
        parent.setdefault("splitTaskIds", sorted(existing))
        parent.setdefault("splitGeneratedAtMs", now_ms)
        return sorted(existing)

    max_id = max((int(t["id"]) for t in tasks if isinstance(t.get("id"), int)), default=0)
    title = (parent.get("title") or f"T{pid}").strip()
    prio = (parent.get("priority") or "medium").lower()

    t1 = {
        "id": max_id + 1,
        "priority": prio,
        "status": "pending",
        "title": f"{title} — split A: isolate minimal reproducible unit",
        "description": f"Auto-created by backfill from T{pid} (legacy timebox-stuck without split children).",
        "details": f"Parent task T{pid} had no split children. Produce smallest verifiable unit with deterministic evidence.",
        "splitFromTaskId": pid,
        "createdAtMs": now_ms,
        "updatedAtMs": now_ms,
    }
    t2 = {
        "id": max_id + 2,
        "priority": prio,
        "status": "pending",
        "title": f"{title} — split B: integrate + verify acceptance",
        "description": f"Auto-created by backfill from T{pid}; integrate split A and verify parent acceptance.",
        "details": f"Depends on split A task T{max_id + 1}.",
        "splitFromTaskId": pid,
        "dependsOn": [max_id + 1],
        "createdAtMs": now_ms,
        "updatedAtMs": now_ms,
    }
    tasks.extend([t1, t2])
    parent["splitTaskIds"] = [t1["id"], t2["id"]]
    parent["splitGeneratedAtMs"] = now_ms
    parent["updatedAtMs"] = now_ms
    return [t1["id"], t2["id"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only-task-ids", default="", help="comma-separated parent task ids")
    args = ap.parse_args()

    obj = _load(TASKS_JSON)
    tasks = obj.get("master", {}).get("tasks", [])
    now_ms = _utc_now_ms()

    only: set[int] = set()
    if args.only_task_ids.strip():
        only = {int(x.strip()) for x in args.only_task_ids.split(",") if x.strip().isdigit()}

    created: list[tuple[int, list[int]]] = []
    for t in tasks:
        if (t.get("status") or "").lower() != "stuck":
            continue
        reason = str(t.get("stuckReason") or "")
        if not reason.startswith("timebox_exceeded_"):
            continue
        tid = int(t.get("id"))
        if only and tid not in only:
            continue
        existing = [c for c in tasks if c.get("splitFromTaskId") == tid]
        if existing:
            continue
        split_ids = _create_split(tasks, t, now_ms)
        if split_ids:
            created.append((tid, split_ids))

    if args.dry_run:
        if not created:
            print("NO_REPLY")
        else:
            for pid, kids in created:
                print(f"T{pid} -> would create {', '.join('T'+str(k) for k in kids)}")
        return 0

    if created:
        _save(TASKS_JSON, obj)
        for pid, kids in created:
            _append_split_log(pid, kids)
            print(f"T{pid} -> created {', '.join('T'+str(k) for k in kids)}")
        return 0

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
