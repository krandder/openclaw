#!/usr/bin/env python3
"""Deterministic task picker with idempotency/no-spin guard.

Wraps the existing task_picker policy and filters immediate reselection loops.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import deque
from pathlib import Path
from typing import Any

import task_picker as tp
from subagent_parallelism_mru import PlanInput, build_multi_parent_schedule, build_plan

TASKS_JSON = Path("/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json")
RUN_MAP_JSONL = Path("/home/ubuntu/.openclaw/workspace/data/lane-runtime/run_task_map.jsonl")
REPLAY_JSON = Path("/home/ubuntu/.openclaw/workspace/data/lane-runtime/replay_keys.json")


def _load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _recent_selected_streak(max_lines: int = 600) -> tuple[int | None, int, int | None]:
    if not RUN_MAP_JSONL.exists():
        return None, 0, None
    tail: deque[str] = deque(maxlen=max_lines)
    try:
        with RUN_MAP_JSONL.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    tail.append(line)
    except Exception:
        return None, 0, None

    selected_events: list[dict[str, Any]] = []
    for line in tail:
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("state") or "") != "selected":
            continue
        tid = obj.get("taskId")
        try:
            tid_i = int(tid)
        except Exception:
            continue
        selected_events.append({"taskId": tid_i, "tsMs": obj.get("tsMs")})

    if not selected_events:
        return None, 0, None

    first = selected_events[-1]
    streak_tid = int(first["taskId"])
    streak = 0
    last_ts = None
    for ev in reversed(selected_events):
        if int(ev["taskId"]) != streak_tid:
            break
        streak += 1
        if last_ts is None:
            try:
                last_ts = int(ev.get("tsMs") or 0)
            except Exception:
                last_ts = None
    return streak_tid, streak, last_ts


def _append_run_event(event: dict[str, Any]) -> None:
    try:
        RUN_MAP_JSONL.parent.mkdir(parents=True, exist_ok=True)
        with RUN_MAP_JSONL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    except Exception:
        return


def _update_replay(decision: dict[str, Any]) -> None:
    data = _load_json(REPLAY_JSON, {})
    if not isinstance(data, dict):
        data = {}
    keys = data.get("keys") if isinstance(data.get("keys"), list) else []
    sig_src = json.dumps(decision, sort_keys=True, ensure_ascii=False)
    sig = hashlib.sha256(sig_src.encode("utf-8")).hexdigest()
    keys.append(sig)
    keys = keys[-200:]
    data["keys"] = keys
    data["lastDecision"] = decision
    _write_json(REPLAY_JSON, data)


def _pick_with_exclusions(tasks: list[dict[str, Any]], exclude_ids: set[int]) -> dict[str, Any] | None:
    filtered: list[dict[str, Any]] = []
    for t in tasks:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue
        if tid in exclude_ids:
            continue
        filtered.append(t)
    return tp.pick(filtered)


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministically pick next runnable task with no-spin guard")
    ap.add_argument("--json", action="store_true", help="print full selected task json")
    ap.add_argument("--with-plan", action="store_true", help="attach sub-agent parallelism plan")
    ap.add_argument("--with-schedule", action="store_true", help="attach multi-parent schedule")
    ap.add_argument("--safe-mode", choices=["true", "false"], default="false")
    ap.add_argument("--read-only", choices=["true", "false"], default="false")
    ap.add_argument("--expected-minutes", type=int, default=1)
    ap.add_argument("--requested-agents", nargs="*", default=["coder", "researcher"])
    ap.add_argument("--no-spin-threshold", type=int, default=3)
    args = ap.parse_args()

    tp.run_parent_autoclose()

    data = json.loads(TASKS_JSON.read_text())
    tasks = (data.get("master") or {}).get("tasks") or []
    if not isinstance(tasks, list):
        print("NO_TASK")
        return 0

    dispatcher_meta: dict[str, Any] = {
        "mode": "legacy-idempotent",
        "canaryEnabled": False,
        "phase3Enabled": False,
        "fallbackReason": None,
        "blockCount": 0,
    }

    selected = tp.pick(tasks)
    if selected is None:
        print("NO_TASK")
        return 0

    excluded_ids: set[int] = set()
    excluded_task: int | None = None

    try:
        base_tid = int(selected["id"])
        streak_tid, streak_count, _ = _recent_selected_streak()
        if streak_tid == base_tid and streak_count >= max(2, int(args.no_spin_threshold)):
            excluded_ids.add(base_tid)
            excluded_task = base_tid
            dispatcher_meta["fallbackReason"] = "no_spin_consecutive_selected"
            dispatcher_meta["blockCount"] = int(streak_count)
    except Exception:
        pass

    if excluded_ids:
        alt = _pick_with_exclusions(tasks, excluded_ids)
        if alt is not None:
            selected = alt
        else:
            dispatcher_meta["fallbackReason"] = "no_spin_no_alternative"

    now_ms = int(time.time() * 1000)
    run_id = None
    try:
        run_id = f'picker-{int(selected["id"])}-{now_ms}'
    except Exception:
        run_id = None

    if excluded_task is not None:
        decision = {
            "tsMs": now_ms,
            "runId": run_id,
            "reason": dispatcher_meta.get("fallbackReason"),
            "excludedTaskId": excluded_task,
            "selectedTaskId": int(selected.get("id")),
            "blockCount": int(dispatcher_meta.get("blockCount") or 0),
        }
        _update_replay(decision)
        _append_run_event({
            "tsMs": now_ms,
            "runId": run_id,
            "lanePath": f"T{excluded_task}",
            "taskId": excluded_task,
            "state": "dispatch_filtered",
            "source": "task_picker_idempotent",
            "reason": dispatcher_meta.get("fallbackReason"),
            "blockCount": int(dispatcher_meta.get("blockCount") or 0),
            "selectedTaskId": int(selected.get("id")),
        })
        tp._append_task_log(
            task_id=excluded_task,
            action="lane_dispatch_filter",
            evidence=(
                f"Excluded from selection due to no-spin streak "
                f'(block_count={int(dispatcher_meta.get("blockCount") or 0)}).'
            ),
            status=str(selected.get("status") or "pending"),
            run_id=run_id,
            lane_path=f"T{excluded_task}",
            reason_code="no_spin",
            phase="phase4",
            next_step=f'Selected T{int(selected.get("id"))} as fallback.',
        )

    tp._record_selection(selected, dispatcher_meta, run_id=run_id, now_ms=now_ms)
    selected = tp._auto_claim_and_start_if_pending(selected, run_id=run_id, now_ms=now_ms)

    if args.with_plan or args.with_schedule:
        payload: dict[str, Any] = {"task": selected, "dispatcher": dispatcher_meta}
        if args.with_plan:
            payload["plan"] = build_plan(
                PlanInput(
                    task_id=int(selected["id"]),
                    safe_mode=(args.safe_mode == "true"),
                    read_only_step=(args.read_only == "true"),
                    expected_minutes=int(args.expected_minutes),
                    requested_agents=list(args.requested_agents),
                    split_task_ids=tp.normalize_split_task_ids(selected),
                )
            )
        if args.with_schedule:
            payload["schedule"] = build_multi_parent_schedule(tasks)
        print(json.dumps(payload, ensure_ascii=False))
    elif args.json:
        out = dict(selected)
        out["dispatcher"] = dispatcher_meta
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(int(selected["id"]))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
