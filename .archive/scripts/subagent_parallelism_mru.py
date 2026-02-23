#!/usr/bin/env python3
"""Deterministic planner for sub-agent parallelism with explicit subgoals.

Policy:
- Multi-subagent fanout is allowed only when explicit split subgoals exist in
  Taskmaster (`splitTaskIds`).
- Each spawned sub-agent must be assigned to a distinct split sub-task id.
- Read-only and no-shell constraints remain mandatory.
- Multi-parent lane scheduling is allowed only for parents with explicit
  splitTaskIds, one lane per parent, deterministic ordering.

Usage:
  python3 scripts/subagent_parallelism_mru.py \
    --task-id 274 --safe-mode false --read-only true --expected-minutes 8 \
    --split-task-ids 315 316 --requested-agents coder researcher

  python3 scripts/subagent_parallelism_mru.py \
    --schedule-json /path/to/tasks.json --claimed-lanes-json '{"274":[315]}'
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


MAX_SUBAGENTS = 2
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class PlanInput:
    task_id: int
    safe_mode: bool
    read_only_step: bool
    expected_minutes: int
    requested_agents: list[str]
    split_task_ids: list[int]


def normalize_agents(agents: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for a in agents:
        key = a.strip().lower()
        if not key:
            continue
        if key not in {"coder", "researcher", "ops"}:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def normalize_split_ids(ids: list[int]) -> list[int]:
    out: list[int] = []
    seen: set[int] = set()
    for x in ids:
        try:
            v = int(x)
        except Exception:
            continue
        if v <= 0 or v in seen:
            continue
        seen.add(v)
        out.append(v)
    return out


def normalize_deps(task: dict[str, Any]) -> list[int]:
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


def dep_done(task: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> bool:
    for dep in normalize_deps(task):
        if by_id.get(dep, {}).get("status") != "done":
            return False
    return True


def build_plan(inp: PlanInput) -> dict:
    reasons: list[str] = []

    if inp.safe_mode:
        reasons.append("safe_mode=true")
    if not inp.read_only_step:
        reasons.append("read_only_step=false")
    if inp.expected_minutes <= 2:
        reasons.append("expected_minutes<=2")

    split_ids = normalize_split_ids(inp.split_task_ids)
    if not split_ids:
        reasons.append("no_explicit_split_subgoals")

    agents = normalize_agents(inp.requested_agents)
    if not agents:
        agents = ["coder"]

    # Fanout lanes are bounded by available split subgoals and host caps.
    max_spawn = min(MAX_SUBAGENTS, len(agents), len(split_ids))
    eligible = len(reasons) == 0 and max_spawn > 0

    spawn = []
    if eligible:
        for idx in range(max_spawn):
            agent = agents[idx]
            sub_task_id = split_ids[idx]
            spawn.append(
                {
                    "agent": agent,
                    "label": f"T{sub_task_id} {agent}",
                    "taskId": inp.task_id,
                    "subTaskId": sub_task_id,
                    "constraints": [
                        "read-only",
                        "no exec/shell",
                        "no file writes",
                        "no OpenClaw control tools",
                        "no external messaging",
                    ],
                    "deliverable": "5-10 line summary; unified diff text if code; explicit next steps",
                    "timeBudgetMinutes": 15,
                }
            )

    return {
        "taskId": inp.task_id,
        "explicitSubgoalsRequired": True,
        "splitTaskIds": split_ids,
        "eligible": eligible,
        "reasons": reasons,
        "maxConcurrent": MAX_SUBAGENTS,
        "spawnCount": len(spawn),
        "spawn": spawn,
    }


def build_multi_parent_schedule(
    tasks: list[dict[str, Any]],
    claimed_lanes: dict[int, set[int]] | None = None,
    max_parents: int = MAX_SUBAGENTS,
) -> dict[str, Any]:
    """Select up to N runnable parent tasks with explicit split lanes.

    Deterministic ordering:
    - priority (high > medium > low)
    - task id asc
    - selected lane = smallest unclaimed splitTaskId
    """

    claimed_lanes = claimed_lanes or {}
    by_id = {int(t.get("id")): t for t in tasks if isinstance(t.get("id"), int)}

    candidates: list[dict[str, Any]] = []
    for task in tasks:
        task_id = task.get("id")
        if not isinstance(task_id, int):
            continue
        if task.get("status") not in {"pending", "in-progress"}:
            continue
        if not dep_done(task, by_id):
            continue
        split_ids = normalize_split_ids(task.get("splitTaskIds") or [])
        if not split_ids:
            continue

        used = claimed_lanes.get(task_id, set())
        lane = next((sid for sid in split_ids if sid not in used), None)
        if lane is None:
            continue

        candidates.append(
            {
                "taskId": task_id,
                "priority": str(task.get("priority", "low")).lower(),
                "status": task.get("status"),
                "laneSubTaskId": lane,
                "splitTaskIds": split_ids,
                "title": task.get("title", ""),
            }
        )

    ordered = sorted(candidates, key=lambda c: (PRIORITY_RANK.get(c["priority"], 9), c["taskId"]))
    selected = ordered[: max(0, int(max_parents))]

    return {
        "maxConcurrent": MAX_SUBAGENTS,
        "requestedParents": max(0, int(max_parents)),
        "selectedCount": len(selected),
        "selected": selected,
        "skippedUnsplit": [
            int(t.get("id"))
            for t in tasks
            if isinstance(t.get("id"), int)
            and t.get("status") in {"pending", "in-progress"}
            and dep_done(t, by_id)
            and not normalize_split_ids(t.get("splitTaskIds") or [])
        ],
    }


def parse_claimed_lanes(raw: str | None) -> dict[int, set[int]]:
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    out: dict[int, set[int]] = {}
    for k, v in data.items():
        try:
            task_id = int(k)
        except Exception:
            continue
        if not isinstance(v, list):
            continue
        lanes = set(normalize_split_ids(v))
        out[task_id] = lanes
    return out


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Deterministic sub-agent parallelism MRU planner")
    ap.add_argument("--task-id", type=int)
    ap.add_argument("--safe-mode", choices=["true", "false"])
    ap.add_argument("--read-only", choices=["true", "false"])
    ap.add_argument("--expected-minutes", type=int)
    ap.add_argument("--requested-agents", nargs="*", default=["coder", "researcher"])
    ap.add_argument("--split-task-ids", nargs="*", type=int, default=[])

    ap.add_argument("--schedule-json", help="Path to tasks.json for multi-parent scheduling")
    ap.add_argument("--claimed-lanes-json", help='JSON map: {"<taskId>":[<subTaskId>,...]}')
    ap.add_argument("--max-parents", type=int, default=MAX_SUBAGENTS)
    return ap.parse_args()


def main() -> int:
    ns = parse_args()

    if ns.schedule_json:
        data = json.loads(Path(ns.schedule_json).read_text())
        tasks = (data.get("master") or {}).get("tasks") or []
        if not isinstance(tasks, list):
            tasks = []
        claimed = parse_claimed_lanes(ns.claimed_lanes_json)
        print(json.dumps(build_multi_parent_schedule(tasks, claimed_lanes=claimed, max_parents=ns.max_parents), ensure_ascii=False))
        return 0

    required = [ns.task_id, ns.safe_mode, ns.read_only, ns.expected_minutes]
    if any(v is None for v in required):
        raise SystemExit("Missing required args for single-task mode: --task-id --safe-mode --read-only --expected-minutes")

    inp = PlanInput(
        task_id=ns.task_id,
        safe_mode=(ns.safe_mode == "true"),
        read_only_step=(ns.read_only == "true"),
        expected_minutes=ns.expected_minutes,
        requested_agents=list(ns.requested_agents),
        split_task_ids=list(ns.split_task_ids or []),
    )
    print(json.dumps(build_plan(inp), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
