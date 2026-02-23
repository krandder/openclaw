#!/usr/bin/env python3
"""Deterministic Taskmaster task picker.

Selection policy:
1) If any in-progress task exists that is NOT umbrella/meta (title contains
   Stabilization focus or Self-task), pick the smallest id among them.
2) Else pick highest priority pending runnable task (high > medium > low),
   tie-break by smallest id.
3) Pending task is runnable only when all dependsOn/dependencies are status=done.

Outputs either selected task id (default) or JSON payload (--json).
Exits 0 always; prints NO_TASK when nothing runnable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from subagent_parallelism_mru import PlanInput, build_multi_parent_schedule, build_plan

TASKS_JSON = Path("/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json")
PARENT_AUTOCLOSE = Path("/home/ubuntu/.openclaw/workspace/scripts/task_parent_autoclose.py")
PHASE2 = Path("/home/ubuntu/.openclaw/workspace/scripts/lane_runtime_phase2.py")
PHASE3 = Path("/home/ubuntu/.openclaw/workspace/scripts/lane_runtime_phase3.py")
CONTROL_JSON = Path("/home/ubuntu/.openclaw/workspace/data/lane-runtime/control.json")
STATE_JSON = Path("/home/ubuntu/.openclaw/workspace/data/task-dashboard/state.json")
LEASES_JSON = Path("/home/ubuntu/.openclaw/workspace/data/lane-runtime/leases.json")
RUN_MAP_JSONL = Path("/home/ubuntu/.openclaw/workspace/data/lane-runtime/run_task_map.jsonl")
TASK_LOG_APPEND = Path("/home/ubuntu/.openclaw/workspace/scripts/task_log_append.py")
PAUSE_NEW_TASKS_JSON = Path("/home/ubuntu/.openclaw/workspace/data/control/pause_new_tasks.json")
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
TASK_LOG = Path("/home/ubuntu/.openclaw/workspace/TASK_LOG.md")
STATUS_RE = re.compile(r"\bstatus=(?P<status>[a-z-]+)\b")
BLOCKER_RE = re.compile(r"\bblocker=(?P<blocker>[^|\s]+)")
RECENT_BLOCKER_WINDOW_SEC = 3 * 60 * 60
KNOWN_PRECHECK_BLOCKERS = {
    "telegram_getupdates_conflict_409",
    "non_isolated_worktree_for_commit",
    "signer_dashboard_not_listening_3002",
    "missing_foundry_cli",
    "gateway_service_token_mismatch",
}


def _pause_new_tasks_enabled() -> bool:
    """Global guardrail: when true, workers must not auto-start pending tasks."""
    env = os.getenv("PAUSE_NEW_TASKS", "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True
    if env in {"0", "false", "no", "off"}:
        return False

    try:
        if PAUSE_NEW_TASKS_JSON.exists():
            obj = json.loads(PAUSE_NEW_TASKS_JSON.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                return bool(obj.get("pauseNewTasks", False))
    except Exception:
        pass
    return False


def _int_env(name: str, default: int, min_v: int, max_v: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        val = int(raw)
    except Exception:
        val = default
    return max(min_v, min(max_v, val))


def _max_lanes() -> int:
    return _int_env("WORKER_KICK_TARGET_LANES", 2, 1, 4)


def _active_lane_task_ids() -> list[int]:
    try:
        data = json.loads(LEASES_JSON.read_text(encoding="utf-8")) if LEASES_JSON.exists() else {"items": []}
    except Exception:
        return []
    items = data.get("items") if isinstance(data, dict) else []
    if not isinstance(items, list):
        return []
    now_ms = int(time.time() * 1000)
    out: set[int] = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") != "active":
            continue
        exp = it.get("expiresAtMs")
        try:
            exp_i = int(exp) if exp is not None else 0
        except Exception:
            exp_i = 0
        if exp_i and exp_i < now_ms:
            continue
        lp = str(it.get("lanePath") or "")
        if not lp.startswith("T"):
            continue
        head = lp.split("/")[0]
        try:
            tid = int(head[1:])
        except Exception:
            continue
        out.add(tid)
    return sorted(out)


def _tail_lines(path: Path, max_lines: int) -> list[str]:
    if not path.exists() or max_lines <= 0:
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) <= max_lines:
        return lines
    return lines[-max_lines:]


def _parse_iso_utc_ms(raw: str) -> int | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        from datetime import datetime

        return int(datetime.fromisoformat(s).timestamp() * 1000)
    except Exception:
        return None


def _recent_blocker_snapshot(*, max_lines: int = 5000, window_sec: int = RECENT_BLOCKER_WINDOW_SEC) -> dict[int, dict[str, Any]]:
    now_ms = int(time.time() * 1000)
    cutoff_ms = now_ms - max(60, int(window_sec)) * 1000
    out: dict[int, dict[str, Any]] = {}

    for line in _tail_lines(TASK_LOG, max_lines):
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 5:
            continue
        ts_ms = _parse_iso_utc_ms(parts[0])
        if ts_ms is None or ts_ms < cutoff_ms:
            continue

        task_tok = parts[1]
        if not task_tok.startswith("T"):
            continue
        try:
            tid = int(task_tok[1:])
        except Exception:
            continue

        status = None
        blocker = None
        for seg in parts[4:]:
            m_st = STATUS_RE.search(seg)
            if m_st:
                status = (m_st.group("status") or "").strip().lower()
            m_blk = BLOCKER_RE.search(seg)
            if m_blk:
                blocker = (m_blk.group("blocker") or "").strip().lower()

        if status != "blocked" or not blocker or blocker in {"none", "null"}:
            continue

        rec = out.get(tid)
        if not isinstance(rec, dict):
            rec = {"blocker": blocker, "count": 0, "lastTsMs": ts_ms}
            out[tid] = rec

        if blocker == str(rec.get("blocker") or ""):
            rec["count"] = int(rec.get("count") or 0) + 1
        else:
            rec["blocker"] = blocker
            rec["count"] = 1

        prev_ts = int(rec.get("lastTsMs") or 0)
        if ts_ms >= prev_ts:
            rec["lastTsMs"] = ts_ms
            rec["blocker"] = blocker

    return out


def _has_duplicate_telegram_poller() -> bool:
    try:
        cp = subprocess.run(
            ["pgrep", "-f", "telegram_(claude|codex)_bot.py"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            check=False,
        )
        if cp.returncode != 0:
            return False
        rows = [ln.strip() for ln in (cp.stdout or "").splitlines() if ln.strip()]
        return len(rows) >= 1
    except Exception:
        return False


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.5):
            return True
    except Exception:
        return False


def _repo_clean(repo_path: Path) -> bool:
    try:
        cp = subprocess.run(
            ["git", "-C", str(repo_path), "status", "--porcelain"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            check=False,
        )
        if cp.returncode != 0:
            return False
        return not bool((cp.stdout or "").strip())
    except Exception:
        return False


def _pending_preflight_context(pending: list[dict[str, Any]], blocker_snapshot: dict[int, dict[str, Any]]) -> dict[str, Any]:
    blockers: set[str] = set()
    for t in pending:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue
        rec = blocker_snapshot.get(tid)
        if not isinstance(rec, dict):
            continue
        blk = str(rec.get("blocker") or "").strip().lower()
        if blk:
            blockers.add(blk)

    ctx: dict[str, Any] = {}
    if "signer_dashboard_not_listening_3002" in blockers:
        ctx["signer_dashboard_listening"] = _port_open(3002)
    if "missing_foundry_cli" in blockers:
        ctx["forge_available"] = shutil.which("forge") is not None
    if "non_isolated_worktree_for_commit" in blockers:
        ctx["fao_repo_clean"] = _repo_clean(Path("/home/ubuntu/.openclaw/workspace/repos/futarchy-fi/FAO"))
    if "telegram_getupdates_conflict_409" in blockers:
        ctx["telegram_conflict"] = _has_duplicate_telegram_poller()
    return ctx


def _pending_preflight_penalty(task: dict[str, Any], blocker_snapshot: dict[int, dict[str, Any]], ctx: dict[str, Any], now_ms: int) -> int:
    try:
        tid = int(task.get("id"))
    except Exception:
        return 0

    rec = blocker_snapshot.get(tid)
    if not isinstance(rec, dict):
        return 0

    blocker = str(rec.get("blocker") or "").strip().lower()
    count = int(rec.get("count") or 0)
    last_ts = int(rec.get("lastTsMs") or 0)
    age_sec = int(max(0, now_ms - last_ts) / 1000) if last_ts else 10**9

    penalty = 0
    if blocker in KNOWN_PRECHECK_BLOCKERS:
        penalty += 120
        if age_sec < 900:
            penalty += 80
        elif age_sec < 3600:
            penalty += 40
        if count >= 2:
            penalty += 60

        if blocker == "signer_dashboard_not_listening_3002" and not bool(ctx.get("signer_dashboard_listening", False)):
            penalty += 300
        elif blocker == "missing_foundry_cli" and not bool(ctx.get("forge_available", False)):
            penalty += 300
        elif blocker == "non_isolated_worktree_for_commit" and not bool(ctx.get("fao_repo_clean", False)):
            penalty += 300
        elif blocker == "telegram_getupdates_conflict_409" and bool(ctx.get("telegram_conflict", False)):
            penalty += 180
        elif blocker == "gateway_service_token_mismatch":
            penalty += 120
    else:
        penalty += 25

    updated_ms = 0
    try:
        updated_ms = int(task.get("updatedAtMs") or task.get("createdAtMs") or 0)
    except Exception:
        updated_ms = 0
    if updated_ms > 0:
        wait_min = int(max(0, now_ms - updated_ms) / 60000)
        penalty -= min(wait_min // 30, 4) * 20

    return max(-120, penalty)


def _record_selection(selected: dict[str, Any], dispatcher_meta: dict[str, Any], run_id: str | None = None, now_ms: int | None = None) -> None:
    if os.getenv("LANE_RECORD_SELECTION", "1").strip().lower() not in {"1", "true", "yes", "on"}:
        return
    try:
        tid = int(selected.get("id"))
    except Exception:
        return
    ts_ms = int(now_ms or (time.time() * 1000))
    rid = run_id or f"picker-{tid}-{ts_ms}"
    payload = {
        "tsMs": ts_ms,
        "runId": rid,
        "taskId": tid,
        "lanePath": f"T{tid}",
        "state": "selected",
        "source": "task_picker",
        "dispatcherMode": dispatcher_meta.get("mode"),
        "fallbackReason": dispatcher_meta.get("fallbackReason"),
    }
    try:
        RUN_MAP_JSONL.parent.mkdir(parents=True, exist_ok=True)
        with RUN_MAP_JSONL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        return


    _append_task_log(
        task_id=tid,
        action="lane_selected",
        evidence=(
            f"task_picker selected task (mode={dispatcher_meta.get('mode')}, "
            f"fallback={dispatcher_meta.get('fallbackReason') or 'none'})"
        ),
        status=str(selected.get("status") or ""),
        run_id=rid,
        lane_path=f"T{tid}",
        reason_code="task_picker",
        phase="phase4",
        next_step="Begin lane execution.",
    )



def _append_task_log(
    *,
    task_id: int,
    action: str,
    evidence: str,
    status: str | None,
    run_id: str | None,
    lane_path: str | None,
    owner_session_key: str | None = None,
    reason_code: str | None = None,
    phase: str | None = "phase4",
    next_step: str | None = None,
) -> None:
    if not TASK_LOG_APPEND.exists():
        return
    cmd = [
        "python3",
        str(TASK_LOG_APPEND),
        "--task-id",
        str(task_id),
        "--action",
        action,
        "--evidence",
        evidence,
    ]
    if status:
        cmd += ["--status", status]
    if run_id:
        cmd += ["--run-id", run_id]
    if lane_path:
        cmd += ["--lane-path", lane_path]
    if owner_session_key:
        cmd += ["--owner-session-key", owner_session_key]
    if reason_code:
        cmd += ["--reason-code", reason_code]
    if phase:
        cmd += ["--phase", phase]
    if next_step:
        cmd += ["--next", next_step]
    subprocess.run(
        cmd,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def is_nonrunnable_inprogress(task: dict[str, Any]) -> bool:
    blocker = str(task.get("blocker") or "").strip().lower()
    if blocker and blocker not in {"none", "null"}:
        return True

    details = str(task.get("details") or task.get("description") or "").strip().lower()
    if details.startswith("paused:") or " paused:" in details:
        return True

    if str(task.get("stuckReason") or "").strip():
        return True

    return False


def is_nonrunnable_pending(task: dict[str, Any]) -> bool:
    # Policy: pending tasks are runnable whenever dependencies are satisfied,
    # except for explicit pause directives embedded in task details.
    details = str(task.get("details") or task.get("description") or "").strip().lower()
    if details.startswith("paused:") or " paused:" in details:
        return True
    return False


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


def normalize_split_task_ids(task: dict[str, Any]) -> list[int]:
    ids = task.get("splitTaskIds")
    if not isinstance(ids, list):
        return []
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


def dep_done(task: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> bool:
    for dep in normalize_deps(task):
        if by_id.get(dep, {}).get("status") != "done":
            return False
    return True


def has_unfinished_split_children(task: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> bool:
    split_ids = normalize_split_task_ids(task)
    if not split_ids:
        return False
    for cid in split_ids:
        if (by_id.get(cid, {}).get("status") or "").lower() != "done":
            return True
    return False




def has_active_lane_lease(task_id: int) -> bool:
    try:
        data = json.loads(LEASES_JSON.read_text(encoding="utf-8"))
    except Exception:
        return False

    items = data.get("items") if isinstance(data, dict) else []
    if not isinstance(items, list):
        return False

    now_ms = int(time.time() * 1000)
    lane = f"T{int(task_id)}"
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") != "active":
            continue
        lp = str(it.get("lanePath") or "")
        if lp != lane and not lp.startswith(lane + "/"):
            continue
        exp = it.get("expiresAtMs")
        try:
            exp_i = int(exp) if exp is not None else 0
        except Exception:
            exp_i = 0
        if exp_i and exp_i < now_ms:
            continue
        return True
    return False
def run_parent_autoclose() -> None:
    if not PARENT_AUTOCLOSE.exists():
        return
    subprocess.run(
        ["python3", str(PARENT_AUTOCLOSE), "--quiet"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def pick(tasks: list[dict[str, Any]]) -> dict[str, Any] | None:
    by_id = {int(t.get("id")): t for t in tasks if isinstance(t.get("id"), int)}

    active_lane_ids = _active_lane_task_ids()
    max_lanes = _max_lanes()
    if len(active_lane_ids) >= max_lanes:
        active_set = set(active_lane_ids)
        active_tasks = [
            t
            for t in tasks
            if t.get("status") == "in-progress"
            and int(t.get("id") or -1) in active_set
            and not is_nonrunnable_inprogress(t)
            and not has_unfinished_split_children(t, by_id)
        ]
        if active_tasks:
            return min(active_tasks, key=lambda t: int(t.get("id")))

    inprog = [
        t
        for t in tasks
        if t.get("status") == "in-progress"
        and not is_nonrunnable_inprogress(t)
        and not has_unfinished_split_children(t, by_id)
        and not has_active_lane_lease(int(t.get("id") or -1))
    ]
    if inprog:
        return min(inprog, key=lambda t: int(t.get("id")))

    pending = [
        t
        for t in tasks
        if t.get("status") == "pending"
        and dep_done(t, by_id)
        and not is_nonrunnable_pending(t)
        and not has_unfinished_split_children(t, by_id)
    ]
    if pending:
        now_ms = int(time.time() * 1000)
        blocker_snapshot = _recent_blocker_snapshot()
        ctx = _pending_preflight_context(pending, blocker_snapshot)
        return sorted(
            pending,
            key=lambda t: (
                PRIORITY_RANK.get(str(t.get("priority", "low")).lower(), 9),
                _pending_preflight_penalty(t, blocker_snapshot, ctx, now_ms),
                int(t.get("id")),
            ),
        )[0]

    return None


def _canary_enabled() -> bool:
    return os.getenv("LANE_CANARY_DISPATCH", "0").strip().lower() in {"1", "true", "yes", "on"}


def _phase3_enabled() -> bool:
    return os.getenv("LANE_DISPATCH_AUTHORITY", "").strip().lower() == "phase3"


def _phase3_control_block() -> str | None:
    try:
        c = json.loads(CONTROL_JSON.read_text(encoding="utf-8"))
        if bool(c.get("dispatcherPaused")):
            return "phase3_paused"
        if bool(c.get("forceLegacyFallback")):
            return "phase3_forced_fallback"
        return None
    except Exception:
        return None


def _phase2_gates_ok() -> tuple[bool, str | None]:
    if not PHASE2.exists():
        return False, "phase2_script_missing"
    try:
        p = subprocess.run(
            ["python3", str(PHASE2), "eval-gates"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=6,
            check=False,
        )
        if p.returncode != 0:
            return False, "phase2_eval_error"
        obj = json.loads((p.stdout or "").strip() or "{}")
        ok = bool(obj.get("allHealthy"))
        return ok, None if ok else ("gate_failed:" + ",".join(obj.get("reasonCodes") or []))
    except Exception:
        return False, "phase2_eval_exception"


def _shadow_pick(tasks: list[dict[str, Any]]) -> dict[str, Any] | None:
    try:
        data = json.loads(STATE_JSON.read_text(encoding="utf-8"))
        sl = data.get("shadowLanes") if isinstance(data, dict) else None
        if not isinstance(sl, dict):
            return None
        cand = None
        active = sl.get("active") if isinstance(sl.get("active"), list) else []
        runnable = sl.get("runnable") if isinstance(sl.get("runnable"), list) else []
        if active:
            cand = active[0]
        elif runnable:
            cand = runnable[0]
        if not isinstance(cand, dict):
            return None
        tid = cand.get("taskId")
        if not isinstance(tid, int):
            return None
        for t in tasks:
            if isinstance(t.get("id"), int) and int(t.get("id")) == tid:
                return t
        return None
    except Exception:
        return None


def _auto_claim_and_start_if_pending(selected: dict[str, Any], run_id: str | None = None, now_ms: int | None = None) -> dict[str, Any]:
    """Automatic lane claim/start transition when a pending task is picked.

    Disabled by default. Enable explicitly with LANE_AUTO_CLAIM=1.
    Also respects global pause_new_tasks control.
    """
    if os.getenv("LANE_AUTO_CLAIM", "0").strip().lower() not in {"1", "true", "yes", "on"}:
        return selected

    if _pause_new_tasks_enabled():
        # Hard guard: do not transition pending -> in-progress while globally paused.
        return selected

    try:
        tid = int(selected.get("id"))
    except Exception:
        return selected

    if str(selected.get("status") or "") != "pending":
        return selected

    if len(_active_lane_task_ids()) >= _max_lanes():
        return selected

    now_ms = int(now_ms or (time.time() * 1000))
    run_id = run_id or f"picker-{tid}-{now_ms}"

    # 1) create/refresh lease claim
    try:
        root = json.loads(LEASES_JSON.read_text(encoding="utf-8")) if LEASES_JSON.exists() else {"items": []}
        items = root.get("items") if isinstance(root, dict) else []
        if not isinstance(items, list):
            items = []
        lane_path = f"T{tid}"
        found = None
        for it in items:
            if isinstance(it, dict) and str(it.get("lanePath") or "") == lane_path:
                found = it
                break
        if found is None:
            found = {"lanePath": lane_path, "createdAtMs": now_ms}
            items.append(found)
        found["status"] = "active"
        found.pop("releasedAtMs", None)
        found.pop("reclaimedAtMs", None)
        found["ownerSessionKey"] = f"auto-picker:{tid}"
        found["runId"] = run_id
        found["lastHeartbeatAtMs"] = now_ms
        found["expiresAtMs"] = now_ms + 10 * 60 * 1000
        LEASES_JSON.parent.mkdir(parents=True, exist_ok=True)
        LEASES_JSON.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        return selected

    # 2) promote task to in-progress atomically in tasks.json
    try:
        data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
        tasks = (data.get("master") or {}).get("tasks") or []
        changed = False
        for t in tasks:
            if isinstance(t, dict) and int(t.get("id") or -1) == tid:
                if str(t.get("status") or "") == "pending":
                    t["status"] = "in-progress"
                    t["updatedAtMs"] = now_ms
                    if t.get("startedAtMs") is None:
                        t["startedAtMs"] = now_ms
                    # Pending means runnable; stale blockers should not trigger give-up loops.
                    if t.get("blocker") is not None:
                        t["blocker"] = None
                        changed = True
                    if t.get("blockerDetails") is not None:
                        t["blockerDetails"] = None
                        changed = True
                    if t.get("stuckReason") is not None:
                        t["stuckReason"] = None
                        changed = True
                    if t.get("stuckAtMs") is not None:
                        t["stuckAtMs"] = None
                        changed = True
                    selected = dict(t)
                    changed = True
                break
        if changed:
            TASKS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            try:
                RUN_MAP_JSONL.parent.mkdir(parents=True, exist_ok=True)
                with RUN_MAP_JSONL.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({
                        "tsMs": now_ms,
                        "runId": run_id,
                        "taskId": tid,
                        "lanePath": f"T{tid}",
                        "state": "claimed_started",
                    }, ensure_ascii=False) + "\n")
            except Exception:
                pass
            _append_task_log(
                task_id=tid,
                action="lane_claimed_started",
                evidence="Auto-claimed pending task and promoted to in-progress.",
                status="in-progress",
                run_id=run_id,
                lane_path=f"T{tid}",
                owner_session_key=f"auto-picker:{tid}",
                reason_code="lane_auto_claim",
                phase="phase4",
                next_step="Execute the next task step.",
            )
    except Exception:
        return selected

    return selected


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministically pick next runnable task")
    ap.add_argument("--json", action="store_true", help="print full selected task json")
    ap.add_argument("--with-plan", action="store_true", help="attach sub-agent parallelism plan for selected task")
    ap.add_argument("--with-schedule", action="store_true", help="attach multi-parent split-lane scheduler candidates")
    ap.add_argument("--safe-mode", choices=["true", "false"], default="false", help="safe-mode input for plan generation")
    ap.add_argument("--read-only", choices=["true", "false"], default="false", help="whether selected next step is read-only")
    ap.add_argument("--expected-minutes", type=int, default=1, help="expected effort minutes for selected next step")
    ap.add_argument("--requested-agents", nargs="*", default=["coder", "researcher"])
    args = ap.parse_args()

    # Keep parent task statuses reconciled before picking next runnable item.
    run_parent_autoclose()

    data = json.loads(TASKS_JSON.read_text())
    tasks = (data.get("master") or {}).get("tasks") or []
    if not isinstance(tasks, list):
        print("NO_TASK")
        return 0

    dispatcher_meta: dict[str, Any] = {
        "mode": "legacy",
        "canaryEnabled": _canary_enabled(),
        "phase3Enabled": _phase3_enabled(),
        "fallbackReason": None,
    }

    selected = None
    use_shadow = _canary_enabled() or _phase3_enabled()
    if use_shadow:
        ctrl_block = _phase3_control_block() if _phase3_enabled() else None
        if ctrl_block:
            dispatcher_meta["fallbackReason"] = ctrl_block
        else:
            ok, reason = _phase2_gates_ok()
            if ok:
                sp = _shadow_pick(tasks)
                if sp is not None:
                    selected = sp
                    dispatcher_meta["mode"] = "shadow-phase3" if _phase3_enabled() else "shadow-canary"
                else:
                    dispatcher_meta["fallbackReason"] = "shadow_pick_unavailable"
            else:
                dispatcher_meta["fallbackReason"] = reason or "gate_failed"

    if selected is None:
        selected = pick(tasks)

    if selected is None:
        print("NO_TASK")
        return 0

    # Global pause guard: allow continuing in-progress tasks, but never auto-start pending.
    if _pause_new_tasks_enabled() and str(selected.get("status") or "") == "pending":
        try:
            now_ms = int(time.time() * 1000)
            RUN_MAP_JSONL.parent.mkdir(parents=True, exist_ok=True)
            with RUN_MAP_JSONL.open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "tsMs": now_ms,
                    "taskId": int(selected.get("id")),
                    "lanePath": f"T{int(selected.get('id'))}",
                    "state": "pause_new_tasks_skip",
                    "source": "task_picker",
                    "reason": "pause_new_tasks_enabled",
                }, ensure_ascii=False) + "\n")
        except Exception:
            pass
        print("NO_TASK")
        return 0

    now_ms = int(time.time() * 1000)
    run_id = None
    try:
        run_id = f"picker-{int(selected["id"])}-{now_ms}"
    except Exception:
        run_id = None
    _record_selection(selected, dispatcher_meta, run_id=run_id, now_ms=now_ms)
    selected = _auto_claim_and_start_if_pending(selected, run_id=run_id, now_ms=now_ms)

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
                    split_task_ids=normalize_split_task_ids(selected),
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
