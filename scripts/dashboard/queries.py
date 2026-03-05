"""Read-only data access — state, incidents, sessions, memory, runs."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections import deque
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from . import config as C


def _resolve_session_file_multibackend(agent_id: str, session_id: str) -> str | None:
    """Search multiple locations for a session file.

    Handles both CLI backends (file UUID = session UUID) and API backends
    (session store maps sessionId -> sessionFile with different UUID).

    Returns absolute path if found, None otherwise.
    """
    if not agent_id or not session_id:
        return None
    # Sanitize: only allow UUID-like chars
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", session_id)
    safe_agent = re.sub(r"[^a-zA-Z0-9_-]", "", agent_id)
    if not safe_id or not safe_agent:
        return None

    # Strategy 1: Direct file match (works for CLI backends with our patch)
    candidates = [
        # 1. OpenClaw managed sessions
        C.AGENTS_DIR / safe_agent / "sessions" / f"{safe_id}.jsonl",
        # 2. Claude CLI project sessions (workspace-agent suffix)
        C.CLAUDE_PROJECTS / f"-home-ubuntu--openclaw-workspace-{safe_agent}" / f"{safe_id}.jsonl",
        # 3. Claude CLI project sessions (workspace root)
        C.CLAUDE_PROJECTS / "-home-ubuntu--openclaw-workspace" / f"{safe_id}.jsonl",
        # 4. Claude CLI project sessions (home directory — openclaw agent resolves here)
        C.CLAUDE_PROJECTS / "-home-ubuntu" / f"{safe_id}.jsonl",
    ]
    for cand in candidates:
        try:
            if cand.exists() and cand.is_file():
                return str(cand)
        except Exception:
            continue

    # Strategy 2: Check session stores for matching sessionId -> sessionFile mapping
    # This handles API backends (openai-codex, anthropic, etc.) where the session
    # file UUID differs from the taskcore session UUID.
    result = _resolve_session_via_store(safe_agent, safe_id)
    if result:
        return result

    return None

def _resolve_session_via_store(agent_id: str, session_id: str) -> str | None:
    """Search agent session stores for a sessionId and return the mapped sessionFile.

    For API backends (openai-codex, anthropic, etc.), the session store maps
    sessionId -> sessionFile. However, the store only keeps the LATEST sessionId,
    and all dispatches to the same agent key share one session file.

    Strategy:
    1. Exact sessionId match (works for the most recent dispatch)
    2. Fallback: return the agent's main session file (since API backends reuse it)
    """
    # Check the specific agent first, then scan all agents
    agents_to_check = [agent_id]
    try:
        for entry in C.AGENTS_DIR.iterdir():
            if entry.is_dir() and entry.name != agent_id:
                agents_to_check.append(entry.name)
    except Exception:
        pass

    fallback_file = None
    for agent in agents_to_check:
        store_path = C.AGENTS_DIR / agent / "sessions" / "sessions.json"
        try:
            if not store_path.exists():
                continue
            with store_path.open("r", encoding="utf-8") as f:
                store = json.load(f)
            if not isinstance(store, dict):
                continue
            for _key, entry in store.items():
                if not isinstance(entry, dict):
                    continue
                # Exact sessionId match
                if entry.get("sessionId") == session_id:
                    # For CLI backends, follow the cliSessionIds mapping
                    cli_ids = entry.get("cliSessionIds")
                    if isinstance(cli_ids, dict):
                        for _prov, cli_sid in cli_ids.items():
                            if isinstance(cli_sid, str) and cli_sid.strip():
                                cli_file = _try_cli_session_file(agent, cli_sid.strip())
                                if cli_file:
                                    return cli_file
                    # For API backends, use the sessionFile field
                    sf = entry.get("sessionFile", "").strip()
                    if sf and _is_allowed_session_path(sf) and Path(sf).exists():
                        return sf
                # Fallback: same agent's main session file (API backends reuse it)
                if agent == agent_id and fallback_file is None:
                    sf = entry.get("sessionFile", "").strip()
                    if sf and _is_allowed_session_path(sf) and Path(sf).exists():
                        fallback_file = sf
        except Exception:
            continue

    return fallback_file

def _try_cli_session_file(agent_id: str, cli_session_id: str) -> str | None:
    """Try to find a Claude CLI session file by its session ID."""
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", cli_session_id)
    safe_agent = re.sub(r"[^a-zA-Z0-9_-]", "", agent_id)
    if not safe_id:
        return None
    candidates = [
        C.CLAUDE_PROJECTS / f"-home-ubuntu--openclaw-workspace-{safe_agent}" / f"{safe_id}.jsonl",
        C.CLAUDE_PROJECTS / "-home-ubuntu--openclaw-workspace" / f"{safe_id}.jsonl",
        C.CLAUDE_PROJECTS / "-home-ubuntu" / f"{safe_id}.jsonl",
    ]
    for cand in candidates:
        try:
            if cand.exists() and cand.is_file():
                return str(cand)
        except Exception:
            continue
    return None

def _is_allowed_session_path(filepath: str) -> bool:
    """Security check: only allow reading session files from known locations."""
    p = str(filepath).replace("\\", "/")
    if not p.endswith(".jsonl"):
        return False
    allowed_prefixes = [
        str(C.AGENTS_DIR).replace("\\", "/") + "/",
        str(C.CLAUDE_PROJECTS).replace("\\", "/") + "/",
    ]
    return any(p.startswith(pfx) for pfx in allowed_prefixes)

def _collect_task_dispatch_runs(task_id: int, max_entries: int = 50) -> list[dict[str, Any]]:
    """Read task_run_lifecycle.jsonl and return dispatch runs for a task.

    Returns list of run dicts sorted newest first.
    """
    tid_str = str(int(task_id))
    if not C.LIFECYCLE_JSONL.exists():
        return []
    runs: dict[str, dict[str, Any]] = {}  # runId -> merged info
    try:
        with C.LIFECYCLE_JSONL.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if str(obj.get("taskId") or "") != tid_str:
                    continue
                run_id = str(obj.get("runId") or "").strip()
                if not run_id:
                    continue
                event = str(obj.get("event") or "")
                if run_id not in runs:
                    runs[run_id] = {
                        "runId": run_id,
                        "agentId": str(obj.get("agentId") or ""),
                        "sessionId": str(obj.get("sessionId") or ""),
                        "phase": str(obj.get("phase") or ""),
                    }
                r = runs[run_id]
                ts_ms = obj.get("tsMs")
                if event == "dispatch_started":
                    r["startedAtMs"] = ts_ms
                elif event in ("exit", "timeout_kill"):
                    r["endedAtMs"] = ts_ms
                    r["outcome"] = str(obj.get("outcome") or event)
                    r["exitCode"] = obj.get("exitCode")
                    r["signal"] = obj.get("signal")
                    elapsed = obj.get("elapsedMs")
                    if elapsed is not None:
                        r["elapsedMs"] = elapsed
    except Exception:
        pass

    result = list(runs.values())

    # Resolve session files for each run via direct UUID match
    for r in result:
        agent_id = r.get("agentId", "")
        session_id = r.get("sessionId", "")
        sf = _resolve_session_file_multibackend(agent_id, session_id)
        r["sessionFile"] = sf
        r["sessionFileExists"] = sf is not None
        if r.get("startedAtMs"):
            try:
                r["startedAtIso"] = datetime.fromtimestamp(int(r["startedAtMs"]) / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass
        if r.get("endedAtMs"):
            try:
                r["endedAtIso"] = datetime.fromtimestamp(int(r["endedAtMs"]) / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass
        if r.get("elapsedMs") is not None:
            r["durationText"] = C._format_duration_ms(int(r["elapsedMs"]))

    # Sort by startedAtMs descending (newest first)
    result.sort(key=lambda x: int(x.get("startedAtMs") or 0), reverse=True)
    return result[:max_entries]


def _read_state_snapshot() -> tuple[bytes | None, bool, str | None]:
    """Return state bytes, degraded flag, and fallback reason."""
    try:
        data = C.STATE.read_bytes()
        if data:
            C._LAST_STATE_BYTES = data
            C._LAST_STATE_TS = time.time()
            return data, False, None
    except Exception:
        pass

    # First fallback: durable last-good snapshot maintained by exporter.
    try:
        data = C.STATE_LASTGOOD.read_bytes()
        if data:
            C._LAST_STATE_BYTES = data
            C._LAST_STATE_TS = time.time()
            return data, True, "state_lastgood"
    except Exception:
        pass

    # Second fallback: in-memory cache from prior successful reads.
    if C._LAST_STATE_BYTES:
        return C._LAST_STATE_BYTES, True, "memory_cache"
    return None, False, "state_missing"

def _read_task_state_dict() -> dict[str, Any]:
    data, _, _ = _read_state_snapshot()
    if not data:
        return {}
    try:
        payload = json.loads(data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}

def _state_meta(degraded: bool, fallback_reason: str | None, started_ts: float | None = None) -> dict[str, Any]:
    now = time.time()
    age = max(0.0, now - C._LAST_STATE_TS) if C._LAST_STATE_TS else None
    budget_ms = int(os.environ.get("DASH_API_BUDGET_MS", str(C._DEFAULT_API_BUDGET_MS)) or C._DEFAULT_API_BUDGET_MS)
    elapsed_ms = int((now - started_ts) * 1000) if started_ts else 0
    return {
        "freshnessAgeSec": round(age, 3) if age is not None else None,
        "degraded": bool(degraded),
        "fallbackReason": fallback_reason,
        "responseBudgetMs": budget_ms,
        "responseElapsedMs": elapsed_ms,
        "responseCeilingBreached": elapsed_ms > budget_ms if started_ts else False,
    }

def _inject_state_meta(data: bytes, meta: dict[str, Any]) -> bytes:
    try:
        obj = json.loads(data.decode("utf-8"))
        if isinstance(obj, dict):
            # Flatten master.tasks → tasks at top level for JS compatibility.
            if "tasks" not in obj:
                master = obj.get("master")
                if isinstance(master, dict) and isinstance(master.get("tasks"), list):
                    obj["tasks"] = master["tasks"]

            _taskmaster_metadata_for_state(obj)
            # Keep structured metadata under _meta while also exposing the
            # three degraded-schema compatibility fields at top level.
            obj["_meta"] = meta
            for k in ("freshnessAgeSec", "degraded", "fallbackReason"):
                obj[k] = meta.get(k)
            obj["pauseNewTasks"] = _pause_new_tasks_enabled()
            obj["allowedStatuses"] = C.ALLOWED_STATUS_LIST

            # Build counts from tasks for status count cards.
            tasks = obj.get("tasks")
            if isinstance(tasks, list) and "counts" not in obj:
                counts: dict[str, int] = {}
                for t in tasks:
                    st = t.get("status", "pending") if isinstance(t, dict) else "pending"
                    counts[st] = counts.get(st, 0) + 1
                obj["counts"] = counts
                obj["taskCount"] = len(tasks)

            return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    except Exception:
        pass
    return data

def _taskmaster_metadata_for_state(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        return
    task_master = _load_taskmaster_index()
    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        return

    for item in tasks:
        if not isinstance(item, dict):
            continue
        tid = C._safe_int(item.get("id"))
        if tid is None:
            continue
        master = task_master.get(tid)
        if not isinstance(master, dict):
            continue

        md = item.get("metadata")
        if not isinstance(md, dict):
            md = {}
        meta_src = master.get("metadata")
        if isinstance(meta_src, dict):
            merged = dict(md)
            for k, v in meta_src.items():
                if k not in merged:
                    merged[k] = v
            if merged:
                item["metadata"] = merged

def _load_taskmaster_index() -> dict[int, dict[str, Any]]:
    index: dict[int, dict[str, Any]] = {}
    try:
        obj = load_tasks()
        if not isinstance(obj, dict):
            return index
        tasks = _extract_tasks_list(obj)
        if not tasks:
            return index
        for t in tasks:
            if not isinstance(t, dict):
                continue
            tid = C._safe_int(t.get("id"))
            if tid is None:
                continue
            index[tid] = t
    except Exception:
        pass
    return index

def load_tasks() -> dict[str, Any]:
    return json.loads(C.TASKMASTER.read_text(encoding="utf-8"))

def find_task(obj: dict[str, Any], task_id: int) -> dict[str, Any] | None:
    for t in _extract_tasks_list(obj):
        if int(t.get("id")) == int(task_id):
            return t
    return None

def _extract_tasks_list(obj: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract tasks list from state payload regardless of format.

    Handles both formats:
      - taskcore daemon: { master: { tasks: [...] } }
      - Python exporter: { tasks: [...], master: { tasks: [...] } }
    """
    master_tasks = obj.get("master", {}).get("tasks")
    if isinstance(master_tasks, list) and master_tasks:
        return master_tasks
    top_tasks = obj.get("tasks")
    if isinstance(top_tasks, list) and top_tasks:
        return top_tasks
    if isinstance(master_tasks, list):
        return master_tasks
    if isinstance(top_tasks, list):
        return top_tasks
    return []

