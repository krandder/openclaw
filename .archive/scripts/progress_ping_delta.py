#!/usr/bin/env python3
"""Deterministic delta-only progress ping.

Goal: make cron progress pings cheap/reliable by avoiding LLM work.

Behavior:
- Reads Taskmaster tasks.json + tail of TASK_LOG.md
- Builds a short "what changed" summary focusing on:
  - tasks whose status changed recently (best-effort from TASK_LOG)
  - currently in-progress tasks (top N)
  - newly blocked tasks (top N)
- Emits either:
  - NO_REPLY (if computed message hash unchanged since last run)
  - the formatted text

State:
- data/progress_ping_state.json

Notes:
- This script is intentionally conservative: if parsing TASK_LOG fails, it still
  produces a stable digest from tasks.json only.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG = WORKSPACE / "TASK_LOG.md"
STATE_PATH = WORKSPACE / "data" / "progress_ping_state.json"
ENTITY_REGISTRY_PATH = WORKSPACE / "memory" / "ENTITY_REGISTRY.json"

CONTEXT_GUARDIAN_PROBE = WORKSPACE / "scripts" / "context_guardian_probe.py"

# Keep runtime small: bounded reads.
TASK_LOG_TAIL_LINES = 80
MAX_IN_PROGRESS = 6
MAX_BLOCKED = 6
MAX_STUCK = 6
SUPPRESSION_TTL_SECONDS = 6 * 60 * 60

LOG_RE = re.compile(
    r"^(?P<ts>\S+)\s+\|\s+T(?P<id>\d+)\s+\|\s+(?P<action>[^|]+)\|\s+(?P<rest>.*)$"
)
STATUS_RE = re.compile(r"\bstatus=(?P<status>[a-z-]+)\b")
BLOCKER_RE = re.compile(r"\bblocker=(?P<blocker>[^\s|]+)")


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _read_tail_lines(path: Path, n: int) -> list[str]:
    if not path.exists():
        return []
    # Simple tail: read all if file modest; otherwise stream-ish with deque.
    dq: deque[str] = deque(maxlen=n)
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            dq.append(line.rstrip("\n"))
    return list(dq)


def _load_entity_alias_patterns() -> list[tuple[re.Pattern, str]]:
    if not ENTITY_REGISTRY_PATH.exists():
        return []
    try:
        data = _load_json(ENTITY_REGISTRY_PATH)
    except Exception:
        return []

    patterns: list[tuple[re.Pattern, str]] = []
    for ent in data.get("entities", []) or []:
        display = (ent.get("display") or "").strip()
        if not display:
            continue
        aliases = ent.get("aliases", []) or []
        for alias in aliases:
            alias_s = (str(alias) or "").strip()
            if not alias_s:
                continue
            # Conservative matching: avoid short plain-word aliases (e.g., Jose/FAO)
            # that can create false positives in generic task titles.
            if alias_s.isalpha() and len(alias_s) < 5:
                continue
            # Whole-token match to avoid mid-word replacements.
            pat = re.compile(rf"(?<!\w){re.escape(alias_s)}(?!\w)", re.IGNORECASE)
            patterns.append((pat, display))
    return patterns


def _normalize_entities(text: str, alias_patterns: list[tuple[re.Pattern, str]]) -> str:
    out = text
    for pat, display in alias_patterns:
        out = pat.sub(display, out)
    return out


def _extract_recent_status_events(lines: list[str]) -> dict[int, dict]:
    """Best-effort: map taskId -> {ts, status, blocker, action}."""
    out: dict[int, dict] = {}
    for line in reversed(lines):
        m = LOG_RE.match(line)
        if not m:
            continue
        tid = int(m.group("id"))
        rest = m.group("rest")
        status_m = STATUS_RE.search(rest)
        if not status_m:
            continue
        if tid in out:
            continue
        blocker_m = BLOCKER_RE.search(rest)
        out[tid] = {
            "ts": m.group("ts"),
            "status": status_m.group("status"),
            "blocker": blocker_m.group("blocker") if blocker_m else None,
            "action": m.group("action").strip(),
            "raw": line,
        }
    return out


def _fmt_task_line(t: dict, alias_patterns: list[tuple[re.Pattern, str]]) -> str:
    tid = t.get("id")
    status = t.get("status")
    title = (t.get("title") or "").strip()
    title = _normalize_entities(title, alias_patterns)
    return f"- T{tid} [{status}]: {title}"


def _build_message(tasks: list[dict], recent_events: dict[int, dict]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    alias_patterns = _load_entity_alias_patterns()

    tasks_by_id = {int(t.get("id")): t for t in tasks if t.get("id") is not None}

    changed = []
    for tid, ev in sorted(recent_events.items(), key=lambda kv: kv[1].get("ts", ""), reverse=True):
        t = tasks_by_id.get(tid)
        if not t:
            continue
        if ev.get("status") in {"done", "blocked", "stuck"}:
            suffix = f" blocker={ev['blocker']}" if ev.get("status") == "blocked" and ev.get("blocker") else ""
            changed.append(f"- T{tid} -> {ev['status']} ({ev.get('action')}){suffix}")

    inprog = [t for t in tasks if t.get("status") == "in-progress"]
    inprog.sort(key=lambda t: t.get("id", 10**9))

    blocked = [t for t in tasks if t.get("status") == "blocked"]
    blocked.sort(key=lambda t: t.get("id", 10**9))

    stuck = [t for t in tasks if t.get("status") == "stuck"]
    stuck.sort(key=lambda t: t.get("id", 10**9))

    lines: list[str] = []
    lines.append(f"Progress ping (deterministic, delta-only) @ {now}")

    lines.append("\nObjective:")
    lines.append("- Keep updates in one canonical template (Objective -> Current step -> Evidence -> Done criteria).")

    lines.append("\nCurrent step:")
    if inprog:
        for t in inprog[:MAX_IN_PROGRESS]:
            lines.append(_fmt_task_line(t, alias_patterns))
    else:
        lines.append("- No tasks currently in progress.")

    lines.append("\nEvidence:")
    if changed:
        lines.extend(changed[:10])
    else:
        lines.append("- No recent terminal status changes detected in TASK_LOG tail.")

    if blocked:
        lines.append("- Blocked queue:")
        for t in blocked[:MAX_BLOCKED]:
            tid = int(t.get("id"))
            ev = recent_events.get(tid)
            blk = None
            if ev and ev.get("status") == "blocked":
                blk = ev.get("blocker")
            blk_s = f" (blocker={blk})" if blk else ""
            lines.append(f"  {_fmt_task_line(t, alias_patterns)}{blk_s}")

    if stuck:
        lines.append("- Stuck (timebox):")
        for t in stuck[:MAX_STUCK]:
            lines.append(f"  {_fmt_task_line(t, alias_patterns)}")

    lines.append("\nDone criteria:")
    lines.append("- Template is used by cron reporter outputs with deterministic/noise-limited behavior.")

    return "\n".join(lines)


def _context_guard_level() -> str | None:
    """Return guardian level for orchestrator main session (if probe available)."""
    if not CONTEXT_GUARDIAN_PROBE.exists():
        return None
    try:
        p = subprocess.run(
            [str(CONTEXT_GUARDIAN_PROBE), "orchestrator-main"],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
    except Exception:
        return None

    out = (p.stdout or "").strip()
    if not out or out == "NO_REPLY":
        return None
    # context_guardian.py prints: "LEVEL session=... tokenEstimate=..."
    return out.split()[0].strip().upper()


def _load_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    try:
        return _load_json(STATE_PATH)
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def _build_context_suppression_message(level: str) -> str:
    return "\n".join(
        [
            f"Progress ping suppressed: context guard level={level}.",
            "Status continues via 5-minute ops heartbeat while context recovers.",
            "This notice is rate-limited to level changes/long TTL to avoid noise.",
        ]
    )


def main() -> int:
    state = _load_state()

    level = _context_guard_level()
    if level in {"COMPACT", "EMERGENCY"}:
        sup = state.get("suppression") if isinstance(state.get("suppression"), dict) else {}
        prev_level = str(sup.get("level") or "")
        prev_emitted = int(sup.get("lastEmittedAtEpoch") or 0)
        now_epoch = int(time.time())
        should_emit = (prev_level != level) or (now_epoch - prev_emitted >= SUPPRESSION_TTL_SECONDS)

        if not should_emit:
            print("NO_REPLY")
            return 0

        state["suppression"] = {
            "level": level,
            "lastEmittedAtEpoch": now_epoch,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        }
        _save_state(state)
        print(_build_context_suppression_message(level))
        return 0

    if not TASKS_JSON.exists():
        print(f"ERROR: missing {TASKS_JSON}")
        return 2

    data = _load_json(TASKS_JSON)
    tasks = data.get("master", {}).get("tasks", [])

    tail = _read_tail_lines(TASK_LOG, TASK_LOG_TAIL_LINES)
    recent_events = _extract_recent_status_events(tail)

    msg = _build_message(tasks, recent_events)
    # Hash excludes the header timestamp so unchanged state yields NO_REPLY.
    stable_msg = "\n".join(msg.splitlines()[1:])
    msg_hash = hashlib.sha256(stable_msg.encode("utf-8")).hexdigest()

    prev_hash = state.get("msgHash") if isinstance(state, dict) else None

    if prev_hash == msg_hash:
        print("NO_REPLY")
        return 0

    state["msgHash"] = msg_hash
    state["updatedAt"] = datetime.now(timezone.utc).isoformat()
    if isinstance(state.get("suppression"), dict):
        state["suppression"]["level"] = "CLEAR"
        state["suppression"]["updatedAt"] = datetime.now(timezone.utc).isoformat()
    _save_state(state)

    print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
