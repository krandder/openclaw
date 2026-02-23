#!/usr/bin/env python3
"""Context Guardian v2 (Phase A)

Deterministic context-size estimator + per-session state tracking.

This is intentionally LLM-free. It does NOT perform compaction itself; it only
classifies risk level and records cooldown/state so other jobs can decide
whether to proceed.

State file:
  workspace/data/context_guardian/state.json

Typical usage:
  scripts/context_guardian.py --check --session-key <key> --history-chars 12345

Exit codes:
  0: success
  2: invalid args
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional


STATE_PATH_DEFAULT = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data",
    "context_guardian",
    "state.json",
)


LEVELS = ["CLEAR", "WARN", "COMPACT", "EMERGENCY"]


@dataclass
class SessionState:
    sessionKey: str
    historyChars: int
    tokenEstimate: int
    contextTokens: int
    warnLevel: str
    updatedAt: float
    lastLevelChangeAt: float

    # Cooldowns / counters (best-effort; Phase B will enforce)
    cooldownUntil: float = 0.0
    lastCompactionAt: float = 0.0
    compactionCount24h: int = 0
    lastHardResetAt: float = 0.0


def _utc_now() -> float:
    return time.time()


def _load_state(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"version": 1, "sessions": {}}


def _save_state(path: str, state: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def _estimate_tokens(history_chars: int) -> int:
    # Conservative heuristic: ~4 chars/token for English-like text.
    # (Portuguese is similar; code tends to be a bit denser.)
    return int(math.ceil(history_chars / 4.0))


def _classify_level(token_estimate: int, context_tokens: int) -> str:
    if context_tokens <= 0:
        return "CLEAR"
    ratio = token_estimate / context_tokens
    if ratio > 0.90:
        return "EMERGENCY"
    if ratio > 0.75:
        return "COMPACT"
    if ratio > 0.60:
        return "WARN"
    return "CLEAR"


def _level_rank(level: str) -> int:
    try:
        return LEVELS.index(level)
    except ValueError:
        return 0


def cmd_check(args: argparse.Namespace) -> int:
    session_key = args.session_key

    history_chars = args.history_chars
    if history_chars is None and args.text_file:
        try:
            history_chars = os.path.getsize(args.text_file)
        except FileNotFoundError:
            print(f"ERROR text_file_not_found path={args.text_file}", file=sys.stderr)
            return 2

    token_est = None
    if getattr(args, "token_estimate", None) is not None:
        token_est = int(args.token_estimate)

    if token_est is None:
        if history_chars is None:
            print("ERROR missing --history-chars/--text-file or --token-estimate", file=sys.stderr)
            return 2
        token_est = _estimate_tokens(int(history_chars))

    if history_chars is None:
        history_chars = 0
    level = _classify_level(token_est, args.context_tokens)

    now = _utc_now()
    state = _load_state(args.state_path)
    sessions = state.setdefault("sessions", {})

    prev: Optional[Dict[str, Any]] = sessions.get(session_key)
    prev_level = prev.get("warnLevel") if isinstance(prev, dict) else None

    level_changed = prev_level != level
    level_worsened = (
        prev_level is not None
        and _level_rank(level) > _level_rank(prev_level)
    )

    sess = SessionState(
        sessionKey=session_key,
        historyChars=int(history_chars),
        tokenEstimate=token_est,
        contextTokens=int(args.context_tokens),
        warnLevel=level,
        updatedAt=now,
        lastLevelChangeAt=(
            now
            if level_changed
            else float(prev.get("lastLevelChangeAt", now)) if isinstance(prev, dict) else now
        ),
        cooldownUntil=float(prev.get("cooldownUntil", 0.0)) if isinstance(prev, dict) else 0.0,
        lastCompactionAt=float(prev.get("lastCompactionAt", 0.0)) if isinstance(prev, dict) else 0.0,
        compactionCount24h=int(prev.get("compactionCount24h", 0)) if isinstance(prev, dict) else 0,
        lastHardResetAt=float(prev.get("lastHardResetAt", 0.0)) if isinstance(prev, dict) else 0.0,
    )

    # Phase B (lightweight enforcement): when we hit COMPACT/EMERGENCY,
    # automatically set a cooldown window to reduce churn.
    if level in {"COMPACT", "EMERGENCY"} and sess.cooldownUntil < now:
        cooldown_seconds = 900 if level == "COMPACT" else 3600
        sess.cooldownUntil = now + cooldown_seconds

    sessions[session_key] = asdict(sess)
    _save_state(args.state_path, state)

    if args.quiet:
        # Quiet mode is meant for cron usage: only speak when worsening.
        if level_worsened:
            print(f"{level} session={session_key} tokenEstimate={token_est} contextTokens={args.context_tokens} historyChars={history_chars}")
        else:
            print("NO_REPLY")
        return 0

    # Verbose / machine-readable single line
    print(
        " ".join(
            [
                level,
                f"session={session_key}",
                f"tokenEstimate={token_est}",
                f"contextTokens={args.context_tokens}",
                f"historyChars={history_chars}",
                f"levelChanged={str(level_changed).lower()}",
            ]
        )
    )
    return 0


def cmd_set_cooldown(args: argparse.Namespace) -> int:
    now = _utc_now()
    until = now + args.seconds

    state = _load_state(args.state_path)
    sessions = state.setdefault("sessions", {})
    prev = sessions.get(args.session_key) or {}

    prev["sessionKey"] = args.session_key
    prev["cooldownUntil"] = float(until)
    prev["updatedAt"] = now
    sessions[args.session_key] = prev
    _save_state(args.state_path, state)

    if args.quiet:
        print("NO_REPLY")
    else:
        print(f"OK session={args.session_key} cooldownUntil={int(until)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--state-path",
        default=STATE_PATH_DEFAULT,
        help=f"Path to state.json (default: {STATE_PATH_DEFAULT})",
    )

    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="Estimate token usage and update session state")
    c.add_argument("--session-key", required=True)
    c.add_argument("--history-chars", type=int)
    c.add_argument("--token-estimate", type=int, help="Use an explicit token estimate (skips char-based estimator)")
    c.add_argument("--text-file", help="Alternative: derive historyChars from file size")
    c.add_argument(
        "--context-tokens",
        type=int,
        default=128000,
        help="Model context window in tokens (default: 128000)",
    )
    c.add_argument(
        "--quiet",
        action="store_true",
        help="Print NO_REPLY unless warn level worsens",
    )
    c.set_defaults(func=cmd_check)

    cd = sub.add_parser("cooldown", help="Set a cooldown window for a session")
    cd.add_argument("--session-key", required=True)
    cd.add_argument("--seconds", type=int, required=True)
    cd.add_argument("--quiet", action="store_true")
    cd.set_defaults(func=cmd_set_cooldown)

    return p


def main() -> int:
    p = build_parser()
    args = p.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
