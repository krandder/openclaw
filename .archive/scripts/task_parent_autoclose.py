#!/usr/bin/env python3
"""Reconcile split parents deterministically.

Policy:
- Parent candidates are tasks that have one or more children via splitFromTaskId.
- If all child tasks are status=done and parent is not done, mark parent done.
- If any child is not done and parent is in-progress, yield parent back to pending
  so it does not monopolize a worker lane while waiting on children.
- Idempotent and deterministic.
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
LEASES = WORKSPACE / "data" / "lane-runtime" / "leases.json"


def _now_ms_iso() -> tuple[int, str]:
    now = dt.datetime.now(dt.timezone.utc)
    ms = int(now.timestamp() * 1000)
    iso = now.isoformat().replace("+00:00", "Z")
    return ms, iso


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _append_done_log(parent_id: int, child_ids: list[int], run_id: str | None = None) -> None:
    if not APPEND.exists():
        return
    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(parent_id),
            "--action",
            "auto_parent_done",
            "--evidence",
            f"All split children done ({', '.join('T'+str(x) for x in child_ids)}); auto-promoted parent to done.",
            "--status",
            "done",
            "--blocker",
            "none",
            "--next",
            "Proceed to next runnable task.",
            "--run-id",
            str(run_id or f"autoclose-{parent_id}"),
            "--lane-path",
            f"T{parent_id}",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _append_waiting_log(parent_id: int, pending_children: list[int], run_id: str | None = None) -> None:
    if not APPEND.exists():
        return
    subprocess.run(
        [
            "python3",
            str(APPEND),
            "--task-id",
            str(parent_id),
            "--action",
            "parent_waiting_children",
            "--evidence",
            f"Parent yielded to pending because split children are unfinished ({', '.join('T'+str(x) for x in pending_children)}).",
            "--status",
            "pending",
            "--next",
            "Continue child split lanes; re-select parent after children are done.",
            "--run-id",
            str(run_id or f"parent-wait-{parent_id}"),
            "--lane-path",
            f"T{parent_id}",
            "--reason-code",
            "waiting_on_split_children",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def _release_lane(parent_id: int) -> None:
    try:
        obj = _load(LEASES)
    except Exception:
        return
    items = obj.get("items") if isinstance(obj, dict) else None
    if not isinstance(items, list):
        return

    now_ms, _ = _now_ms_iso()
    needle = f"T{parent_id}"
    changed = False
    for it in items:
        if not isinstance(it, dict):
            continue
        lp = str(it.get("lanePath") or "")
        if lp != needle and not lp.startswith(needle + "/"):
            continue
        if str(it.get("status") or "") != "active":
            continue
        it["status"] = "released"
        it["releasedAtMs"] = now_ms
        it["expiresAtMs"] = now_ms
        changed = True

    if changed:
        LEASES.parent.mkdir(parents=True, exist_ok=True)
        LEASES.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    obj = _load(TASKS_JSON)
    tasks = obj.get("master", {}).get("tasks", [])
    if not isinstance(tasks, list):
        print("NO_REPLY")
        return 0

    by_id = {int(t["id"]): t for t in tasks if isinstance(t.get("id"), int)}
    children_by_parent: dict[int, list[int]] = {}
    for t in tasks:
        p = t.get("splitFromTaskId")
        if isinstance(p, int) and isinstance(t.get("id"), int):
            children_by_parent.setdefault(p, []).append(int(t["id"]))

    now_ms, now_iso = _now_ms_iso()
    done_changes: list[tuple[int, list[int]]] = []
    yielded_changes: list[tuple[int, list[int]]] = []

    for parent_id, child_ids in sorted(children_by_parent.items()):
        parent = by_id.get(parent_id)
        if not parent or not child_ids:
            continue

        child_ids_sorted = sorted(child_ids)
        unfinished = [
            cid
            for cid in child_ids_sorted
            if (by_id.get(cid, {}).get("status") or "").lower() != "done"
        ]

        # Auto-close when all children are done.
        if not unfinished:
            if (parent.get("status") or "").lower() == "done":
                continue
            done_changes.append((parent_id, child_ids_sorted))
            if args.dry_run:
                continue
            parent["status"] = "done"
            parent["updatedAtMs"] = now_ms
            parent["updatedAt"] = now_iso
            parent["completedAtMs"] = now_ms
            parent["completedAt"] = now_iso
            parent["blocker"] = None
            parent["blockerDetails"] = None
            parent["stuckReason"] = None
            parent["stuckAtMs"] = None
            _release_lane(parent_id)
            continue

        # Yield parent back to pending while children are unfinished.
        if (parent.get("status") or "").lower() == "in-progress":
            yielded_changes.append((parent_id, unfinished))
            if args.dry_run:
                continue
            parent["status"] = "pending"
            parent["updatedAtMs"] = now_ms
            parent["updatedAt"] = now_iso
            parent["blocker"] = None
            parent["blockerDetails"] = None
            parent["stuckReason"] = None
            parent["stuckAtMs"] = None
            _release_lane(parent_id)

    if (done_changes or yielded_changes) and not args.dry_run:
        _save(TASKS_JSON, obj)
        for pid, kids in done_changes:
            _append_done_log(pid, kids, run_id=f"autoclose-{pid}-{now_ms}")
        for pid, kids in yielded_changes:
            _append_waiting_log(pid, kids, run_id=f"parent-wait-{pid}-{now_ms}")

    if done_changes or yielded_changes:
        for pid, kids in done_changes:
            print(f"T{pid} -> done via children {', '.join('T'+str(x) for x in kids)}")
        for pid, kids in yielded_changes:
            print(f"T{pid} -> pending waiting on {', '.join('T'+str(x) for x in kids)}")
    else:
        if not args.quiet:
            print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
