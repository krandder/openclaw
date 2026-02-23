#!/usr/bin/env python3
# Summarize why pending tasks are non-runnable (deps/splits/paused).

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path("/home/ubuntu/.openclaw/workspace")
TASKS_JSON = ROOT / ".taskmaster" / "tasks" / "tasks.json"


def _load_tasks() -> list[dict[str, Any]]:
    try:
        data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    except Exception:
        return []
    tasks = (data.get("master") or {}).get("tasks") or []
    return [t for t in tasks if isinstance(t, dict)]


def _normalize_deps(task: dict[str, Any]) -> list[int]:
    deps = task.get("dependsOn")
    if deps is None:
        deps = task.get("dependencies")
    if not isinstance(deps, list):
        return []
    out: list[int] = []
    for d in deps:
        try:
            out.append(int(d))
        except Exception:
            continue
    return out


def _normalize_split(task: dict[str, Any]) -> list[int]:
    ids = task.get("splitTaskIds")
    if not isinstance(ids, list):
        return []
    out: list[int] = []
    for x in ids:
        try:
            v = int(x)
        except Exception:
            continue
        if v > 0:
            out.append(v)
    return out


def _is_paused(task: dict[str, Any]) -> bool:
    details = str(task.get("details") or task.get("description") or "").strip().lower()
    return details.startswith("paused:") or " paused:" in details


def _dep_done(dep_id: int, by_id: dict[int, dict[str, Any]]) -> bool:
    return (by_id.get(dep_id, {}).get("status") or "").lower() == "done"


def _has_unfinished_split(task: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> bool:
    for cid in _normalize_split(task):
        if (by_id.get(cid, {}).get("status") or "").lower() != "done":
            return True
    return False


def _task_title(task: dict[str, Any]) -> str:
    title = str(task.get("title") or "").strip()
    if title:
        return title
    details = str(task.get("details") or task.get("description") or "").strip()
    return details[:120]


def main() -> int:
    ap = argparse.ArgumentParser(description="Explain pending task dependency blockers.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=12)
    args = ap.parse_args()

    tasks = _load_tasks()
    by_id = {int(t.get("id")): t for t in tasks if isinstance(t.get("id"), int)}

    pending = [t for t in tasks if str(t.get("status") or "") == "pending"]
    reasons = Counter()
    runnable: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    dep_blocked: list[dict[str, Any]] = []

    dep_counts: Counter[int] = Counter()
    dep_status_counts: Counter[str] = Counter()

    for t in pending:
        tid = int(t.get("id")) if isinstance(t.get("id"), int) else None
        unmet_deps = [d for d in _normalize_deps(t) if not _dep_done(d, by_id)]
        paused = _is_paused(t)
        split_blocked = _has_unfinished_split(t, by_id)
        if unmet_deps:
            reasons["deps"] += 1
            dep_blocked.append({
                "id": tid,
                "title": _task_title(t),
                "unmetDeps": unmet_deps,
            })
            for dep in unmet_deps:
                dep_counts[dep] += 1
                dep_status_counts[str(by_id.get(dep, {}).get("status") or "unknown").lower()] += 1
        if paused:
            reasons["paused"] += 1
        if split_blocked:
            reasons["split"] += 1

        if not (unmet_deps or paused or split_blocked):
            runnable.append(t)
        else:
            blocked.append(t)

    top_deps = []
    for dep_id, count in dep_counts.most_common(args.limit):
        dep_task = by_id.get(dep_id, {})
        top_deps.append({
            "depId": dep_id,
            "status": str(dep_task.get("status") or "unknown"),
            "blockedCount": count,
            "title": _task_title(dep_task)[:120],
        })

    payload = {
        "pendingTotal": len(pending),
        "runnablePending": len(runnable),
        "blockedPending": len(blocked),
        "excludeReasons": dict(reasons),
        "depStatusCounts": dict(dep_status_counts),
        "topDeps": top_deps,
        "sampleDepBlocked": dep_blocked[: args.limit],
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
        return 0

    print(f"pending_total={payload['pendingTotal']} runnable={payload['runnablePending']} blocked={payload['blockedPending']}")
    print("exclude_reasons:", payload["excludeReasons"])
    print("dep_status_counts:", payload["depStatusCounts"])
    if top_deps:
        print("top_deps:")
        for item in top_deps:
            print(f"- T{item['depId']} status={item['status']} blocks={item['blockedCount']} title={item['title']}")
    if dep_blocked:
        print("sample_dep_blocked:")
        for item in dep_blocked[: args.limit]:
            print(f"- T{item['id']} unmet={item['unmetDeps']} title={item['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
