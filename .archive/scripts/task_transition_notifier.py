#!/usr/bin/env python3
"""Notify task status transitions (deterministic; no LLM)."""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WORKSPACE = Path("/home/ubuntu/.openclaw/workspace")
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
STATE_PATH = WORKSPACE / "data" / "notify" / "task_state.json"
EVENTS_PATH = WORKSPACE / "data" / "notify" / "task_notify_events.jsonl"
PARENT_AUTOCLOSE = WORKSPACE / "scripts" / "task_parent_autoclose.py"

DEDUPE_KINDS = {"BLOCKED", "STUCK"}
DEFAULT_DEDUPE_WINDOW_SEC = 20 * 60


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_epoch() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(*, tasks: dict[str, str], recent: dict[str, int]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps({"ts": utc_now(), "tasks": tasks, "recent": recent}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def log_event(evt: dict[str, Any]) -> None:
    EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with EVENTS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(evt, ensure_ascii=False) + "\n")


def send(channel: str, target: str, text: str) -> tuple[bool, str]:
    cmd = [
        "/usr/local/bin/openclaw",
        "message",
        "send",
        "--channel",
        channel,
        "--target",
        str(target),
        "--message",
        text,
    ]
    proc = subprocess.run(cmd, check=False, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = (proc.stdout or "").strip()
    return (proc.returncode == 0, out[:400])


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


def transition_kind(old: str, new: str) -> str | None:
    if old == "pending" and new == "in-progress":
        return "START"
    if old == "in-progress" and new == "done":
        return "DONE"
    if old != "blocked" and new == "blocked":
        return "BLOCKED"
    if old != "stuck" and new == "stuck":
        return "STUCK"
    return None


def _clean_text(value: Any) -> str:
    txt = str(value or "").strip()
    if txt.lower() in {"", "none", "null", "n/a"}:
        return ""
    return txt


def _is_noisy_reason(txt: str) -> bool:
    low = txt.lower()
    noisy_tokens = (
        "traceback",
        "missing required parameter",
        "error:",
        "exception",
        "stack trace",
        "tool call",
        "edit:",
    )
    if any(tok in low for tok in noisy_tokens):
        return True
    if "\n" in txt or len(txt) > 180:
        return True
    return False


def blocked_reason(task: dict[str, Any]) -> tuple[str, str]:
    """Return (user_safe_reason, raw_reason_for_logs)."""
    blocker = _clean_text(task.get("blocker"))
    details = _clean_text(task.get("blockerDetails"))
    reason = _clean_text(task.get("reason"))
    stuck = _clean_text(task.get("stuckReason"))

    raw_reason = blocker or details or reason or stuck or "unspecified"

    # Prefer compact machine reason codes for user-facing notifications.
    if blocker and not _is_noisy_reason(blocker):
        return blocker[:180], raw_reason

    for candidate in (details, reason, stuck):
        if not candidate:
            continue
        if _is_noisy_reason(candidate):
            continue
        return candidate[:180], raw_reason

    if blocker:
        return blocker[:180], raw_reason
    return "runtime_tool_error (details logged)", raw_reason


def normalize_reason(reason: str) -> str:
    return " ".join(str(reason or "").strip().lower().split())[:180] or "unspecified"


def dedupe_key(*, kind: str, task_id: str, reason: str) -> str:
    return f"{kind}:T{task_id}:{normalize_reason(reason)}"


def prune_recent(recent: dict[str, int], now_sec: int, dedupe_window_sec: int) -> dict[str, int]:
    keep_for = max(dedupe_window_sec * 6, 3600)
    out: dict[str, int] = {}
    for k, v in recent.items():
        try:
            ts = int(v)
        except Exception:
            continue
        if now_sec - ts <= keep_for:
            out[k] = ts
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="telegram")
    ap.add_argument("--target", default="1129753305")
    ap.add_argument("--dedupe-window-sec", type=int, default=DEFAULT_DEDUPE_WINDOW_SEC)
    args = ap.parse_args()

    dedupe_window_sec = max(60, int(args.dedupe_window_sec or DEFAULT_DEDUPE_WINDOW_SEC))
    now_sec = now_epoch()

    # Ensure parent tasks are auto-promoted when all split children are done.
    run_parent_autoclose()

    tasks_obj = load_json(TASKS_JSON)
    tasks = tasks_obj.get("master", {}).get("tasks", [])

    cur = {str(t.get("id")): (t.get("status") or "") for t in tasks}

    prev: dict[str, str] = {}
    recent: dict[str, int] = {}
    if STATE_PATH.exists():
        try:
            state_obj = load_json(STATE_PATH)
            prev_raw = state_obj.get("tasks", {}) if isinstance(state_obj, dict) else {}
            recent_raw = state_obj.get("recent", {}) if isinstance(state_obj, dict) else {}
            if isinstance(prev_raw, dict):
                prev = {str(k): str(v) for k, v in prev_raw.items()}
            if isinstance(recent_raw, dict):
                for k, v in recent_raw.items():
                    try:
                        recent[str(k)] = int(v)
                    except Exception:
                        continue
        except Exception:
            prev = {}
            recent = {}

    recent = prune_recent(recent, now_sec, dedupe_window_sec)

    events: list[tuple[str, str, str, str]] = []
    for tid, status in cur.items():
        old = prev.get(tid)
        if not old or old == status:
            continue
        kind = transition_kind(old, status)
        if kind:
            events.append((kind, tid, old, status))

    title_by_id = {str(t.get("id")): str(t.get("title") or "").strip() for t in tasks}
    task_by_id = {str(t.get("id")): t for t in tasks}

    for kind, tid, old, status in events[:20]:
        title = title_by_id.get(tid, "")
        if title:
            text = f"TASK_{kind}: T{tid} {old} -> {status} | {title}"
        else:
            text = f"TASK_{kind}: T{tid} {old} -> {status}"

        reason = ""
        raw_reason = ""
        if kind in DEDUPE_KINDS:
            reason, raw_reason = blocked_reason(task_by_id.get(tid, {}))
            text = f"{text} | reason: {reason}"

            key = dedupe_key(kind=kind, task_id=tid, reason=reason)
            prev_ts = int(recent.get(key) or 0)
            if prev_ts and (now_sec - prev_ts) < dedupe_window_sec:
                log_event(
                    {
                        "ts": utc_now(),
                        "taskId": int(tid),
                        "kind": kind,
                        "from": old,
                        "to": status,
                        "reason": reason,
                "rawReason": raw_reason or None,
                        "suppressed": True,
                        "dedupeWindowSec": dedupe_window_sec,
                        "lastSentAtSec": prev_ts,
                    }
                )
                continue
            recent[key] = now_sec

        ok, out = send(args.channel, args.target, text)
        log_event(
            {
                "ts": utc_now(),
                "taskId": int(tid),
                "kind": kind,
                "from": old,
                "to": status,
                "reason": reason or None,
                "rawReason": raw_reason or None,
                "suppressed": False,
                "ok": ok,
                "output": out,
            }
        )

    save_state(tasks=cur, recent=recent)


if __name__ == "__main__":
    main()
