#!/usr/bin/env python3
"""Context Guardian v2 — enforcement (Phase C)

This script applies deterministic *transcript size* controls when a session is
classified as COMPACT/EMERGENCY.

It is intentionally conservative:
- Only targets the Telegram-facing agent:orchestrator:main session by default.
- Uses scripts/session_soft_trim.py (tail keep-lines) for relief.
- Default is dry-run; --apply required.
- Cooldowns enforced via data/context_guardian/state.json.

Why this exists:
- Probes and some reporters read session JSONLs; very large JSONLs can slow down
  these probes even if model context is still safe.
- Soft-trimming keeps the last N lines while preserving recent context.

Exit codes:
  0: success (including NO_REPLY)
  2: invalid args / missing state
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict, Optional

WORKSPACE = "/home/ubuntu/.openclaw/workspace"
STATE_PATH = os.path.join(WORKSPACE, "data", "context_guardian", "state.json")
ORCH_SESS_DIR = "/home/ubuntu/.openclaw/agents/orchestrator/sessions"

DEFAULT_KEEP_LINES_COMPACT = 6000
DEFAULT_KEEP_LINES_EMERGENCY = 2500

# Only act if the JSONL is at least this large (avoid churn on small transcripts)
MIN_BYTES_TO_TRIM = 2_000_000  # 2MB

# Cooldowns (seconds)
COMPACTION_COOLDOWN = 30 * 60
EMERGENCY_COOLDOWN = 6 * 60 * 60


def _load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, obj: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def _now() -> float:
    return time.time()


def _get_orchestrator_main_session_id() -> str:
    sessions_json = os.path.join(ORCH_SESS_DIR, "sessions.json")
    data = _load_json(sessions_json)
    meta = data.get("agent:orchestrator:main")
    if not isinstance(meta, dict) or not meta.get("sessionId"):
        raise RuntimeError("missing_agent_orchestrator_main_session")
    return str(meta["sessionId"])


def _jsonl_path(session_id: str) -> str:
    return os.path.join(ORCH_SESS_DIR, f"{session_id}.jsonl")


def _ensure_probe_updated() -> None:
    probe = os.path.join(WORKSPACE, "scripts", "context_guardian_probe.py")
    # Non-quiet run caches output and updates state.json via context_guardian.py.
    subprocess.run([probe, "orchestrator-main"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def _get_state_for(session_key: str) -> Optional[Dict[str, Any]]:
    if not os.path.exists(STATE_PATH):
        return None
    st = _load_json(STATE_PATH)
    sessions = st.get("sessions")
    if not isinstance(sessions, dict):
        return None
    val = sessions.get(session_key)
    return val if isinstance(val, dict) else None


def _update_state_fields(session_key: str, patch: Dict[str, Any]) -> None:
    st = _load_json(STATE_PATH) if os.path.exists(STATE_PATH) else {"version": 1, "sessions": {}}
    sessions = st.setdefault("sessions", {})
    prev = sessions.get(session_key) if isinstance(sessions.get(session_key), dict) else {}
    prev.update(patch)
    prev["sessionKey"] = session_key
    prev["updatedAt"] = _now()
    sessions[session_key] = prev
    _save_json(STATE_PATH, st)


def _should_act(level: str, jsonl_bytes: int) -> bool:
    if jsonl_bytes < MIN_BYTES_TO_TRIM:
        return False
    return level in {"COMPACT", "EMERGENCY"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Apply trim (default: dry-run)")
    ap.add_argument("--quiet", action="store_true", help="Print NO_REPLY unless action taken / error")
    ap.add_argument("--keep-lines-compact", type=int, default=DEFAULT_KEEP_LINES_COMPACT)
    ap.add_argument("--keep-lines-emergency", type=int, default=DEFAULT_KEEP_LINES_EMERGENCY)
    args = ap.parse_args()

    try:
        session_id = _get_orchestrator_main_session_id()
    except Exception as e:
        print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    _ensure_probe_updated()

    sess_state = _get_state_for(session_id)
    if not sess_state:
        print("ERROR missing_context_guardian_state", file=sys.stderr)
        return 2

    level = str(sess_state.get("warnLevel") or "CLEAR")
    last_compact = float(sess_state.get("lastCompactionAt") or 0.0)
    last_emerg = float(sess_state.get("lastHardResetAt") or 0.0)

    jsonl = _jsonl_path(session_id)
    try:
        jsonl_bytes = os.path.getsize(jsonl)
    except FileNotFoundError:
        jsonl_bytes = 0

    now = _now()

    if not _should_act(level, jsonl_bytes):
        if args.quiet:
            print("NO_REPLY")
        else:
            print(f"NOOP level={level} session={session_id} jsonlBytes={jsonl_bytes}")
        return 0

    # Cooldown enforcement
    if level == "EMERGENCY":
        if (now - last_emerg) < EMERGENCY_COOLDOWN:
            if args.quiet:
                print("NO_REPLY")
            else:
                print(f"SKIP cooldown=emergency session={session_id} lastHardResetAgoS={int(now-last_emerg)}")
            return 0
        keep_lines = int(args.keep_lines_emergency)
    else:  # COMPACT
        if (now - last_compact) < COMPACTION_COOLDOWN:
            if args.quiet:
                print("NO_REPLY")
            else:
                print(f"SKIP cooldown=compact session={session_id} lastCompactionAgoS={int(now-last_compact)}")
            return 0
        keep_lines = int(args.keep_lines_compact)

    trim = os.path.join(WORKSPACE, "scripts", "session_soft_trim.py")
    cmd = [
        trim,
        "--sessions-dir",
        ORCH_SESS_DIR,
        "--session-id",
        session_id,
        "--keep-lines",
        str(keep_lines),
    ]
    if args.apply:
        cmd.append("--apply")

    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    out = (p.stdout or "").strip()

    if p.returncode != 0:
        print(out or "ERROR trim_failed", file=sys.stderr)
        return 2

    if args.apply:
        if level == "EMERGENCY":
            _update_state_fields(session_id, {"lastHardResetAt": now})
        else:
            _update_state_fields(session_id, {"lastCompactionAt": now, "compactionCount24h": int(sess_state.get("compactionCount24h") or 0) + 1})

    if args.quiet:
        # Speak only when we actually did something (dry-run counts as signal)
        print(f"{('APPLIED' if args.apply else 'DRY_RUN')} level={level} session={session_id} jsonlBytes={jsonl_bytes} keepLines={keep_lines}")
    else:
        print(f"{('APPLIED' if args.apply else 'DRY_RUN')} level={level} session={session_id} jsonlBytes={jsonl_bytes} keepLines={keep_lines} trimOut={out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
