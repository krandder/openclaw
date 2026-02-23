#!/usr/bin/env python3
"""Task worker run-contract guard (machine envelope).

Hard rule:
- Every finished worker run must include one final machine envelope line:
  TASK_ENVELOPE: {json}

This script:
- scans new worker cron runs,
- parses/validates envelopes from session logs,
- appends deterministic audit events,
- applies status-normalization from envelope,
- escalates repeated runtime contract failures,
- emits a force-kick hint for continue/pivot loops.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

STATE_DIR = Path(os.environ.get("OPENCLAW_STATE_DIR", "/home/ubuntu/.openclaw/workspace"))
ROOT = Path("/home/ubuntu/.openclaw/workspace")
JOBS_JSON = STATE_DIR / "cron" / "jobs.json"
LEGACY_WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"
RUNS_DIR = STATE_DIR / "cron" / "runs"
SESSIONS_DIR = Path("/home/ubuntu/.openclaw/agents/orchestrator/sessions")
SESSIONS_INDEX = SESSIONS_DIR / "sessions.json"
SESSION_RESET_BACKUP_DIR = ROOT / "data/lane-runtime/session-overflow-backups"
CONTEXT_OVERFLOW_MARKERS = (
    "context overflow",
    "context_length_exceeded",
    "input exceeds the context window",
)
STATE_JSON = ROOT / "data/lane-runtime/worker_envelope_guard_state.json"
RUN_MAP_JSONL = ROOT / "data/lane-runtime/run_task_map.jsonl"
TASKS_JSON = ROOT / ".taskmaster/tasks/tasks.json"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"
LEASES_JSON = ROOT / "data/lane-runtime/leases.json"

ALLOWED_STATUS = {"done", "blocked", "continue", "pivot"}
ALLOWED_BLOCKER_TYPES = {"runtime_transient", "runtime_hard", "policy", "human", "safe_mode"}
MAX_CONSEC_RUNTIME_ERRORS = 2
FORCE_KICK_WINDOW_MS = 3 * 60 * 1000

SELECTED_RE = re.compile(r"\bSELECTED_TASK:\s*T(\d+)\b", re.IGNORECASE)
ENVELOPE_RE = re.compile(r"TASK_ENVELOPE:\s*(\{.*\})", re.IGNORECASE)


def _configured_worker_ids() -> list[str]:
    raw = os.getenv("WORKER_JOB_IDS", "").strip()
    if not raw:
        raw = os.getenv("WORKER_KICK_JOB_IDS", "").strip()
    if not raw:
        return []
    out: list[str] = []
    for token in raw.replace(";", ",").split(","):
        jid = token.strip()
        if jid and jid not in out:
            out.append(jid)
    return out


def _worker_job_ids() -> list[str]:
    configured = _configured_worker_ids()
    if configured:
        return configured

    jobs = _read_json(JOBS_JSON, {})
    out: list[str] = []
    if isinstance(jobs, dict):
        for job in jobs.get("jobs", []):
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
    if LEGACY_WORKER_JOB_ID not in out:
        out.insert(0, LEGACY_WORKER_JOB_ID)
    return out


def _run_path_for_job(job_id: str) -> Path:
    return RUNS_DIR / f"{job_id}.jsonl"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append_run_map(evt: dict[str, Any]) -> None:
    try:
        RUN_MAP_JSONL.parent.mkdir(parents=True, exist_ok=True)
        with RUN_MAP_JSONL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(evt, ensure_ascii=False) + "\n")
    except Exception:
        return


def _append_task_log(
    *,
    task_id: int,
    action: str,
    evidence: str,
    status: str,
    blocker: str | None,
    next_step: str,
    run_id: str,
    reason_code: str,
) -> None:
    if not TASK_LOG_APPEND.exists() or task_id <= 0:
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
        "--status",
        status,
        "--run-id",
        run_id,
        "--lane-path",
        f"T{task_id}",
        "--reason-code",
        reason_code,
        "--phase",
        "contract_v2",
        "--next",
        next_step,
    ]
    if blocker:
        cmd.extend(["--blocker", blocker])
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def _load_tasks() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = _read_json(TASKS_JSON, {})
    tasks = (data.get("master") or {}).get("tasks") if isinstance(data, dict) else None
    if not isinstance(tasks, list):
        return data if isinstance(data, dict) else {}, []
    return data, tasks


def _save_tasks(data: dict[str, Any]) -> None:
    TASKS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _release_lane_lease(task_id: int) -> None:
    obj = _read_json(LEASES_JSON, {})
    items = obj.get("items") if isinstance(obj, dict) else None
    if not isinstance(items, list):
        return

    now_ms = _now_ms()
    lane = f"T{int(task_id)}"
    changed = False
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") != "active":
            continue
        lane_path = str(it.get("lanePath") or "")
        if lane_path != lane and not lane_path.startswith(lane + "/"):
            continue
        it["status"] = "released"
        it["releasedAtMs"] = now_ms
        it["expiresAtMs"] = now_ms
        changed = True

    if changed:
        LEASES_JSON.parent.mkdir(parents=True, exist_ok=True)
        LEASES_JSON.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _apply_task_status(
    task_id: int,
    outcome: str,
    blocker: str | None,
    reason: str,
    blocker_type: str | None = None,
    retry_after_sec: int | None = None,
) -> tuple[bool, str | None]:
    data, tasks = _load_tasks()
    if not tasks:
        return False, None

    now_ms = _now_ms()
    changed = False
    new_status: str | None = None

    for t in tasks:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue
        if tid != task_id:
            continue

        cur = str(t.get("status") or "")
        if outcome in {"continue", "pivot"}:
            if cur == "pending":
                t["status"] = "in-progress"
                t["updatedAtMs"] = now_ms
                if t.get("startedAtMs") is None:
                    t["startedAtMs"] = now_ms
                changed = True
            if t.get("blockerType") is not None and str(t.get("status") or cur or "") != "blocked":
                t.pop("blockerType", None)
                changed = True
            if isinstance(retry_after_sec, int) and retry_after_sec > 0:
                if int(t.get("retryAfterSec") or 0) != int(retry_after_sec):
                    t["retryAfterSec"] = int(retry_after_sec)
                    changed = True
            else:
                if t.get("retryAfterSec") is not None:
                    t.pop("retryAfterSec", None)
                    changed = True
            new_status = str(t.get("status") or cur or "in-progress")

        elif outcome == "blocked":
            # Operational blocks (host safe mode) should not rewrite task lifecycle.
            if (blocker or "").strip() == "safe_mode_critical":
                new_status = cur or "in-progress"
            else:
                if cur != "blocked":
                    t["status"] = "blocked"
                    t["updatedAtMs"] = now_ms
                    changed = True
                if blocker:
                    t["blocker"] = blocker
                    t["blockerDetails"] = reason[:300] if reason else blocker
                    changed = True
                bt = (str(blocker_type or "").strip().lower() or "runtime_hard")
                if bt not in ALLOWED_BLOCKER_TYPES:
                    bt = "runtime_hard"
                if str(t.get("blockerType") or "") != bt:
                    t["blockerType"] = bt
                    changed = True
                if isinstance(retry_after_sec, int) and retry_after_sec > 0:
                    if int(t.get("retryAfterSec") or 0) != int(retry_after_sec):
                        t["retryAfterSec"] = int(retry_after_sec)
                        changed = True
                _release_lane_lease(task_id)
                new_status = "blocked"

        elif outcome == "done":
            if cur != "done":
                t["status"] = "done"
                t["updatedAtMs"] = now_ms
                t["completedAtMs"] = now_ms
                changed = True
            elif t.get("completedAtMs") is None:
                t["completedAtMs"] = now_ms
                changed = True
            if t.get("retryAfterSec") is not None:
                t.pop("retryAfterSec", None)
                changed = True
            if t.get("blockerType") is not None:
                t.pop("blockerType", None)
                changed = True
            _release_lane_lease(task_id)
            new_status = "done"

        elif outcome == "runtime_error":
            new_status = cur or "in-progress"

        break

    if changed:
        _save_tasks(data)
    return changed, new_status


def _parse_task_from_tool_text(text: str) -> int | None:
    if not text:
        return None
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or not ln.startswith("{"):
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        task = obj.get("task")
        if isinstance(task, dict):
            try:
                return int(task.get("id"))
            except Exception:
                pass
        try:
            if isinstance(obj.get("id"), int):
                return int(obj["id"])
        except Exception:
            pass
    return None


def _parse_iso_to_ms(value: str | None) -> int | None:
    txt = str(value or "").strip()
    if not txt:
        return None
    try:
        if txt.endswith("Z"):
            txt = txt[:-1] + "+00:00"
        return int(dt.datetime.fromisoformat(txt).timestamp() * 1000)
    except Exception:
        return None


def _extract_contract_from_summary(summary: str) -> tuple[int | None, str | None]:
    txt = str(summary or "")
    selected_task: int | None = None
    envelope_raw: str | None = None

    m = SELECTED_RE.search(txt)
    if m:
        try:
            selected_task = int(m.group(1))
        except Exception:
            selected_task = None

    for ln in txt.splitlines():
        mm = ENVELOPE_RE.search(ln.strip())
        if mm:
            envelope_raw = mm.group(1).strip()

    return selected_task, envelope_raw


def _extract_session_contract(
    session_id: str,
    *,
    run_ts_ms: int | None = None,
    selected_hint: int | None = None,
    lookback_ms: int = 20 * 60 * 1000,
    lookahead_ms: int = 2 * 60 * 1000,
) -> dict[str, Any]:
    path = SESSIONS_DIR / f"{session_id}.jsonl"
    if not path.exists():
        return {"sessionExists": False, "selectedTaskId": None, "envelopeRaw": None}

    selected_task: int | None = None
    envelope_raw: str | None = None

    # Contract extraction is anchored to assistant envelope lines only.
    # ToolResult payloads can include unrelated picker shadows in the same
    # session and must not overwrite envelope/task pairing.
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        if not isinstance(obj, dict) or obj.get("type") != "message":
            continue

        msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        role = str(msg.get("role") or "")
        if role != "assistant":
            continue

        msg_ts = _parse_iso_to_ms(msg.get("timestamp") if isinstance(msg, dict) else None)
        if run_ts_ms is not None and isinstance(msg_ts, int):
            if msg_ts < int(run_ts_ms) - int(lookback_ms) or msg_ts > int(run_ts_ms) + int(lookahead_ms):
                continue

        content = msg.get("content")
        texts: list[str] = []
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            for it in content:
                if isinstance(it, dict):
                    txt = it.get("text")
                    if isinstance(txt, str):
                        texts.append(txt)

        for txt in texts:
            local_selected: int | None = None
            m = SELECTED_RE.search(txt)
            if m:
                try:
                    local_selected = int(m.group(1))
                except Exception:
                    local_selected = None

            local_envelope: str | None = None
            for line in txt.splitlines():
                mm = ENVELOPE_RE.search(line.strip())
                if mm:
                    local_envelope = mm.group(1).strip()

            if local_envelope is not None:
                env_task_id: int | None = None
                try:
                    env_obj = json.loads(local_envelope)
                    if isinstance(env_obj, dict) and env_obj.get("taskId") is not None:
                        env_task_id = int(env_obj.get("taskId"))
                except Exception:
                    env_task_id = None

                if selected_hint is not None:
                    hint = int(selected_hint)
                    if local_selected != hint and env_task_id != hint:
                        continue

                envelope_raw = local_envelope
                selected_task = local_selected if local_selected is not None else env_task_id
                if selected_task is None and selected_hint is not None:
                    selected_task = int(selected_hint)

    return {
        "sessionExists": True,
        "selectedTaskId": selected_task,
        "envelopeRaw": envelope_raw,
    }


def _is_context_overflow_summary(summary: str) -> bool:
    s = (summary or "").lower()
    return any(marker in s for marker in CONTEXT_OVERFLOW_MARKERS)


def _truncate_summary(summary: str, limit: int = 400) -> str:
    s = str(summary or "").strip()
    if len(s) <= limit:
        return s
    return s[: max(0, limit - 3)] + "..."


def _summarize_error_tag(summary: str, provider: str | None, model: str | None) -> str | None:
    s = str(summary or "").lower()
    prov = str(provider or "").strip().lower() or None
    mod = str(model or "").strip().lower() or None

    if "404 status code (no body)" in s:
        if prov:
            return f"http_404_no_body:{prov}"
        return "http_404_no_body"

    if "telegram" in s and "404" in s:
        return "telegram_http_404"

    if "status code" in s and "404" in s:
        if prov:
            return f"http_404:{prov}"
        return "http_404"

    if "rate_limit" in s or "rate limit" in s:
        if prov:
            return f"rate_limit:{prov}"
        return "rate_limit"

    if "context overflow" in s or "context_length_exceeded" in s:
        if mod:
            return f"context_overflow:{mod}"
        return "context_overflow"

    return None



def _reset_overflowed_session(*, session_id: str, session_key: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "ok": False,
        "sessionId": session_id,
        "sessionKey": session_key,
        "logTruncated": False,
        "indexKeysRemoved": 0,
        "details": "",
    }
    sid = str(session_id or "").strip()
    skey = str(session_key or "").strip()
    if not sid:
        info["details"] = "missing_session_id"
        return info

    session_path = SESSIONS_DIR / f"{sid}.jsonl"
    if session_path.exists():
        try:
            tail_lines = session_path.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
            SESSION_RESET_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            backup_path = SESSION_RESET_BACKUP_DIR / f"{sid}.{_now_ms()}.tail.jsonl"
            backup_body = "\n".join(tail_lines)
            if backup_body:
                backup_body += "\n"
            backup_path.write_text(backup_body, encoding="utf-8")
            info["backupPath"] = str(backup_path)
        except Exception:
            pass
        try:
            session_path.write_text("", encoding="utf-8")
            info["logTruncated"] = True
        except Exception as exc:
            info["logError"] = type(exc).__name__

    sessions_index = _read_json(SESSIONS_INDEX, {})
    removed_keys: list[str] = []
    if isinstance(sessions_index, dict):
        keys_to_drop: set[str] = set()
        if skey:
            keys_to_drop.add(skey)
            if ":run:" in skey:
                keys_to_drop.add(skey.split(":run:", 1)[0])
        for key, value in sessions_index.items():
            if not isinstance(key, str):
                continue
            if isinstance(value, dict) and str(value.get("sessionId") or "").strip() == sid:
                keys_to_drop.add(key)
        for key in sorted(keys_to_drop):
            if key in sessions_index:
                sessions_index.pop(key, None)
                removed_keys.append(key)
        if removed_keys:
            try:
                SESSIONS_INDEX.write_text(
                    json.dumps(sessions_index, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                info["indexKeysRemoved"] = len(removed_keys)
                info["removedKeysSample"] = removed_keys[:4]
            except Exception as exc:
                info["indexWriteError"] = type(exc).__name__

    info["ok"] = bool(info.get("logTruncated") or int(info.get("indexKeysRemoved") or 0) > 0)
    if info["ok"]:
        info["details"] = "session_reset_applied"
    elif session_path.exists():
        info["details"] = "session_reset_noop"
    else:
        info["details"] = "session_file_missing"
    return info


def _validate_envelope(*, envelope_raw: str | None, selected_task_id: int | None, duration_ms: int, max_run_ms: int) -> dict[str, Any]:
    if not envelope_raw:
        return {
            "outcome": "runtime_error",
            "reason": "missing_envelope",
            "taskId": selected_task_id,
            "summary": "Missing TASK_ENVELOPE line.",
            "next": "Emit TASK_ENVELOPE on every run.",
            "blocker": "worker_contract_missing_envelope",
            "envelope": None,
        }

    try:
        env = json.loads(envelope_raw)
    except Exception:
        return {
            "outcome": "runtime_error",
            "reason": "invalid_envelope_json",
            "taskId": selected_task_id,
            "summary": "TASK_ENVELOPE is not valid JSON.",
            "next": "Return one-line JSON after TASK_ENVELOPE:.",
            "blocker": "worker_contract_invalid_envelope",
            "envelope": None,
        }

    if not isinstance(env, dict):
        return {
            "outcome": "runtime_error",
            "reason": "invalid_envelope_shape",
            "taskId": selected_task_id,
            "summary": "TASK_ENVELOPE must be a JSON object.",
            "next": "Use object envelope with required keys.",
            "blocker": "worker_contract_invalid_envelope",
            "envelope": None,
        }

    status = str(env.get("status") or "").strip().lower()
    reason_code = str(env.get("reasonCode") or env.get("reason") or "").strip()
    summary = str(env.get("summary") or "").strip() or "No summary provided."
    next_step = str(env.get("next") or env.get("nextStep") or "").strip() or "Continue deterministic next step."
    blocker = str(env.get("blocker") or "").strip() or None
    blocker_type = str(env.get("blockerType") or "").strip().lower() or None
    retry_after_sec = None
    try:
        if env.get("retryAfterSec") is not None:
            retry_after_sec = int(env.get("retryAfterSec"))
    except Exception:
        retry_after_sec = None
    if isinstance(retry_after_sec, int):
        if retry_after_sec <= 0:
            retry_after_sec = None
        elif retry_after_sec > 86400:
            retry_after_sec = 86400

    task_id: int | None = None
    try:
        if env.get("taskId") is not None:
            task_id = int(env.get("taskId"))
    except Exception:
        task_id = None
    if task_id is None:
        task_id = selected_task_id

    if blocker_type and blocker_type not in ALLOWED_BLOCKER_TYPES:
        return {
            "outcome": "runtime_error",
            "reason": "invalid_blocker_type",
            "taskId": task_id,
            "summary": f"Invalid blockerType: {blocker_type}.",
            "next": "Use blockerType runtime_transient|runtime_hard|policy|human|safe_mode.",
            "blocker": "worker_contract_invalid_blocker_type",
            "envelope": env,
        }

    if status not in ALLOWED_STATUS:
        return {
            "outcome": "runtime_error",
            "reason": "invalid_status",
            "taskId": task_id,
            "summary": f"Invalid envelope status: {status or '<missing>'}.",
            "next": "Use status done|blocked|continue|pivot.",
            "blocker": "worker_contract_invalid_status",
            "envelope": env,
        }

    if selected_task_id and task_id and int(selected_task_id) != int(task_id):
        return {
            "outcome": "runtime_error",
            "reason": "task_id_mismatch",
            "taskId": int(selected_task_id),
            "summary": f"Envelope taskId={task_id} mismatches selected task {selected_task_id}.",
            "next": "Ensure envelope taskId matches selected task.",
            "blocker": "worker_contract_task_mismatch",
            "envelope": env,
        }

    if status == "blocked" and not blocker:
        blocker = "unspecified_blocker"
    if status == "blocked" and not blocker_type:
        blocker_type = "runtime_hard"
    if status in {"continue", "pivot"} and blocker and not blocker_type:
        blocker_type = "runtime_transient"

    if duration_ms > max_run_ms:
        return {
            "outcome": "runtime_error",
            "reason": "run_budget_exceeded_8m",
            "taskId": task_id,
            "summary": f"Run duration {duration_ms}ms exceeded max {max_run_ms}ms.",
            "next": "Split work into smaller steps and return envelope under 8 minutes.",
            "blocker": "run_budget_exceeded_8m",
            "envelope": env,
        }

    return {
        "outcome": status,
        "reason": reason_code or status,
        "taskId": task_id,
        "summary": summary,
        "next": next_step,
        "blocker": blocker,
        "blockerType": blocker_type,
        "retryAfterSec": retry_after_sec,
        "envelope": env,
    }


def _new_finished_runs(last_ts_by_job: dict[str, int], max_items: int, worker_job_ids: list[str]) -> list[dict[str, Any]]:
    window_sec_raw = os.getenv("WORKER_ENVELOPE_HISTORY_WINDOW_SEC", str(6 * 3600)).strip()
    try:
        window_sec = max(600, int(window_sec_raw))
    except Exception:
        window_sec = 6 * 3600
    cutoff_ts = _now_ms() - window_sec * 1000

    out: list[dict[str, Any]] = []
    for job_id in worker_job_ids:
        last_ts = int(last_ts_by_job.get(job_id) or 0)
        run_path = _run_path_for_job(job_id)
        if not run_path.exists():
            continue
        for ln in run_path.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if str(obj.get("action") or "") != "finished":
                continue
            ts = obj.get("ts")
            try:
                ts_i = int(ts)
            except Exception:
                continue
            if ts_i < cutoff_ts:
                continue
            if ts_i <= last_ts:
                continue
            obj["ts"] = ts_i
            obj["workerJobId"] = job_id
            out.append(obj)

    out.sort(key=lambda x: int(x.get("ts") or 0))
    if max_items > 0:
        out = out[:max_items]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate task worker TASK_ENVELOPE contract")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON summary")
    ap.add_argument("--max-run-sec", type=int, default=8 * 60)
    ap.add_argument("--max-items", type=int, default=30)
    args = ap.parse_args()

    max_run_ms = max(1, int(args.max_run_sec)) * 1000
    state = _read_json(
        STATE_JSON,
        {
            "lastProcessedTs": 0,
            "lastProcessedTsByJob": {},
            "runtimeErrorsByTask": {},
            "forceKickUntilMs": 0,
            "forceKickReason": "",
            "lastOutcome": "",
            "execSeq": 0,
            "workerJobIds": [],
        },
    )
    if not isinstance(state, dict):
        state = {
            "lastProcessedTs": 0,
            "lastProcessedTsByJob": {},
            "runtimeErrorsByTask": {},
            "forceKickUntilMs": 0,
            "forceKickReason": "",
            "lastOutcome": "",
            "execSeq": 0,
            "workerJobIds": [],
        }

    worker_job_ids = _worker_job_ids()
    last_ts_by_job_raw = state.get("lastProcessedTsByJob")
    if not isinstance(last_ts_by_job_raw, dict):
        last_ts_by_job_raw = {}
    last_ts_fallback = int(state.get("lastProcessedTs") or 0)
    last_ts_by_job: dict[str, int] = {}
    for job_id in worker_job_ids:
        raw = last_ts_by_job_raw.get(job_id)
        try:
            last_ts_by_job[job_id] = int(raw) if raw is not None else last_ts_fallback
        except Exception:
            last_ts_by_job[job_id] = last_ts_fallback
    runs = _new_finished_runs(last_ts_by_job=last_ts_by_job, max_items=int(args.max_items), worker_job_ids=worker_job_ids)

    last_ts = max(last_ts_by_job.values(), default=0)

    runtime_errors = state.get("runtimeErrorsByTask")
    if not isinstance(runtime_errors, dict):
        runtime_errors = {}

    try:
        exec_seq = int(state.get("execSeq") or 0)
    except Exception:
        exec_seq = 0
    if exec_seq < 0:
        exec_seq = 0

    apply_window_raw = os.getenv("WORKER_ENVELOPE_APPLY_WINDOW_SEC", str(30 * 60)).strip()
    try:
        apply_window_sec = max(120, int(apply_window_raw))
    except Exception:
        apply_window_sec = 30 * 60
    apply_cutoff_ms = _now_ms() - apply_window_sec * 1000

    processed = 0
    force_until = int(state.get("forceKickUntilMs") or 0)
    force_reason = str(state.get("forceKickReason") or "")
    outcomes: list[str] = []
    last_exec_id = ""

    for run in runs:
        processed += 1
        worker_job_id = str(run.get("workerJobId") or LEGACY_WORKER_JOB_ID).strip() or LEGACY_WORKER_JOB_ID
        ts_ms = int(run.get("ts") or _now_ms())
        duration_ms = int(run.get("durationMs") or 0)
        session_id = str(run.get("sessionId") or "").strip()
        session_key = str(run.get("sessionKey") or "").strip()
        run_id = f"cronrun:{worker_job_id}:{session_id or ts_ms}"

        run_summary = str(run.get("summary") or "")
        run_provider = str(run.get("provider") or "").strip() or None
        run_model = str(run.get("model") or "").strip() or None
        summary_tag = _summarize_error_tag(run_summary, run_provider, run_model)
        run_summary_trim = _truncate_summary(run_summary)
        context_overflow = _is_context_overflow_summary(run_summary)
        selected_task_id, envelope_raw = _extract_contract_from_summary(run_summary)

        if context_overflow:
            reset_info = _reset_overflowed_session(session_id=session_id, session_key=session_key)
            overflow_reason = "context_overflow_session_reset" if bool(reset_info.get("ok")) else "context_overflow_reset_failed"
            reset_summary = "Detected model context overflow in isolated worker session; reset session state and forcing fresh retry."
            details = str(reset_info.get("details") or "").strip()
            if details:
                reset_summary = f"{reset_summary} ({details})"

            _append_run_map(
                {
                    "tsMs": _now_ms(),
                    "workerJobId": worker_job_id,
                    "runId": run_id,
                    "sessionId": session_id,
                    "sessionKey": session_key,
                    "state": "worker_session_reset",
                    "source": "task_worker_envelope_guard",
                    "reason": overflow_reason,
                    "reset": reset_info,
                }
            )

            result = {
                "outcome": "pivot",
                "reason": overflow_reason,
                "taskId": None,
                "summary": reset_summary,
                "next": "Retry the worker cycle in a fresh isolated session.",
                "blocker": None,
                "envelope": None,
            }
        else:
            if session_id and (envelope_raw is None):
                session_info = _extract_session_contract(
                    session_id,
                    run_ts_ms=ts_ms,
                    selected_hint=selected_task_id,
                )
                if selected_task_id is None:
                    selected_task_id = session_info.get("selectedTaskId")
                if envelope_raw is None:
                    envelope_raw = session_info.get("envelopeRaw")

            result = _validate_envelope(
                envelope_raw=envelope_raw,
                selected_task_id=selected_task_id,
                duration_ms=duration_ms,
                max_run_ms=max_run_ms,
            )

        outcome = str(result.get("outcome") or "runtime_error")
        reason = str(result.get("reason") or outcome)
        summary = str(result.get("summary") or "")
        next_step = str(result.get("next") or "Continue.")
        blocker = result.get("blocker")
        blocker_type = str(result.get("blockerType") or "").strip().lower() or None
        retry_after_sec = result.get("retryAfterSec")
        try:
            task_id = int(result.get("taskId")) if result.get("taskId") is not None else None
        except Exception:
            task_id = None

        fresh_run = ts_ms >= apply_cutoff_ms

        # Apply deterministic status normalization for valid envelope outcomes on fresh runs only.
        status_for_log = "in-progress"
        if task_id and outcome in ALLOWED_STATUS and fresh_run:
            _, effective = _apply_task_status(
                task_id,
                outcome,
                blocker if isinstance(blocker, str) else None,
                reason,
                blocker_type=blocker_type,
                retry_after_sec=(int(retry_after_sec) if isinstance(retry_after_sec, int) else None),
            )
            if effective:
                status_for_log = effective
            elif outcome == "done":
                status_for_log = "done"
            elif outcome == "blocked":
                status_for_log = "blocked"

        # Runtime-error escalation: block after repeated contract failures on fresh runs only.
        escalated = False
        if task_id and task_id > 0 and fresh_run:
            key = str(task_id)
            if outcome == "runtime_error":
                # Do not "give up" a task on contract identity mismatches.
                # Keep it runnable and force a quick retry instead.
                if reason == "task_id_mismatch":
                    runtime_errors[key] = {"count": 0, "lastReason": reason, "lastTs": ts_ms}
                else:
                    entry = runtime_errors.get(key) if isinstance(runtime_errors.get(key), dict) else {}
                    count = int(entry.get("count") or 0) + 1
                    runtime_errors[key] = {"count": count, "lastReason": reason, "lastTs": ts_ms}
                    if count >= MAX_CONSEC_RUNTIME_ERRORS:
                        _apply_task_status(
                            task_id,
                            "blocked",
                            "worker_contract_runtime_error",
                            reason,
                            blocker_type="runtime_hard",
                        )
                        escalated = True
                        outcome = "blocked"
                        reason = "runtime_error_escalated"
                        summary = "Repeated runtime contract failures escalated to blocked."
                        next_step = "Fix worker prompt/contract, then unblock task."
                        blocker = "worker_contract_runtime_error"
                        blocker_type = "runtime_hard"
                        status_for_log = "blocked"
            else:
                runtime_errors[key] = {"count": 0, "lastReason": outcome, "lastTs": ts_ms}


        lane_path = f"T{task_id}" if task_id and task_id > 0 else ""
        run_at_ms_raw = run.get("runAtMs")
        try:
            run_at_ms = int(run_at_ms_raw) if run_at_ms_raw is not None else ts_ms
        except Exception:
            run_at_ms = ts_ms

        exec_seq += 1
        exec_id = f"{worker_job_id}:{run_at_ms}:{exec_seq}"
        last_exec_id = exec_id

        _append_run_map(
            {
                "tsMs": _now_ms(),
                "workerJobId": worker_job_id,
                "runId": run_id,
                "runAtMs": run_at_ms,
                "execSeq": exec_seq,
                "execId": exec_id,
                "sessionId": session_id,
                "sessionKey": session_key,
                "taskId": task_id,
                "lanePath": lane_path,
                "state": "worker_envelope",
                "source": "task_worker_envelope_guard",
                "envelopeStatus": outcome,
                "reason": reason,
                "blockerType": blocker_type,
                "retryAfterSec": (int(retry_after_sec) if isinstance(retry_after_sec, int) else None),
                "durationMs": duration_ms,
                "maxRunMs": max_run_ms,
                "escalated": escalated,
                "freshRun": fresh_run,
                "runSummary": run_summary_trim,
                "runProvider": run_provider,
                "runModel": run_model,
                "summaryTag": summary_tag,
            }
        )

        if task_id and task_id > 0 and fresh_run:
            action = f"worker_envelope_{outcome}"
            reason_for_log = reason[:64]
            if blocker_type:
                reason_for_log = (f"{reason_for_log}:{blocker_type}")[:64]
            next_for_log = next_step
            if isinstance(retry_after_sec, int) and retry_after_sec > 0:
                next_for_log = f"{next_for_log} (retryAfterSec={int(retry_after_sec)})"
            evidence_for_log = summary
            if blocker_type:
                evidence_for_log = f"[{blocker_type}] {evidence_for_log}"
            _append_task_log(
                task_id=task_id,
                action=action,
                evidence=evidence_for_log[:900],
                status=status_for_log,
                blocker=(str(blocker) if blocker else None),
                next_step=next_for_log[:200],
                run_id=run_id,
                reason_code=reason_for_log,
            )

        if outcome in {"continue", "pivot"}:
            force_until = max(force_until, _now_ms() + FORCE_KICK_WINDOW_MS)
            force_reason = outcome
        elif outcome == "runtime_error":
            # one quick retry to recover from transient contract misses
            force_until = max(force_until, _now_ms() + 60_000)
            force_reason = "runtime_error_retry"

        outcomes.append(outcome)
        last_ts = max(last_ts, ts_ms)
        prev_job_ts = int(last_ts_by_job.get(worker_job_id) or 0)
        if ts_ms > prev_job_ts:
            last_ts_by_job[worker_job_id] = ts_ms

    # Expire stale force-kick hints.
    now_ms = _now_ms()
    if force_until < now_ms:
        force_until = 0
        force_reason = ""

    state["lastProcessedTs"] = int(last_ts)
    state["lastProcessedTsByJob"] = {k: int(v) for k, v in last_ts_by_job.items()}
    state["runtimeErrorsByTask"] = runtime_errors
    state["forceKickUntilMs"] = int(force_until)
    state["forceKickReason"] = force_reason
    state["lastOutcome"] = outcomes[-1] if outcomes else str(state.get("lastOutcome") or "")
    state["execSeq"] = int(exec_seq)
    state["workerJobIds"] = worker_job_ids
    _write_json(STATE_JSON, state)

    force_kick = force_until > now_ms
    summary = {
        "ok": True,
        "processed": processed,
        "lastProcessedTs": int(last_ts),
        "lastProcessedTsByJob": {k: int(v) for k, v in last_ts_by_job.items()},
        "workerJobIds": worker_job_ids,
        "forceKick": force_kick,
        "forceReason": force_reason,
        "forceKickUntilMs": int(force_until),
        "outcomes": outcomes,
        "lastExecSeq": int(exec_seq),
        "lastExecId": last_exec_id,
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    else:
        if processed == 0:
            print("NO_REPLY")
        else:
            print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