def _pause_new_tasks_enabled() -> bool:
    env = os.environ.get("PAUSE_NEW_TASKS", "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True
    if env in {"0", "false", "no", "off"}:
        return False
    try:
        if C.PAUSE_NEW_TASKS_JSON.exists():
            obj = json.loads(C.PAUSE_NEW_TASKS_JSON.read_text(encoding="utf-8"))
            if isinstance(obj, dict):
                return bool(obj.get("pauseNewTasks", False))
    except Exception:
        pass
    return False

def load_task_meta() -> dict[str, Any]:
    if not C.TASK_META.exists():
        return {}
    try:
        obj = json.loads(C.TASK_META.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}

def _read_json_obj(path: Path) -> dict[str, Any] | None:
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None

def _query_incidents(
    severity: str | None = None,
    category: str | None = None,
    since: str | None = None,
    resolved: bool | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Query incidents from SQLite. Returns list of dicts."""
    if not C.INCIDENTS_DB.exists():
        return []
    try:
        conn = sqlite3.connect(str(C.INCIDENTS_DB))
        conn.row_factory = sqlite3.Row
        clauses: list[str] = []
        params: list[Any] = []
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if since:
            clauses.append("ts >= ?")
            params.append(since)
        if resolved is not None:
            clauses.append("resolved = ?")
            params.append(1 if resolved else 0)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM incidents{where} ORDER BY ts DESC LIMIT ?",
            params + [limit],
        ).fetchall()
        conn.close()
        results = []
        for r in rows:
            d = dict(r)
            # Parse JSON fields back
            for field in ("context", "tags"):
                if d.get(field):
                    try:
                        d[field] = json.loads(d[field])
                    except Exception:
                        pass
            d["resolved"] = bool(d.get("resolved"))
            results.append(d)
        return results
    except Exception:
        return []

def _incident_stats(hours: int = 24) -> dict[str, Any]:
    """Counts by severity and category in the last N hours."""
    if not C.INCIDENTS_DB.exists():
        return {"by_severity": {}, "by_category": {}, "total": 0}
    try:
        import sqlite3 as _sq
        conn = _sq.connect(str(C.INCIDENTS_DB))
        since = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # Compute since timestamp
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")

        by_sev = {}
        for row in conn.execute("SELECT severity, COUNT(*) FROM incidents WHERE ts >= ? GROUP BY severity", (cutoff,)):
            by_sev[row[0]] = row[1]
        by_cat = {}
        for row in conn.execute("SELECT category, COUNT(*) FROM incidents WHERE ts >= ? GROUP BY category", (cutoff,)):
            by_cat[row[0]] = row[1]
        total = sum(by_sev.values())
        conn.close()
        return {"by_severity": by_sev, "by_category": by_cat, "total": total, "hours": hours}
    except Exception:
        return {"by_severity": {}, "by_category": {}, "total": 0}

def _latest_runs(limit: int = 20, task_id: int | None = None) -> list[dict[str, Any]]:
    lim = max(1, min(100, int(limit or 20)))
    target = int(task_id) if task_id is not None else None

    rows: list[dict[str, Any]] = []
    fallback_idx = 0

    for ln in reversed(_tail_lines(C.LANE_RUN_MAP, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("state") or "") != "worker_envelope":
            continue

        tid: int | None = None
        try:
            maybe_tid = int(obj.get("taskId")) if obj.get("taskId") is not None else None
            if maybe_tid is not None and maybe_tid >= 0:
                tid = maybe_tid
        except Exception:
            tid = None
        if tid is None:
            tid = _task_id_from_lane_path(str(obj.get("lanePath") or ""))

        if target is not None and tid != target:
            continue

        try:
            end_ms = int(obj.get("tsMs") or 0)
        except Exception:
            end_ms = 0
        try:
            duration_ms = int(obj.get("durationMs") or 0)
        except Exception:
            duration_ms = 0

        start_ms = end_ms - duration_ms if end_ms > 0 and duration_ms > 0 else None

        try:
            run_at_ms = int(obj.get("runAtMs")) if obj.get("runAtMs") is not None else None
        except Exception:
            run_at_ms = None

        exec_id = str(obj.get("execId") or "").strip()
        try:
            exec_seq = int(obj.get("execSeq")) if obj.get("execSeq") is not None else None
        except Exception:
            exec_seq = None
        if not exec_id:
            fallback_idx += 1
            exec_id = f"fallback:{str(obj.get('runId') or 'n/a')}:{run_at_ms or end_ms}:{fallback_idx}"

        rows.append(
            {
                "execId": exec_id,
                "execSeq": exec_seq,
                "runId": str(obj.get("runId") or "").strip() or "n/a",
                "runAtMs": run_at_ms,
                "taskId": tid,
                "lanePath": str(obj.get("lanePath") or ""),
                "startedAtMs": start_ms,
                "endedAtMs": end_ms if end_ms > 0 else None,
                "startedAtIso": C._format_ts_ms(start_ms) if start_ms is not None else "unknown",
                "endedAtIso": C._format_ts_ms(end_ms) if end_ms > 0 else "unknown",
                "durationMs": duration_ms,
                "durationText": C._format_duration_ms(duration_ms),
                "outcome": str(obj.get("envelopeStatus") or "unknown"),
                "reason": str(obj.get("reason") or ""),
                "blocker": str(obj.get("blocker") or ""),
                "source": str(obj.get("source") or ""),
            }
        )

        if len(rows) >= lim:
            break

    return rows

def _kick_entry_matches_task(entry: dict[str, Any], task_id: int) -> bool:
    target = int(task_id)

    try:
        tid = int(entry.get("taskId")) if entry.get("taskId") is not None else None
    except Exception:
        tid = None
    if tid == target:
        return True

    lane_paths: list[str] = []
    lane_snapshot = entry.get("laneSnapshot") if isinstance(entry.get("laneSnapshot"), dict) else {}
    if isinstance(lane_snapshot, dict):
        for key in ("activeLanePaths", "freshHeartbeatLanePaths", "expiredActiveLanePaths"):
            arr = lane_snapshot.get(key)
            if isinstance(arr, list):
                for item in arr:
                    lane_paths.append(str(item or ""))

    lane_paths.append(str(entry.get("lanePath") or ""))

    for lp in lane_paths:
        lp = lp.strip()
        if not lp:
            continue
        if lp == f"T{target}" or lp.startswith(f"T{target}/"):
            return True
    return False

def _latest_worker_kicks(limit: int = 20, task_id: int | None = None) -> list[dict[str, Any]]:
    lim = max(1, min(200, int(limit or 20)))
    target = int(task_id) if task_id is not None else None

    rows: list[dict[str, Any]] = []
    for ln in reversed(_tail_lines(C.WORKER_KICK_OUTCOMES, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue

        if target is not None and not _kick_entry_matches_task(obj, target):
            continue

        try:
            ts_ms = int(obj.get("tsMs")) if obj.get("tsMs") is not None else int(obj.get("ts") or 0)
        except Exception:
            ts_ms = 0
        try:
            duration_ms = int(obj.get("durationMs") or 0)
        except Exception:
            duration_ms = 0

        lane_snapshot = obj.get("laneSnapshot") if isinstance(obj.get("laneSnapshot"), dict) else {}
        if not isinstance(lane_snapshot, dict):
            lane_snapshot = {}

        try:
            active_lanes = int(obj.get("activeLanes")) if obj.get("activeLanes") is not None else int(
                lane_snapshot.get("activeCount") or 0
            )
        except Exception:
            active_lanes = 0
        try:
            fresh_lanes = int(obj.get("freshHeartbeatLanes")) if obj.get("freshHeartbeatLanes") is not None else int(
                lane_snapshot.get("freshHeartbeatCount") or 0
            )
        except Exception:
            fresh_lanes = 0
        try:
            target_lanes = int(obj.get("targetLanes") or 0)
        except Exception:
            target_lanes = 0
        try:
            missing_lanes = int(obj.get("missingLanes") or 0)
        except Exception:
            missing_lanes = 0

        outcome = str(obj.get("outcome") or "error").strip().lower()
        if outcome not in {"ran", "already-running", "not-due", "timeout", "error"}:
            outcome = "error"

        rows.append(
            {
                "tsMs": ts_ms if ts_ms > 0 else None,
                "tsIso": C._format_ts_ms(ts_ms) if ts_ms > 0 else "unknown",
                "startedAtMs": obj.get("startedAtMs"),
                "kickIndex": obj.get("kickIndex"),
                "kicksPlanned": obj.get("kicksPlanned"),
                "attemptType": str(obj.get("attemptType") or "cron.run"),
                "outcome": outcome,
                "reason": str(obj.get("reason") or "").strip(),
                "durationMs": duration_ms,
                "durationText": C._format_duration_ms(duration_ms),
                "activeLanes": active_lanes,
                "freshHeartbeatLanes": fresh_lanes,
                "targetLanes": target_lanes,
                "missingLanes": missing_lanes,
                "forceKick": bool(obj.get("forceKick")),
                "forceReason": str(obj.get("forceReason") or "").strip(),
                "runningNow": bool(obj.get("runningNow")),
                "activeLanePaths": lane_snapshot.get("activeLanePaths") if isinstance(lane_snapshot.get("activeLanePaths"), list) else [],
                "laneSnapshot": lane_snapshot,
            }
        )

        if len(rows) >= lim:
            break

    return rows

def _lane_run_entries(task_id: int, limit: int = 6) -> list[dict[str, Any]]:
    try:
        if not C.LANE_RUN_MAP.exists():
            return []
        lines = C.LANE_RUN_MAP.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for ln in lines:
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("taskId")) != str(task_id):
            continue
        out.append(obj)
    if not out:
        return []
    out.sort(key=lambda x: int(x.get("tsMs") or 0))
    return out[-limit:]

def _task_id_from_lane_path(lane_path: str) -> int | None:
    txt = str(lane_path or "").strip()
    if not txt.startswith("T"):
        return None
    rest = txt[1:]
    if "/" in rest:
        rest = rest.split("/", 1)[0]
    try:
        return int(rest)
    except Exception:
        return None

def _last_lane_run(task_id: int) -> tuple[str | None, str | None]:
    if not C.LANE_RUN_MAP.exists():
        return None, None
    for ln in reversed(_tail_lines(C.LANE_RUN_MAP, max_lines=2000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        try:
            if int(obj.get("taskId") or -1) != int(task_id):
                continue
        except Exception:
            continue
        run_id = str(obj.get("runId") or "").strip() or None
        lane_path = str(obj.get("lanePath") or "").strip() or None
        return run_id, lane_path
    return None, None

def _release_lane_for_task(task_id: int) -> None:
    try:
        if not C.LANE_LEASES.exists():
            return
        obj = json.loads(C.LANE_LEASES.read_text(encoding="utf-8"))
        items = obj.get("items") if isinstance(obj, dict) else []
        if not isinstance(items, list):
            return
        now = C.utcnow_ms()
        needle = f"T{int(task_id)}"
        changed = False
        for it in items:
            if not isinstance(it, dict):
                continue
            lp = str(it.get("lanePath") or "")
            if lp != needle and not lp.startswith(needle + "/"):
                continue
            it["status"] = "released"
            it["releasedAtMs"] = now
            it["expiresAtMs"] = now
            changed = True
        if changed:
            C.LANE_LEASES.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        return

def _lane_claim_active_for_task(task_id: int) -> bool:
    """Return True when there is an active, non-expired lane lease for task lane T<id>."""
    try:
        obj = json.loads(C.LANE_LEASES.read_text(encoding="utf-8"))
        items = obj.get("items") if isinstance(obj, dict) else []
        if not isinstance(items, list):
            return False
        now = C.utcnow_ms()
        needle = f"T{int(task_id)}"
        for it in items:
            if not isinstance(it, dict):
                continue
            if str(it.get("status") or "") != "active":
                continue
            lp = str(it.get("lanePath") or "")
            if lp != needle and not lp.startswith(needle + "/"):
                continue
            exp = it.get("expiresAtMs")
            try:
                exp_i = int(exp) if exp is not None else 0
            except Exception:
                exp_i = 0
            if exp_i and exp_i >= now:
                return True
        return False
    except Exception:
        return False

def _worker_job_ids() -> list[str]:
    raw = str(os.getenv("WORKER_JOB_IDS") or os.getenv("WORKER_KICK_JOB_IDS") or "").strip()
    if raw:
        out: list[str] = []
        for token in raw.replace(";", ",").split(","):
            jid = token.strip()
            if jid and jid not in out:
                out.append(jid)
        if out:
            return out

    try:
        jobs_obj = json.loads(C.CRON_JOBS.read_text(encoding="utf-8"))
    except Exception:
        jobs_obj = {}
    out: list[str] = []
    for job in jobs_obj.get("jobs", []) if isinstance(jobs_obj, dict) else []:
        if not isinstance(job, dict):
            continue
        jid = str(job.get("id") or "").strip()
        if not jid or not bool(job.get("enabled", True)):
            continue
        name = str(job.get("name") or "").strip().lower()
        payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
        msg = str(payload.get("message") or "")
        if name == "task worker" or name.startswith("task worker lane") or "TASK_ENVELOPE" in msg:
            if jid not in out:
                out.append(jid)

    if C.LEGACY_WORKER_JOB_ID not in out:
        out.insert(0, C.LEGACY_WORKER_JOB_ID)
    return out

def _worker_run_paths() -> list[Path]:
    out: list[Path] = []
    for job_id in _worker_job_ids():
        path = C.WORKER_RUNS_DIR / f"{job_id}.jsonl"
        if path not in out:
            out.append(path)
    return out

def _iter_worker_run_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in _worker_run_paths():
        job_id = path.stem
        if not path.exists():
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for ln in lines:
            ln = (ln or "").strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if "workerJobId" not in obj:
                obj["workerJobId"] = job_id
            rows.append(obj)
    return rows

def _worker_cadence_from_state() -> tuple[str, str]:
    state = _read_task_state_dict()
    wc = state.get("workerCadence") if isinstance(state, dict) else None
    if not isinstance(wc, dict):
        return "unknown", "muted"

    if wc.get("ok") is False:
        reason = str(wc.get("reason") or "unknown").strip()
        if not reason:
            reason = "unknown"
        return f"unavailable ({reason})", "bad"

    every_ms = C._safe_int(wc.get("everyMs"))
    interval_p50 = C._safe_int(wc.get("intervalP50Ms"))
    running_jobs = C._safe_int(wc.get("runningJobs"))
    worker_jobs = C._safe_int(wc.get("workerJobCount"))
    stale = wc.get("stale")
    stale_txt = "stale" if stale is True else "fresh"

    parts: list[str] = []
    if every_ms is not None:
        parts.append(f"every={C._format_ms_duration(every_ms)}")
    if interval_p50 is not None:
        parts.append(f"observed={C._format_ms_duration(interval_p50)}")
    if worker_jobs is not None:
        parts.append(f"jobs={worker_jobs}")
    if running_jobs is not None:
        parts.append(f"running={running_jobs}")
    if stale is not None:
        parts.append(stale_txt)

    if not parts:
        return "data exists (no cadence fields)", "muted"

    return " | ".join(parts), "bad" if stale is True else "ok"

def _build_task_detail_payload(task_id: int, *, tab: str = "overview") -> dict[str, Any]:
    tid = C._coerce_int(task_id)
    if tid is None:
        return {"ok": False, "error": "invalid task id"}

    tasks_payload = load_tasks()
    task = find_task(tasks_payload, tid)
    # Fall back to taskcore state export for newer tasks not in legacy taskmaster
    if not isinstance(task, dict):
        try:
            data, _, _ = _read_state_snapshot()
            if data:
                state = json.loads(data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data)
                if isinstance(state, dict):
                    state_tasks = _extract_tasks_list(state)
                    if state_tasks:
                        for t in state_tasks:
                            if isinstance(t, dict) and C._coerce_int(t.get("id")) == tid:
                                task = t
                                tasks_payload = {"master": {"tasks": state_tasks}}
                                break
        except Exception:
            pass
    if not isinstance(task, dict):
        return {"ok": False, "error": "task not found", "taskId": tid, "taskLog": _collect_task_log_entries(tid)}

    task_logs = _collect_task_log_entries(tid, max_lines=4000, max_entries=220)
    stage_timeline = _build_stage_timeline(C._normalize_status(task.get("status")), task_logs)

    by_id, children_by_parent, parent_by_child = _build_task_relation_maps(tasks_payload)
    breadcrumbs = _build_task_breadcrumbs(tid, parent_by_child)
    root = breadcrumbs[0] if breadcrumbs else tid
    task_tree = _build_task_tree(root, by_id, children_by_parent)

    parent_id = parent_by_child.get(tid)
    child_ids = set(children_by_parent.get(tid, [])) if tid in children_by_parent else set()
    raw_dep_ids = C._coerce_task_id_list(task.get("dependencies") if "dependencies" in task else task.get("dependsOn"))
    dep_seen: set[int] = set()
    deps: list[dict[str, Any]] = []
    for did in raw_dep_ids:
        if did == tid or did == parent_id or did in child_ids:
            continue
        if did in dep_seen:
            continue
        dep_seen.add(did)
        dt = by_id.get(did)
        deps.append(
            {
                "id": did,
                "title": str((dt or {}).get("title") or ""),
                "status": C._normalize_status((dt or {}).get("status") if isinstance(dt, dict) else "pending"),
                "found": dt is not None,
            }
        )

    meta = load_task_meta()
    meta_entry = meta.get(str(tid)) if isinstance(meta, dict) else {}
    if not isinstance(meta_entry, dict):
        meta_entry = {}

    created_at, created_ms = _format_task_timestamp(task.get("createdAtMs") or meta_entry.get("createdAtMs"))
    if created_at == "n/a":
        created_at, created_ms = _format_task_timestamp(task.get("createdAt") or meta_entry.get("createdAt"))
    updated_at, updated_ms = _format_task_timestamp(task.get("updatedAtMs") or meta_entry.get("updatedAtMs"))
    if updated_at == "n/a":
        updated_at, updated_ms = _format_task_timestamp(task.get("updatedAt") or meta_entry.get("updatedAt"))

    # Dispatch runs from lifecycle (multi-backend aware)
    # Skip heavy session/dispatch lookups for children-only tab
    skip_sessions = tab == "children"
    dispatch_runs = [] if skip_sessions else _collect_task_dispatch_runs(tid, max_entries=30)

    # session state — try lifecycle first, then legacy sources
    mapped_session_key = ""
    mapped_session_file = ""
    source = "none"

    if not skip_sessions:
        # Use latest dispatch run with an existing session file
        for dr in dispatch_runs:
            if dr.get("sessionFileExists") and dr.get("sessionFile"):
                mapped_session_file = dr["sessionFile"]
                source = "lifecycle"
                break

        # Fall back to agent_map / auto-resolve / run-envelope
        if not mapped_session_file:
            sk_map, sf_map = _agent_map_session(tid)
            if sf_map:
                mapped_session_file = sf_map
                mapped_session_key = sk_map or ""
                source = "mapped"
            elif sk_map:
                mapped_session_key = sk_map
                source = "mapped"
        if not (mapped_session_key or mapped_session_file):
            sk_auto, sf_auto = _auto_resolve_task_session(tid)
            if sk_auto:
                mapped_session_key = sk_auto
            if sf_auto:
                mapped_session_file = sf_auto
            if sk_auto or sf_auto:
                source = "auto"
        if not (mapped_session_key or mapped_session_file):
            run_skey, run_sfile, _, _ = _latest_task_run_envelope(tid)
            if run_skey:
                mapped_session_key = run_skey
            if run_sfile:
                mapped_session_file = run_sfile
            if run_skey or run_sfile:
                source = "latest_run"

    session_active = False
    session_age_text = "n/a"
    session_file_path = str(mapped_session_file or "")
    if session_file_path:
        try:
            p = Path(session_file_path)
            if p.exists():
                age = int((time.time() - p.stat().st_mtime) * 1000)
                session_active = age <= 10 * 60 * 1000
                session_age_text = f"{C._format_duration_ms(age)} old"
            else:
                session_age_text = "file missing"
        except Exception:
            session_age_text = "file check failed"
    elif not skip_sessions and _lane_claim_active_for_task(tid):
        session_active = True
        session_age_text = "active (lease)"

    am_entry = _read_agent_map_entry(tid) if not skip_sessions else None
    assignee = str(task.get("assignee") or "").strip()
    if not assignee and isinstance(am_entry, dict):
        assignee = str(am_entry.get("agentId") or am_entry.get("label") or "").strip()
    if not assignee:
        assignee = "unassigned"

    reviewer = str(task.get("reviewer") or "").strip() or "unassigned"
    consulted = str(task.get("consulted") or "").strip()
    informed_raw = task.get("informed")
    if isinstance(informed_raw, list):
        informed = [str(x).strip() for x in informed_raw if str(x).strip()]
    elif isinstance(informed_raw, str) and informed_raw.strip():
        informed = [informed_raw.strip()]
    else:
        informed = []

    # Keep lane-runtime in order from most recent first (truncated in renderer anyway).
    lane_lines: list[str] = []
    if not skip_sessions:
        lane_entries = _lane_run_entries(tid, limit=8)
        for row in lane_entries:
            if not isinstance(row, dict):
                continue
            line = C._format_ts_ms(row.get("tsMs"))
            if row.get("state"):
                line += f" | state={row.get('state')}"
            if row.get("lanePath"):
                line += f" | lane={row.get('lanePath')}"
            if row.get("runId"):
                line += f" | runId={row.get('runId')}"
            if row.get("source"):
                line += f" | source={row.get('source')}"
            lane_lines.append(line)

    review_pending = ""
    review_notes: list[str] = []
    files: list[str] = []
    if not skip_sessions:
        review_rows = [
            e
            for e in task_logs
            if C._normalize_status(e.get("toStatus") or e.get("status") or "") == "review"
            or C._normalize_status(e.get("fromStatus") or "") == "review"
            or "review" in C._normalize_status(e.get("action") or "")
        ]
        if review_rows:
            latest_review = review_rows[-1]
            review_pending = str(latest_review.get("next") or latest_review.get("blocker") or "") or "n/a"
            for row in review_rows[-10:]:
                msg = str(row.get("message") or row.get("raw") or "").strip()
                if msg and msg not in review_notes:
                    review_notes.append(msg)

        files = _collect_files_for_task(task, task_logs)
        if isinstance(am_entry, dict):
            def _collect_map_files(raw_obj: object, seen: set[str]) -> None:
                if isinstance(raw_obj, (list, tuple, set)):
                    for item in raw_obj:
                        _collect_map_files(item, seen)
                    return
                if isinstance(raw_obj, str):
                    for v in re.split(r"[;,]", raw_obj):
                        s = v.strip()
                        if s and s not in seen:
                            seen.add(s)
                    return

            extra_seen = set(files)
            for key in ("files", "modifiedFiles", "filesModified", "modified_files", "filePaths"):
                _collect_map_files(am_entry.get(key), extra_seen)

            for assignment in (am_entry.get("assignments") or []):
                if not isinstance(assignment, dict):
                    continue
                for key in ("files", "modifiedFiles", "filesModified", "modified_files", "filePaths"):
                    _collect_map_files(assignment.get(key), extra_seen)

            files = sorted(extra_seen)

    return {
        "ok": True,
        "taskId": tid,
        "task": task,
        "status": C._normalize_status(task.get("status")),
        "assignee": assignee,
        "reviewer": reviewer,
        "consulted": consulted,
        "informed": informed,
        "createdAt": created_at,
        "updatedAt": updated_at,
        "createdAtMs": created_ms,
        "updatedAtMs": updated_ms,
        "priority": str(task.get("priority") or "n/a"),
        "description": str(task.get("description") or ""),
        "prompt": str(task.get("details") or task.get("prompt") or ""),
        "files": files,
        "session": {
            "key": str(mapped_session_key or ""),
            "file": session_file_path,
            "active": session_active,
            "activeText": session_age_text,
            "source": source,
        },
        "dispatchRuns": dispatch_runs,
        "taskLog": task_logs,
        "stageTimeline": stage_timeline,
        "currentStage": C._status_to_stage(C._normalize_status(task.get("status"))),
        "isSubtask": tid in parent_by_child,
        "parentTaskId": parent_id,
        "breadcrumbs": breadcrumbs,
        "subtaskTree": task_tree,
        "dependencies": deps,
        "review": {
            "pending": review_pending or "n/a",
            "notes": review_notes,
        },
        "laneRuntime": lane_lines,
        "runOutcome": _task_outcome_scoreboard(tid, window_minutes=60) if not skip_sessions else {},
        "runs": _latest_runs(limit=12, task_id=tid) if not skip_sessions else [],
        "kicks": _latest_worker_kicks(limit=12, task_id=tid) if not skip_sessions else [],
        "allowedStatuses": C.ALLOWED_STATUS_LIST,
    }

def _task_outcome_scoreboard(task_id: int, window_minutes: int = 60) -> dict[str, Any]:
    from . import views as V  # late import to avoid circular dependency
    now_ms = C.utcnow_ms()
    since_ms = now_ms - max(1, int(window_minutes)) * 60 * 1000
    counts = {"done": 0, "blocked": 0, "continue": 0, "runtime_error": 0}
    blocker_reasons: dict[str, int] = {}
    total = 0

    try:
        rows = _iter_worker_run_rows()
        if not rows:
            return {"windowMinutes": window_minutes, "total": 0, "counts": counts, "topReasons": []}

        for obj in rows:
            run_at = int(obj.get('runAtMs') or 0)
            if run_at < since_ms:
                continue

            summary_txt = str(obj.get('summary') or '')
            selected_tid = V._parse_selected_task_id_from_summary(summary_txt)
            if selected_tid != int(task_id):
                continue

            total += 1

            if str(obj.get('status') or '') != 'ok':
                counts['runtime_error'] += 1
                continue

            env = V._parse_task_envelope_from_summary(summary_txt)
            if not isinstance(env, dict):
                counts['runtime_error'] += 1
                continue

            try:
                env_tid = int(env.get('taskId') or -1)
            except Exception:
                env_tid = -1
            if env_tid != int(task_id):
                counts['runtime_error'] += 1
                continue

            st = str(env.get('status') or '').strip().lower()
            if st in counts:
                counts[st] += 1
            else:
                counts['runtime_error'] += 1
                continue

            if st == 'blocked':
                reason = str(env.get('blocker') or '').strip() or str(env.get('reasonCode') or '').strip() or str(env.get('reason') or '').strip()
                reason_key = reason or 'blocked'
                blocker_reasons[reason_key] = blocker_reasons.get(reason_key, 0) + 1
    except Exception:
        pass

    top = sorted(blocker_reasons.items(), key=lambda kv: kv[1], reverse=True)[:5]
    return {
        "windowMinutes": window_minutes,
        "total": total,
        "counts": counts,
        "topReasons": [{"reason": k, "count": v} for k, v in top],
    }

def _task_looping_detector(task_id: int, window_minutes: int = 15, min_cycles: int = 5) -> dict[str, Any]:
    """Detect selected+continue churn loops from recent lane runtime events."""
    base: dict[str, Any] = {
        "taskId": None,
        "isLooping": False,
        "windowMinutes": int(window_minutes),
        "minCycles": int(min_cycles),
        "cycles": 0,
        "firstSeenMs": None,
        "firstSeenReason": None,
    }
    try:
        base["taskId"] = int(task_id)
        try:
            window_ms = max(1, int(window_minutes)) * 60 * 1000
        except Exception:
            window_ms = 15 * 60 * 1000
        try:
            need = max(1, int(min_cycles))
            base["minCycles"] = need
        except Exception:
            need = 5
            base["minCycles"] = 5

        threshold_ms = C.utcnow_ms() - window_ms
        rows: list[tuple[int, str, str, str]] = []
        for ln in _tail_lines(C.LANE_RUN_MAP, max_lines=50000):
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("taskId") or "") != str(task_id):
                continue

            try:
                ts_ms = int(obj.get("tsMs") or 0)
            except Exception:
                continue
            if ts_ms < threshold_ms:
                continue

            state = str(obj.get("state") or "").strip()
            if state not in {"selected", "worker_envelope"}:
                continue

            envelope_status = str(obj.get("envelopeStatus") or "").strip().lower()
            reason = str(obj.get("reason") or "").strip()
            rows.append((ts_ms, state, envelope_status, reason))

        if not rows:
            return base

        rows.sort(key=lambda row: row[0])

        selected_pending = 0
        cycles = 0
        reason_counts: dict[str, int] = {}
        first_seen_ms: int | None = None

        for ts_ms, state, envelope_status, reason in rows:
            if state == "selected":
                selected_pending += 1
                continue

            if state == "worker_envelope" and envelope_status == "continue":
                if selected_pending > 0:
                    cycles += 1
                    if cycles == need and first_seen_ms is None:
                        first_seen_ms = ts_ms
                    if reason:
                        reason_counts[reason] = reason_counts.get(reason, 0) + 1
            selected_pending = 0

        if not reason_counts:
            best_reason = None
        else:
            best_reason = max(reason_counts.items(), key=lambda item: (item[1], item[0]))[0]

        base.update(
            {
                "cycles": cycles,
                "firstSeenMs": first_seen_ms,
                "firstSeenReason": best_reason,
            }
        )

        if cycles >= need:
            base["isLooping"] = True

        return base
    except Exception:
        return base

def _task_time_progression(task_id: int, min_window_minutes: int = 20, max_window_minutes: int = 200) -> dict[str, Any]:
    task: dict[str, Any] | None = None
    try:
        task = find_task(load_tasks(), task_id)
    except Exception:
        task = None

    def _as_int(value: object) -> int | None:
        try:
            return int(value) if value is not None else None
        except Exception:
            return None

    started_ms = _as_int(task.get("startedAtMs")) if isinstance(task, dict) else None
    updated_ms = _as_int(task.get("updatedAtMs")) if isinstance(task, dict) else None
    completed_ms = _as_int(task.get("completedAtMs")) if isinstance(task, dict) else None
    task_status = str(task.get("status") or "").strip().lower() if isinstance(task, dict) else ""

    marker = f"| T{int(task_id)} |"
    minute_counts: dict[int, int] = {}
    first_log_ms: int | None = None
    last_log_ms: int | None = None
    last_terminal_transition_ms: int | None = None

    terminal_statuses = {"done", "blocked"}
    prev_status: str | None = None
    for ln in _tail_lines(C.TASK_LOG, max_lines=20000):
        if marker not in ln:
            continue
        ts_txt = ln.split(" | ", 1)[0].strip()
        ts_ms = C._parse_iso_utc_to_ms(ts_txt)
        if ts_ms is None:
            continue
        if first_log_ms is None or ts_ms < first_log_ms:
            first_log_ms = ts_ms
        if last_log_ms is None or ts_ms > last_log_ms:
            last_log_ms = ts_ms
        minute_ms = (ts_ms // 60000) * 60000
        minute_counts[minute_ms] = minute_counts.get(minute_ms, 0) + 1

        status_match = re.search(r"\|\s*status=([^|]+)\s*(?:\||$)", ln, re.IGNORECASE)
        if status_match:
            current_status = str(status_match.group(1)).strip().lower()
            if current_status in terminal_statuses and prev_status != current_status:
                if prev_status is not None:
                    if last_terminal_transition_ms is None or ts_ms > last_terminal_transition_ms:
                        last_terminal_transition_ms = ts_ms
            prev_status = current_status

    start_candidates = [v for v in (started_ms, first_log_ms) if isinstance(v, int)]
    last_candidates = [v for v in (updated_ms, completed_ms, last_log_ms, started_ms) if isinstance(v, int)]
    task_start_ms = min(start_candidates) if start_candidates else None
    task_last_ms = max(last_candidates) if last_candidates else None

    now_ms = C.utcnow_ms()
    if isinstance(task_start_ms, int):
        age_minutes = max(1, int((now_ms - task_start_ms) // 60000) + 1)
    else:
        age_minutes = int(max_window_minutes)

    min_w = max(1, int(min_window_minutes))
    max_w = max(min_w, int(max_window_minutes))
    window_minutes = max(min_w, min(max_w, age_minutes))
    window_span_ms = window_minutes * 60 * 1000

    # For terminal tasks, avoid showing unlimited time after completion/blocking.
    # Cap the right edge at terminal_ts + 100 minutes (or now, whichever is earlier).
    terminal_ms: int | None = None
    if task_status == "done":
        terminal_ms = completed_ms if isinstance(completed_ms, int) else updated_ms
    elif task_status == "blocked":
        terminal_ms = updated_ms

    if isinstance(terminal_ms, int):
        window_end_ms = min(now_ms, terminal_ms + (100 * 60 * 1000))
    else:
        window_end_ms = now_ms

    window_start_ms = window_end_ms - window_span_ms

    points = sorted(
        (ms, c)
        for ms, c in minute_counts.items()
        if window_start_ms <= ms <= window_end_ms
    )

    return {
        "taskStatus": task_status,
        "taskStartMs": task_start_ms,
        "taskLastMs": task_last_ms,
        "taskStartIso": C._format_ts_ms(task_start_ms) if task_start_ms is not None else "unknown",
        "taskLastIso": C._format_ts_ms(task_last_ms) if task_last_ms is not None else "unknown",
        "terminalTransitionMs": last_terminal_transition_ms,
        "terminalTransitionIso": C._format_ts_ms(last_terminal_transition_ms) if last_terminal_transition_ms is not None else "unknown",
        "windowStartMs": window_start_ms,
        "windowEndMs": window_end_ms,
        "windowStartIso": C._format_ts_ms(window_start_ms),
        "windowEndIso": C._format_ts_ms(window_end_ms),
        "windowMinutes": window_minutes,
        "activeMinutes": len(points),
        "totalEvents": sum(int(c) for _, c in points),
        "minuteCounts": points,
    }

def _build_task_relation_maps(tasks_payload: dict[str, Any] | None) -> tuple[dict[int, dict[str, Any]], dict[int, list[int]], dict[int, int]]:
    by_id: dict[int, dict[str, Any]] = {}
    children_by_parent: dict[int, list[int]] = {}
    parent_by_child: dict[int, int] = {}

    if not isinstance(tasks_payload, dict):
        return by_id, children_by_parent, parent_by_child

    tasks = _extract_tasks_list(tasks_payload)
    if not tasks:
        return by_id, children_by_parent, parent_by_child

    def add_edge(parent_id: int, child_id: int) -> None:
        if parent_id == child_id:
            return
        ch = children_by_parent.setdefault(parent_id, [])
        if child_id not in ch:
            ch.append(child_id)
        if child_id not in parent_by_child:
            parent_by_child[child_id] = parent_id

    for t in tasks:
        if isinstance(t, dict):
            tid = C._coerce_int(t.get("id"))
            if tid is not None:
                by_id[tid] = t

    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = C._coerce_int(t.get("id"))
        if tid is None:
            continue

        for key in ("subtasks", "splitTaskIds"):
            for cid in C._coerce_task_id_list(t.get(key)):
                add_edge(tid, cid)

        for parent_key in ("splitFromTaskId", "parentTaskId", "parentId"):
            pid = C._coerce_int(t.get(parent_key))
            if pid is not None:
                add_edge(pid, tid)

    return by_id, children_by_parent, parent_by_child

def _build_task_tree(task_id: int, by_id: dict[int, dict[str, Any]], children_by_parent: dict[int, list[int]], *, seen: set[int] | None = None) -> dict[str, Any]:
    if seen is None:
        seen = set()
    if task_id in seen:
        return {"id": task_id, "title": "(cycle)", "status": "blocked", "children": []}

    seen.add(task_id)
    task = by_id.get(task_id, {})
    children: list[dict[str, Any]] = []
    for cid in children_by_parent.get(task_id, []):
        cid_i = C._coerce_int(cid)
        if cid_i is None:
            continue
        children.append(_build_task_tree(cid_i, by_id, children_by_parent, seen=seen))
    seen.remove(task_id)

    return {
        "id": task_id,
        "title": str(task.get("title") or "").strip() or "(untitled)",
        "status": C._normalize_status(task.get("status") or "pending"),
        "children": children,
    }

def _build_task_breadcrumbs(task_id: int, parent_by_child: dict[int, int]) -> list[int]:
    chain = [task_id]
    seen: set[int] = {task_id}
    cur = task_id
    while True:
        p = parent_by_child.get(cur)
        if not isinstance(p, int) or p in seen:
            break
        chain.append(p)
        seen.add(p)
        cur = p
    chain.reverse()
    return chain

def _collect_files_for_task(task: dict[str, Any], log_entries: list[dict[str, Any]]) -> list[str]:
    files: list[str] = []
    for key in ("files", "modifiedFiles", "filesModified", "modified_files", "filePaths"):
        raw = task.get(key)
        if isinstance(raw, (list, tuple, set)):
            for v in raw:
                s = str(v or "").strip()
                if s and s not in files:
                    files.append(s)
        elif isinstance(raw, str):
            for s in re.split(r"[;,]", raw):
                s = s.strip()
                if s and s not in files:
                    files.append(s)

    for e in log_entries:
        raw = str(e.get("raw") or "")
        for m in re.finditer(r"(?:[\w./-]+\.(?:py|js|ts|tsx|jsx|json|yml|yaml|toml|md|sh|sol|rs|go|css|html|txt))", raw):
            p = m.group(0)
            if p and p not in files:
                files.append(p)

    return files

def _format_task_timestamp(value: Any) -> tuple[str, int | None]:
    if isinstance(value, (int, float)):
        iv = int(value)
        return C._format_ts_ms(iv), iv
    if isinstance(value, str):
        ms = C._parse_iso_utc_to_ms(value)
        if ms is not None:
            return C._format_ts_ms(ms), ms
        return value.strip(), None
    return "n/a", None

def _build_parent_acceptance_items(task_id: int, tasks_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if tasks_payload is None:
        tasks_payload = load_tasks()

    children = _load_parent_children(task_id, tasks_payload)
    payload: dict[str, Any] = {
        "isParent": len(children) > 0,
        "items": [],
        "children": children,
        "summary": {
            "mapping_present": False,
            "child_evidence_present": False,
            "parent_acceptance_merged": False,
        },
        "errors": [],
    }

    if not payload["isParent"]:
        return payload

    lines_parent = _task_log_lines(task_id, max_lines=8000)
    token = f"| T{int(task_id)} |"

    mapping_present = False
    for ln in lines_parent:
        if token in ln and ("taskmaster_spawn_prepared" in ln or "taskmaster_spawn" in ln or "mappedCount=" in ln):
            mapping_present = True
            break
    if not mapping_present and children:
        mapping_present = True

    child_ok: list[int] = []
    for child_id in children:
        if _task_is_done(child_id, tasks_payload):
            child_ok.append(child_id)

    child_evidence_present = bool(children) and len(child_ok) == len(children)

    parent_done_status = (_task_status_from_record(task_id, tasks_payload) or "").strip().lower() == "done"
    parent_acceptance_merged = bool(parent_done_status)
    for ln in lines_parent:
        low = ln.lower()
        if token in ln and ("auto_parent_done" in ln or "all split children done" in low or "parent acceptance" in low):
            parent_acceptance_merged = True
            break

    payload["summary"]["mapping_present"] = bool(mapping_present)
    payload["summary"]["child_evidence_present"] = bool(child_evidence_present)
    payload["summary"]["parent_acceptance_merged"] = bool(parent_acceptance_merged)

    payload["items"] = [
        {
            "label": "Mapping present",
            "status": "pass" if payload["summary"]["mapping_present"] else "fail",
            "details": (
                f"split tasks mapped in log + master task graph ({len(children)} children)"
                if mapping_present
                else "No taskmaster split mapping found for this parent task."
            ),
        },
        {
            "label": "Child evidence present",
            "status": "pass" if payload["summary"]["child_evidence_present"] else "fail",
            "details": f"{len(child_ok)} of {len(children)} child tasks have DONE evidence" if children else "N/A",
        },
        {
            "label": "Parent acceptance merged",
            "status": "pass" if payload["summary"]["parent_acceptance_merged"] else "fail",
            "details": ("Auto-parent completion detected (all split children done / auto_parent_done)"
                        if parent_acceptance_merged
                        else "No evidence of merged auto-acceptance yet."),
        },
    ]
    return payload

def _load_parent_children(task_id: int, tasks_payload: dict[str, Any] | None = None) -> list[int]:
    if tasks_payload is None:
        tasks_payload = load_tasks()

    out: list[int] = []
    if not isinstance(tasks_payload, dict):
        return out

    parent = find_task(tasks_payload, task_id)
    split_task_ids = parent.get("splitTaskIds") if isinstance(parent, dict) else None
    if isinstance(split_task_ids, list) and split_task_ids:
        for sid in split_task_ids:
            try:
                out.append(int(sid))
            except Exception:
                pass
        return sorted(set(out))

    for t in _extract_tasks_list(tasks_payload):
        if not isinstance(t, dict):
            continue

        pid = t.get("parentTaskId") or t.get("parentId")
        try:
            if int(pid) == int(task_id):
                cid = t.get("id")
                try:
                    out.append(int(cid))
                except Exception:
                    pass
        except Exception:
            continue
    return sorted(set(out))

def _task_status_from_record(task_id: int, tasks_payload: dict[str, Any] | None = None) -> str | None:
    if tasks_payload is None:
        tasks_payload = load_tasks() if task_id else {"master": {"tasks": []}}
    t = find_task(tasks_payload, task_id)
    if isinstance(t, dict):
        st = str(t.get("status") or "").strip().lower()
        if st:
            return st
    return None

def _task_is_done(task_id: int, tasks_payload: dict[str, Any] | None = None) -> bool:
    st = _task_status_from_record(task_id, tasks_payload)
    if st == "done":
        return True

    token = f"| T{int(task_id)} |"
    for ln in _task_log_lines(task_id, max_lines=6000):
        if token in ln and "status=done" in ln:
            return True
    return False

def _child_map_info(task_id: int) -> tuple[set[int], int, bool]:
    latest = _latest_task_spawn_prepared_entry(task_id)
    if not isinstance(latest, dict):
        return set(), 0, False

    mapped_ids: set[int] = set()
    for item in latest.get("mapped", []) if isinstance(latest, dict) else []:
        if isinstance(item, dict):
            try:
                mapped_ids.add(int(item.get("taskId")))
            except Exception:
                continue
        else:
            try:
                mapped_ids.add(int(item))
            except Exception:
                continue

    raw_mapped = latest.get("mappedCount")
    try:
        mapped_count = int(raw_mapped)
    except Exception:
        mapped_count = 0

    return mapped_ids, mapped_count, True

def _task_log_lines(task_id: int, max_lines: int = 4000) -> list[str]:
    token = f"| T{int(task_id)} |"
    out: list[str] = []
    for ln in _tail_lines(C.TASK_LOG, max_lines=max_lines):
        if token in ln:
            out.append(ln)
    return out

def _task_log_tail(task_id: int, *, max_lines: int = 4000) -> str:
    lines = _task_log_lines(task_id, max_lines=max_lines)
    if not lines:
        return "No task-log entries"
    return lines[-1]

def _task_log_excerpt(task_id: int, *, max_lines: int = 4000, max_chars: int = 240) -> str:
    ln = _task_log_tail(task_id, max_lines=max_lines)
    if ln == "No task-log entries":
        return ln

    msg: str
    parts = ln.split("|", 3)
    if len(parts) >= 4:
        msg = parts[3]
    elif len(parts) >= 3:
        msg = parts[2]
    else:
        msg = ln

    msg = msg.strip()
    if max_chars > 0 and len(msg) > max_chars:
        msg = msg[: max_chars - 1] + "…"
    return msg

def _collect_task_log_entries(task_id: int, *, max_lines: int = 3000, max_entries: int = 220) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ln in _task_log_lines(task_id, max_lines=max_lines):
        parsed = _parse_task_log_entry(task_id, ln)
        if parsed is None:
            continue
        rows.append(parsed)
    if max_entries > 0:
        rows = rows[-max_entries:]
    return rows

def _parse_task_log_entry(task_id: int, line: str) -> dict[str, Any] | None:
    txt = str(line or "").strip()
    if not txt:
        return None
    if not _contains_task_token(task_id, txt):
        return None

    ts_match = re.match(r"\s*-?\s*([^|]+?)\s*(?:UTC)?\s*\|", txt)
    ts_txt = ts_match.group(1).strip() if ts_match else ""
    ts_ms = None
    if ts_txt:
        ts_ms = C._parse_iso_utc_to_ms(ts_txt)
        if ts_ms is None and ts_txt.endswith("Z"):
            tmp = ts_txt[:-1]
            if re.search(r"[+-]\d{2}:\d{2}$", tmp):
                ts_ms = C._parse_iso_utc_to_ms(tmp)
            else:
                ts_ms = C._parse_iso_utc_to_ms(tmp + "+00:00")

    parts = [p.strip() for p in txt.split("|")]
    fields: dict[str, str] = {}
    for p in parts[1:]:
        m = C._TASK_LOG_KV_RE.match(p)
        if not m:
            continue
        key = str(m.group("k") or "").strip().lower().replace(" ", "_").replace("-", "_")
        fields[key] = str(m.group("v") or "").strip()

    action = fields.get("action", "").strip()
    if not action and len(parts) >= 3 and parts[2] and not C._TASK_LOG_KV_RE.match(parts[2]):
        action = parts[2].strip()

    status = fields.get("status", "").strip().lower()
    if not status:
        sm = re.search(r"status=([^|]+)", txt, re.I)
        if sm:
            status = str(sm.group(1)).strip().lower()

    note = fields.get("note", "").strip() or fields.get("comment", "").strip()
    if not note:
        for p in parts:
            t = p.strip()
            if t and "=" not in t and ":" not in t and not t.startswith("T") and t not in (parts[0] if parts else ""):
                note = t
                break
    if not note and action:
        note = action

    return {
        "raw": txt,
        "ts": ts_txt,
        "tsMs": ts_ms,
        "status": status,
        "action": action,
        "source": fields.get("source", "").strip(),
        "fromStatus": fields.get("from", "") or fields.get("from_status", ""),
        "toStatus": fields.get("to", "") or fields.get("to_status", ""),
        "message": note,
        "blocker": fields.get("blocker", "").strip(),
        "next": fields.get("next", "").strip(),
    }

def _contains_task_token(task_id: int, line: str) -> bool:
    tid = str(C._coerce_int(task_id))
    if not tid:
        return False
    return bool(re.search(rf"\bT{tid}\b", line) or re.search(rf"\btask\b[^|]*\b{tid}\b", line, re.I))



def _build_stage_timeline(task_status: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    prev_status = C._normalize_status(task_status)
    for e in entries:
        nxt = C._normalize_status(e.get("toStatus") or e.get("status") or "")
        if not nxt:
            continue
        row = {
            "fromStatus": prev_status,
            "toStatus": nxt,
            "fromStage": C._status_to_stage(prev_status),
            "toStage": C._status_to_stage(nxt),
            "ts": str(e.get("ts") or "n/a"),
            "action": str(e.get("action") or "").strip(),
            "source": str(e.get("source") or "").strip(),
            "message": str(e.get("message") or "").strip(),
        }
        if not out or out[-1]["toStatus"] != nxt:
            out.append(row)
        prev_status = nxt
    if not out:
        out.append(
            {
                "fromStatus": prev_status,
                "toStatus": prev_status,
                "fromStage": C._status_to_stage(prev_status),
                "toStage": C._status_to_stage(prev_status),
                "ts": "now",
                "action": "current",
                "source": "task_record",
                "message": "current status",
            }
        )
    return out

def _latest_task_run_map_entry(task_id: int, state: str) -> dict[str, Any] | None:
    """Return latest run-task-map row for task+state."""
    try:
        target = int(task_id)
    except Exception:
        return None

    for ln in reversed(_tail_lines(C.LANE_RUN_MAP, max_lines=50000)):
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if str(obj.get("state") or "") != str(state or ""):
            continue

        tid = None
        try:
            if obj.get("taskId") is not None:
                tid = int(obj.get("taskId"))
        except Exception:
            tid = None
        if tid is None:
            tid = _task_id_from_lane_path(str(obj.get("lanePath") or ""))
        if tid != target:
            continue

        return obj

    return None

def _latest_task_run_envelope(task_id: int) -> tuple[str | None, str | None, str | None, int | None]:
    """Resolve the latest worker_envelope linkage for a task from run_task_map.

    Returns (sessionKey, sessionFile, runId, tsMs).
    """
    obj = _latest_task_run_map_entry(int(task_id), "worker_envelope")
    if not isinstance(obj, dict):
        return None, None, None, None

    skey = str(obj.get("sessionKey") or "").strip()
    sid = str(obj.get("sessionId") or "").strip()
    if not skey and sid:
        worker_job_id = str(obj.get("workerJobId") or C.LEGACY_WORKER_JOB_ID).strip() or C.LEGACY_WORKER_JOB_ID
        skey = f"agent:overseer:cron:{worker_job_id}:run:{sid}"
    if not skey:
        return None, None, None, None

    sfile = str(C.ORCH_SESSIONS / f"{sid}.jsonl") if sid else ""
    if sfile and not Path(sfile).exists():
        sfile = ""

    run_id = str(obj.get("runId") or "").strip() or None
    ts_ms = None
    try:
        raw_ts = obj.get("tsMs")
        if raw_ts is not None:
            ts_ms = int(raw_ts)
    except Exception:
        ts_ms = None

    return skey, (sfile or None), run_id, ts_ms

def _latest_task_spawn_prepared_entry(task_id: int) -> dict[str, Any] | None:
    return _latest_task_run_map_entry(int(task_id), "taskmaster_spawn_prepared")

def _latest_task_session_from_run_map(task_id: int) -> tuple[str | None, str | None]:
    """Resolve the most recent worker session for a task from run_task_map worker_envelope rows.

    This was previously the task->session primary source and is still exposed here for compatibility.
    """
    skey, sfile, _, _ = _latest_task_run_envelope(task_id)
    return skey, sfile

def _agent_map_session(task_id: int) -> tuple[str | None, str | None]:
    """Resolve mapped session from agent_map for a task if present."""
    try:
        data = json.loads((C.ROOT / "data/task-dashboard/agent_map.json").read_text(encoding="utf-8"))
        ent = data.get(str(int(task_id))) if isinstance(data, dict) else None
        if not isinstance(ent, dict):
            return None, None
        skey = str(ent.get("sessionKey") or "").strip()
        sfile = str(ent.get("sessionFile") or "").strip()
        if (not skey or not sfile) and isinstance(ent.get("assignments"), list):
            arr = ent.get("assignments")
            if arr:
                last = arr[-1]
                if isinstance(last, dict):
                    if not skey:
                        skey = str(last.get("sessionKey") or "").strip()
                    if not sfile:
                        sfile = str(last.get("sessionFile") or "").strip()
        return (skey or None), (sfile or None)
    except Exception:
        return None, None

def _auto_resolve_task_session(task_id: int) -> tuple[str | None, str | None]:
    """Best-effort task->session resolver when agent_map is missing (for parent tasks)."""
    from . import actions as A  # late import to avoid circular dependency
    try:
        entries = _lane_run_entries(task_id, limit=30)
        if not entries:
            return None, None
        # Prefer selection/claim evidence; fallback to latest task evidence.
        preferred = {"claimed_started", "selected", "heartbeat"}
        candidates = [e for e in reversed(entries) if str(e.get("state") or "") in preferred]
        if not candidates:
            candidates = list(reversed(entries))
        marker = candidates[0]
        marker_ts = int(marker.get("tsMs") or 0)
    except Exception:
        return None, None

    try:
        rows = _iter_worker_run_rows()
        if not rows:
            return None, None
        best = None
        best_delta = None
        for obj in rows:
            run_at = int(obj.get('runAtMs') or 0)
            sid = str(obj.get('sessionId') or '').strip()
            skey = str(obj.get('sessionKey') or '').strip()
            if not sid and not skey:
                continue
            delta = abs(run_at - marker_ts)
            # Keep mappings local in time to avoid wrong old sessions.
            if delta > 45 * 60 * 1000:
                continue
            if best_delta is None or delta < best_delta:
                best_delta = delta
                best = obj
        if not best:
            return None, None
        sid = str(best.get('sessionId') or '').strip()
        skey = str(best.get('sessionKey') or '').strip()
        if not skey and sid:
            worker_job_id = str(best.get("workerJobId") or C.LEGACY_WORKER_JOB_ID).strip() or C.LEGACY_WORKER_JOB_ID
            skey = f"agent:overseer:cron:{worker_job_id}:run:{sid}"
        sfile = str(C.ORCH_SESSIONS / f"{sid}.jsonl") if sid else ''
        if sfile and not Path(sfile).exists():
            sfile = ''
        if not skey:
            return None, None
        A._append_agent_map_assignment(task_id, skey, sfile, label=f"T{int(task_id)} overseer-worker", agent_id="overseer")
        return skey, sfile or None
    except Exception:
        return None, None

def _read_agent_map_entry(task_id: int) -> dict[str, Any] | None:
    try:
        obj = json.loads((C.ROOT / "data/task-dashboard/agent_map.json").read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            return None
        ent = obj.get(str(task_id))
        return ent if isinstance(ent, dict) else None
    except Exception:
        return None

def load_session_tags() -> dict[str, Any]:
    if not C.SESS_TAGS.exists():
        return {}
    try:
        obj = json.loads(C.SESS_TAGS.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}

def memory_search(q: str, limit: int = 50) -> dict[str, Any]:
    qn = _norm_q(q)
    if not qn:
        return {"q": qn, "results": [], "totalFiles": 0}

    raw_limit = max(1, min(200, int(limit or 50)))
    results: list[dict[str, Any]] = []
    files = _iter_memory_markdown_files()
    terms: list[str] = []
    for raw_term in qn.split():
        t = re.sub(r"^\W+|\W+$", "", raw_term.lower())
        if t and t not in terms:
            terms.append(t)
    if not terms:
        return {"q": qn, "results": [], "totalFiles": len(files)}

    phrase = qn.lower()
    now_ms = C.utcnow_ms()

    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            mtime_ms = int(f.stat().st_mtime * 1000)
        except Exception:
            continue
        rel = str(f.relative_to(C.ROOT)) if f.is_absolute() else str(f)
        category = _memory_file_category(f)

        for idx, ln in enumerate(lines, start=1):
            low_line = (ln or "").lower()
            term_hit_counts: list[int] = []
            matched_terms = 0
            for term in terms:
                c = _count_occurrences(low_line, term)
                term_hit_counts.append(c)
                if c > 0:
                    matched_terms += 1

            phrase_hits = _count_occurrences(low_line, phrase) if phrase else 0
            if phrase_hits == 0 and not any(v > 0 for v in term_hit_counts):
                continue

            line_term_freq = sum(term_hit_counts)
            term_ratio = matched_terms / len(terms)
            is_heading = bool(re.match(r"^\s*#", ln or ""))

            # --- TF-IDF-lite scoring ---
            score = float(line_term_freq)
            score += term_ratio * 1.4
            if phrase_hits > 0:
                score += 1.8 + (phrase_hits - 1) * 0.3
            if is_heading:
                score += 0.9
            score += _memory_path_recency_bonus(mtime_ms, now_ms)

            start = max(1, idx - 1)
            end = min(len(lines), idx + 1)
            snippet = "\n".join(lines[start - 1 : end])[:420]
            snippet_low = snippet.lower()
            spans: list[tuple[int, int]] = []
            if phrase:
                spans.extend(_find_term_spans(snippet_low, phrase))
            for term in terms:
                spans.extend(_find_term_spans(snippet_low, term))
            spans = _merge_spans(spans)

            results.append({
                "kind": "memory",
                "ref": f"{rel}#L{idx}",
                "path": rel,
                "line": idx,
                "snippet": snippet,
                "category": category,
                "score": score,
                "highlights": [[int(s), int(e)] for s, e in spans],
            })

    results.sort(key=lambda x: (x.get("score", 0.0), x.get("line", 0)), reverse=True)

    if results:
        max_score = max(float(r.get("score", 0.0)) for r in results)
        if max_score <= 0:
            max_score = 1.0
        for r in results:
            r["score"] = min(1.0, float(r.get("score", 0.0)) / max_score)

    return {
        "q": qn,
        "results": results[:raw_limit],
        "totalFiles": len(files),
    }

def memory_status() -> dict[str, Any]:
    """Return aggregate status for the memory dashboard Phase 1."""
    files = _iter_memory_markdown_files()
    now_ms = C.utcnow_ms()
    total_lines = 0
    total_bytes = 0
    oldest_mtime = None
    newest_mtime = None
    file_list: list[dict[str, Any]] = []
    categories: dict[str, int] = {"daily_notes": 0, "long_term": 0, "specialized": 0, "state": 0}

    for f in files:
        try:
            st = f.stat()
            sz = st.st_size
            mtime_ms = int(st.st_mtime * 1000)
            lc = f.read_text(encoding="utf-8", errors="replace").count("\n") + 1
        except Exception:
            continue
        total_lines += lc
        total_bytes += sz
        if oldest_mtime is None or mtime_ms < oldest_mtime:
            oldest_mtime = mtime_ms
        if newest_mtime is None or mtime_ms > newest_mtime:
            newest_mtime = mtime_ms
        rel = str(f.relative_to(C.ROOT)) if f.is_absolute() else str(f)
        name = f.name
        # categorize
        cat = "specialized"
        if re.match(r"^\d{4}-\d{2}-\d{2}\.md$", name):
            cat = "daily_notes"
        elif name == "MEMORY.md":
            cat = "long_term"
        elif name == "TASK_SNAPSHOT.md":
            cat = "long_term"
        elif name.endswith(".json"):
            cat = "state"
        categories[cat] = categories.get(cat, 0) + 1
        file_list.append({
            "path": rel,
            "name": name,
            "category": cat,
            "lines": lc,
            "bytes": sz,
            "mtimeMs": mtime_ms,
        })

    # also scan for json state files in memory dir
    mem_dir = C.ROOT / "memory"
    json_files: list[dict[str, Any]] = []
    if mem_dir.is_dir():
        for jf in sorted(mem_dir.glob("*.json")):
            if not jf.is_file():
                continue
            try:
                jst = jf.stat()
                rel = str(jf.relative_to(C.ROOT))
                json_files.append({
                    "path": rel,
                    "name": jf.name,
                    "category": "state",
                    "lines": 0,
                    "bytes": jst.st_size,
                    "mtimeMs": int(jst.st_mtime * 1000),
                })
                categories["state"] = categories.get("state", 0) + 1
            except Exception:
                continue

    # capability health: check key files exist and are fresh
    health: list[dict[str, Any]] = []
    mem_md = C.ROOT / "MEMORY.md"
    if mem_md.is_file():
        try:
            age_h = (now_ms - int(mem_md.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "MEMORY.md", "status": "ok" if age_h < 72 else "stale", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "MEMORY.md", "status": "error", "ageHours": None})
    else:
        health.append({"name": "MEMORY.md", "status": "missing", "ageHours": None})

    snap = C.ROOT / "memory" / "TASK_SNAPSHOT.md"
    if snap.is_file():
        try:
            age_h = (now_ms - int(snap.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "TASK_SNAPSHOT.md", "status": "ok" if age_h < 168 else "stale", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "TASK_SNAPSHOT.md", "status": "error", "ageHours": None})
    else:
        health.append({"name": "TASK_SNAPSHOT.md", "status": "missing", "ageHours": None})

    # check today's daily note
    today_file = C.ROOT / "memory" / (datetime.now(timezone.utc).strftime("%Y-%m-%d") + ".md")
    if today_file.is_file():
        try:
            age_h = (now_ms - int(today_file.stat().st_mtime * 1000)) / 3_600_000
            health.append({"name": "daily_note_today", "status": "ok", "ageHours": round(age_h, 1)})
        except Exception:
            health.append({"name": "daily_note_today", "status": "error", "ageHours": None})
    else:
        health.append({"name": "daily_note_today", "status": "missing", "ageHours": None})

    return {
        "totalFiles": len(files) + len(json_files),
        "totalMarkdownFiles": len(files),
        "totalLines": total_lines,
        "totalBytes": total_bytes,
        "oldestMtimeMs": oldest_mtime,
        "newestMtimeMs": newest_mtime,
        "categories": categories,
        "health": health,
        "files": sorted(file_list + json_files, key=lambda x: x.get("mtimeMs", 0), reverse=True),
        "generatedAtMs": now_ms,
    }

def memory_file_read(rel_path: str) -> dict[str, Any]:
    """Read a single memory file by relative path, with path-traversal protection."""
    if not rel_path:
        return {"error": "empty path"}
    try:
        resolved = (C.ROOT / rel_path).resolve()
    except Exception as exc:
        return {"error": f"bad path: {exc}"}

    # Security: resolved path must be inside one of the allowed roots
    allowed_roots = [
        str((C.ROOT / "MEMORY.md").resolve()),
        str((C.ROOT / "memory").resolve()),
    ]
    if not any(
        str(resolved) == ar or str(resolved).startswith(ar + "/")
        for ar in allowed_roots
    ):
        return {"error": "access denied – path outside memory boundaries"}

    if not resolved.is_file():
        return {"error": f"file not found: {rel_path}"}

    try:
        text = resolved.read_text(encoding="utf-8", errors="replace")
        st = resolved.stat()
        return {
            "path": rel_path,
            "name": resolved.name,
            "content": text,
            "lines": text.count("\n") + 1,
            "bytes": st.st_size,
            "mtimeMs": int(st.st_mtime * 1000),
        }
    except Exception as exc:
        return {"error": f"read error: {exc}"}

def _iter_memory_markdown_files() -> list[Path]:
    files: list[Path] = []
    for p in C.MEMORY_FILES:
        if p.is_file() and p.suffix.lower() == ".md":
            files.append(p)
            continue
        if p.is_dir():
            for f in sorted(p.rglob("*.md")):
                if f.is_file():
                    files.append(f)
    return files

def _memory_file_category(path: Path) -> str:
    name = path.name
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.md", name):
        return "daily"
    if name in {"MEMORY.md", "TASK_SNAPSHOT.md"}:
        return "core"
    return "specialized"

def _find_term_spans(haystack: str, needle: str) -> list[tuple[int, int]]:
    if not needle:
        return []
    spans: list[tuple[int, int]] = []
    low_h = haystack.lower()
    low_n = needle.lower()
    start = 0
    step = max(1, len(low_n))
    while True:
        idx = low_h.find(low_n, start)
        if idx < 0:
            break
        spans.append((idx, idx + len(low_n)))
        start = idx + step
    return spans

def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    spans = sorted((tuple(map(int, s)) for s in spans if s and s[1] > s[0]), key=lambda x: x[0])
    merged: list[tuple[int, int]] = [spans[0]]
    for start, end in spans[1:]:
        cur_s, cur_e = merged[-1]
        if start <= cur_e:
            if end > cur_e:
                merged[-1] = (cur_s, end)
        else:
            merged.append((start, end))
    return merged

def _count_occurrences(haystack: str, needle: str) -> int:
    if not needle:
        return 0
    c = 0
    start = 0
    low_h = haystack.lower()
    low_n = needle.lower()
    step = max(1, len(low_n))
    while True:
        idx = low_h.find(low_n, start)
        if idx < 0:
            break
        c += 1
        start = idx + step
    return c

def _memory_path_recency_bonus(st_mtime_ms: int | None, now_ms: int) -> float:
    if st_mtime_ms is None:
        return 0.0
    age_ms = max(0.0, now_ms - st_mtime_ms)
    age_days = age_ms / 86_400_000
    # Newer notes get a mild boost; effect vanishes after ~90 days.
    return 0.15 * max(0.0, 1.0 - min(1.0, age_days / 90.0))

def global_search(q: str, limit: int = 30) -> dict[str, Any]:
    """Search across: tasks (state.json), TASK_LOG tail, and 5WHY incident chunks.

    This is intentionally simple and fast; it is not meant to be a full-text engine.
    """

    qn = _norm_q(q)
    if not qn:
        return {"q": qn, "results": []}

    results: list[dict[str, Any]] = []

    # Tasks: use exported dashboard state if present (cheap).
    st: dict[str, Any] = {}
    try:
        if C.STATE.exists():
            st = json.loads(C.STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}

    all_tasks = _extract_tasks_list(st) if st else []
    for t in all_tasks:
        if len(results) >= limit:
            break
        hay = f"T{t.get('id')} {t.get('title','')} {t.get('description','')} {t.get('details','')}"
        if _match(hay, qn):
            results.append(
                {
                    "kind": "task",
                    "ref": f"T{t.get('id')}",
                    "title": t.get("title") or "",
                    "snippet": (t.get("details") or t.get("description") or "")[:260],
                }
            )

    # TASK_LOG tail (bounded)
    for ln in _tail_lines(C.TASK_LOG, max_lines=1600):
        if len(results) >= limit:
            break
        if _match(ln, qn):
            results.append({"kind": "tasklog", "ref": "TASK_LOG", "title": "TASK_LOG.md", "snippet": ln[:360]})

    # 5WHY incident chunks (exported by scripts/5why_export_incidents.py)
    chunks = C.ROOT / "data/5why/incident_chunks.jsonl"
    if chunks.exists():
        try:
            with chunks.open("r", encoding="utf-8", errors="replace") as f:
                for raw in f:
                    if len(results) >= limit:
                        break
                    try:
                        obj = json.loads(raw)
                    except Exception:
                        continue
                    txt = obj.get("text") or ""
                    if _match(txt, qn) or _match(obj.get("title") or "", qn) or _match(obj.get("incidentId") or "", qn):
                        iid = obj.get("incidentId") or ""
                        title = obj.get("title") or ""
                        snippet = txt.strip().splitlines()[0:6]
                        results.append(
                            {
                                "kind": "5why",
                                "ref": iid,
                                "title": title,
                                "snippet": "\n".join(snippet)[:420],
                            }
                        )
        except Exception:
            pass

    return {"q": qn, "results": results}

def _norm_q(q: str) -> str:
    return re.sub(r"\s+", " ", (q or "").strip())

def _match(text: str, q: str) -> bool:
    if not q:
        return False
    return q.lower() in (text or "").lower()

def _tail_lines(path: Path, max_lines: int = 1200) -> list[str]:
    try:
        dq: deque[str] = deque(maxlen=max_lines)
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                dq.append(ln.rstrip("\n"))
        return list(dq)
    except Exception:
        return []

def build_export_payload(state: dict[str, Any], mode: str = "full") -> dict[str, Any]:
    """Build a stable dashboard export payload for external integrations.

    mode=full  -> include full state payload under `state`
    mode=tasks -> include only task rows + compact summary counters
    """
    tasks = state.get("tasks") or []
    summary = {
        "total": len(tasks),
        "pending": 0,
        "inProgress": 0,
        "blocked": 0,
        "stuck": 0,
        "backlog": 0,
        "review": 0,
        "done": 0,
    }
    for t in tasks:
        st = str(t.get("status") or "").strip().lower()
        if st == "pending":
            summary["pending"] += 1
        elif st == "in-progress":
            summary["inProgress"] += 1
        elif st == "blocked":
            summary["blocked"] += 1
        elif st == "stuck":
            summary["stuck"] += 1
        elif st == "backlog":
            summary["backlog"] += 1
        elif st == "review":
            summary["review"] += 1
        elif st == "done":
            summary["done"] += 1

    base: dict[str, Any] = {
        "generatedAt": C.utcnow_iso(),
        "mode": mode,
        "summary": summary,
    }

    if mode == "tasks":
        base["tasks"] = tasks
    else:
        base["state"] = state
    return base

def _coalesce_status(task: dict[str, Any]) -> str:
    if not isinstance(task, dict):
        return "pending"
    st = str(task.get("status") or "pending").strip().lower()
    if st:
        return st
    return "pending"

def _taskcore_status(task: dict[str, Any]) -> str:
    """Map taskcore phase/terminal/condition fields to a dashboard status string."""
    terminal = str(task.get("terminal") or "").strip().lower()
    if terminal == "done":
        return "done"
    if terminal in ("blocked", "failed"):
        return "blocked"
    if terminal == "canceled":
        return "done"
    phase = str(task.get("phase") or "").strip().lower()
    condition = str(task.get("condition") or "").strip().lower()
    if phase == "review":
        return "review"
    if phase == "execution" and condition == "active":
        return "in-progress"
    if phase == "execution":
        return "pending"
    # Fall through to legacy status field
    st = str(task.get("status") or "").strip().lower()
    if st:
        return C._normalize_status(st)
    return "pending"

def _build_workflows_payload(state_obj: dict[str, Any]) -> dict[str, Any]:
    """Build a list of task-tree workflows (root tasks with subtrees), sorted by root ID descending."""
    source_tasks = state_obj.get("tasks") if isinstance(state_obj, dict) else []
    if not isinstance(source_tasks, list):
        source_tasks = []

    task_by_id: dict[int, dict[str, Any]] = {}
    children_map: dict[int, list[int]] = {}
    child_ids: set[int] = set()

    for t in source_tasks:
        if not isinstance(t, dict):
            continue
        tid = C._safe_int(t.get("id"))
        if tid is None:
            continue
        task_by_id[tid] = t
        pid = C._safe_int(t.get("parentId") or t.get("parentTaskId"))
        if pid is not None:
            children_map.setdefault(pid, []).append(tid)
            child_ids.add(tid)

    def _count_descendants(tid: int, seen: set[int] | None = None) -> int:
        if seen is None:
            seen = set()
        if tid in seen:
            return 0
        seen.add(tid)
        kids = children_map.get(tid, [])
        return len(kids) + sum(_count_descendants(ch, seen) for ch in kids)

    def _count_by_status(tid: int, seen: set[int] | None = None) -> dict[str, int]:
        if seen is None:
            seen = set()
        if tid in seen:
            return {}
        seen.add(tid)
        counts: dict[str, int] = {}
        for ch in children_map.get(tid, []):
            ch_task = task_by_id.get(ch, {})
            st = _taskcore_status(ch_task)
            counts[st] = counts.get(st, 0) + 1
            for k, v in _count_by_status(ch, seen).items():
                counts[k] = counts.get(k, 0) + v
        return counts

    workflows = []
    for pid in sorted(children_map.keys(), reverse=True):
        if pid in child_ids:
            continue  # Not a root
        t = task_by_id.get(pid, {})
        desc_count = _count_descendants(pid)
        if desc_count == 0:
            continue
        status_counts = _count_by_status(pid)
        done_count = status_counts.get("done", 0)
        workflows.append({
            "rootId": pid,
            "title": str(t.get("title") or f"Task {pid}").strip(),
            "status": _taskcore_status(t),
            "priority": str(t.get("priority") or "medium"),
            "assignee": str(t.get("assignee") or ""),
            "descendants": desc_count,
            "done": done_count,
            "progress": round(done_count * 100.0 / desc_count, 1) if desc_count else 0.0,
            "statusCounts": status_counts,
        })

    return {
        "generatedAt": C.utcnow_iso(),
        "workflows": workflows,
    }

def _build_workstream_payload(state_obj: dict[str, Any]) -> dict[str, Any]:
    source_tasks = state_obj.get("tasks") if isinstance(state_obj, dict) else []
    if not isinstance(source_tasks, list):
        source_tasks = []

    master_index = _load_taskmaster_index()
    by_id: dict[int, dict[str, Any]] = {}

    for t in source_tasks:
        if not isinstance(t, dict):
            continue
        tid = C._safe_int(t.get("id"))
        if tid is None:
            continue
        merged = dict(t)
        master_task = master_index.get(tid)
        if isinstance(master_task, dict):
            if not isinstance(merged.get("metadata"), dict) and isinstance(master_task.get("metadata"), dict):
                merged["metadata"] = dict(master_task["metadata"])
            elif isinstance(merged.get("metadata"), dict) and isinstance(master_task.get("metadata"), dict):
                md = dict(merged.get("metadata") or {})
                for mk, mv in master_task.get("metadata", {}).items():
                    if mk not in md:
                        md[mk] = mv
                merged["metadata"] = md
            if "title" not in merged and master_task.get("title"):
                merged["title"] = master_task.get("title")
            if merged.get("status") in (None, "", "unknown") and master_task.get("status"):
                merged["status"] = master_task.get("status")
            if merged.get("priority") in (None, "") and master_task.get("priority"):
                merged["priority"] = master_task.get("priority")
        by_id[tid] = merged

    for tid, master_task in master_index.items():
        if not isinstance(master_task, dict):
            continue
        if tid in by_id:
            continue
        merged = {
            "id": tid,
            "title": master_task.get("title") or f"Task {tid}",
            "status": master_task.get("status") or "pending",
            "priority": master_task.get("priority") or "medium",
        }
        if isinstance(master_task.get("metadata"), dict):
            merged["metadata"] = dict(master_task.get("metadata"))
        by_id[tid] = merged

    groups: dict[str, list[dict[str, Any]]] = {key: [] for key in C.WORKSTREAM_ORDER}
    status_buckets = {
        "total": 0,
        "done": 0,
        "blocked": 0,
        "review": 0,
        "active": 0,
    }

    tasks = list(by_id.values())
    for task in tasks:
        if not isinstance(task, dict):
            continue
        metadata = task.get("metadata")
        ws_raw = task.get("metadataTriages") if isinstance(task, dict) else None
        if isinstance(metadata, dict):
            ws_raw = metadata.get("triageWave")
        workstream = C._normalize_workstream_name(ws_raw)
        groups.setdefault(workstream, [])
        groups[workstream].append(task)

        st = _coalesce_status(task)
        status_buckets["total"] += 1
        if st == "done":
            status_buckets["done"] += 1
        if st == "blocked":
            status_buckets["blocked"] += 1
        if st == "review":
            status_buckets["review"] += 1
        if st != "done":
            status_buckets["active"] += 1

    status_rank_map = {
        "in-progress": 0,
        "review": 1,
        "pending": 2,
        "backlog": 2,
        "stuck": 3,
        "blocked": 4,
        "done": 5,
    }
    priority_rank = {"high": 0, "medium": 1, "low": 2}

    rows = []
    for key in C.WORKSTREAM_ORDER:
        tasks_ws = groups.get(key, []) if isinstance(groups, dict) else []

        total = len(tasks_ws)
        status_counts: dict[str, int] = {}
        active_count = 0
        for t in tasks_ws:
            st = _coalesce_status(t)
            status_counts[st] = status_counts.get(st, 0) + 1
            if st != "done":
                active_count += 1
        done_count = status_counts.get("done", 0)
        blocked_count = status_counts.get("blocked", 0)
        review_count = status_counts.get("review", 0)

        def _next_candidate(task: dict[str, Any]) -> tuple[int, int, int]:
            task_status = _coalesce_status(task)
            if task_status == "done":
                return (99, 99, int(task.get("id") or 10**18))
            return (
                status_rank_map.get(task_status, 50),
                priority_rank.get(C._normalize_priority(task.get("priority")), 3),
                int(C._safe_int(task.get("id")) or 10**18)
            )

        sorted_ws = sorted(tasks_ws, key=lambda t: _next_candidate(t))
        next_up = None
        for t in sorted_ws:
            if _coalesce_status(t) != "done":
                next_up = {
                    "id": C._safe_int(t.get("id")),
                    "title": str(t.get("title") or f"Task {t.get('id')}").strip() or f"Task {t.get('id')}",
                    "status": _coalesce_status(t),
                    "priority": C._normalize_priority(t.get("priority")),
                }
                break

        milestones = []
        if total:
            for threshold in (25, 50, 75, 100):
                needed = (total * threshold + 99) // 100
                if done_count >= needed:
                    milestones.append(threshold)

        row = {
            "key": key,
            "label": C.WORKSTREAM_LABELS.get(key, key),
            "priority": C.WORKSTREAM_PRIORITY.get(key, 999),
            "total": total,
            "done": done_count,
            "active": active_count,
            "blocked": blocked_count,
            "review": review_count,
            "statusCounts": status_counts,
            "progress": round((done_count * 100.0 / total), 2) if total else 0.0,
            "nextUp": next_up,
            "milestones": milestones,
        }
        rows.append(row)

    attention_review = []
    attention_blocked = []
    attention_milestones: list[dict[str, Any]] = []

    for row in rows:
        for t in groups.get(row["key"], []):
            st = _coalesce_status(t)
            tid = C._safe_int(t.get("id"))
            if tid is None:
                continue
            item = {
                "id": tid,
                "title": str(t.get("title") or f"Task {tid}"),
                "workstream": row["key"],
            }
            if st == "review":
                attention_review.append(item)
            elif st == "blocked":
                b = str(t.get("blocker") or t.get("stuckReason") or "").strip()
                if b and b.lower() != "none":
                    item["blocker"] = b
                    attention_blocked.append(item)

        for threshold in row.get("milestones", []):
            if row["done"] > 0:
                attention_milestones.append({
                    "workstream": row["key"],
                    "label": row["label"],
                    "threshold": threshold,
                    "done": row["done"],
                    "total": row["total"],
                })

    if not attention_milestones:
        attention_milestones = []

    return {
        "generatedAt": C.utcnow_iso(),
        "statusBuckets": status_buckets,
        "streams": sorted(
            rows,
            key=lambda x: (int(x.get("priority", 999)), x.get("label", ""))
        ),
        "attention": {
            "reviewTasks": attention_review,
            "blockedWithBlocker": attention_blocked,
            "milestones": attention_milestones,
        },
    }

