#!/usr/bin/env python3
"""Rollback trigger evaluator (T638) that enforces retrigger/new-detector/double-open rules."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR") or Path(__file__).resolve().parents[1]).resolve()
SCRIPTS_DIR = WORKSPACE / "scripts"
GUARD_SCRIPT = SCRIPTS_DIR / "recovery_guard.py"
AUDIT_SCRIPT = SCRIPTS_DIR / "recovery_audit_sink.py"
OVERRIDE_STATE_FILE = WORKSPACE / "data" / "recovery" / "override-state.json"
ROLLBACK_STATE_FILE = WORKSPACE / "data" / "recovery" / "rollback-state.json"
ROLLBACK_LOG_FILE = WORKSPACE / "data" / "recovery" / "rollback-log.jsonl"
ROLLBACK_COOLDOWN_SEC_DEFAULT = 600
MONITORING_WINDOW_SEC_DEFAULT = 900
DOUBLE_OPEN_WINDOW_SEC_DEFAULT = 1200
GUARD_RESET_WINDOW_SEC_DEFAULT = 1200


def fail(message: str, *, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def ensure_path(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def persist_json(path: Path, data) -> None:
    ensure_path(path)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_guard_safe_mode(active: bool, reason: str, now: int) -> None:
    if not GUARD_SCRIPT.exists():
        fail(f"guard script not found at {GUARD_SCRIPT}")
    cmd = [
        "python3",
        str(GUARD_SCRIPT),
        "set-safe-mode",
        "--state-file",
        str(WORKSPACE / "data" / "recovery" / "watchdog-recovery-state.json"),
        "--active",
        "true" if active else "false",
        "--reason",
        reason,
        "--now",
        str(now),
    ]
    env = os.environ.copy()
    env.setdefault("OPENCLAW_STATE_DIR", str(WORKSPACE))
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        fail(f"guard safe-mode failed: {proc.stderr.strip() or proc.stdout.strip()}")


def call_audit_sink(*, action_id: str, signal: str, command_class: str, detector_id: str, rollback_plan: str, evidence: list[str], now: int) -> None:
    if not AUDIT_SCRIPT.exists():
        fail(f"audit sink not found at {AUDIT_SCRIPT}")

    detail = {
        "signal": signal,
        "actionId": action_id,
        "commandClass": command_class,
        "detectorId": detector_id,
        "rollbackPlan": rollback_plan,
        "evidence": evidence,
    }

    cmd = [
        "python3",
        str(AUDIT_SCRIPT),
        "--task-id",
        "638",
        "--action-class",
        f"rollback-{signal}",
        "--detector",
        detector_id,
        "--phase",
        "rollback",
        "--status",
        "in-progress",
        "--severity",
        "warning",
        "--summary",
        f"rollback-trigger:{signal}",
        "--detail",
        json.dumps(detail, ensure_ascii=False),
        "--source",
        "rollback-trigger",
        "--run-id",
        action_id,
    ]
    env = os.environ.copy()
    env.setdefault("OPENCLAW_STATE_DIR", str(WORKSPACE))
    env.setdefault("OPENCLAW_DISABLE_INCIDENT_TELEGRAM", "1")
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        fail(f"audit sink failed: {proc.stderr.strip() or proc.stdout.strip()}")


def append_rollback_log(entry: dict[str, object]) -> None:
    ensure_path(ROLLBACK_LOG_FILE)
    with ROLLBACK_LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rollback trigger evaluator for overrides")
    parser.add_argument("--signal", choices=["retrigger", "new-detector", "double-open"], required=True)
    parser.add_argument("--action-id", required=True)
    parser.add_argument("--command-class", required=True)
    parser.add_argument("--detector-id", required=True)
    parser.add_argument("--rollback-plan", required=True)
    parser.add_argument("--evidence", action="append", default=[])
    parser.add_argument("--monitoring-window-sec", type=int, default=MONITORING_WINDOW_SEC_DEFAULT)
    parser.add_argument("--rollback-cooldown-sec", type=int, default=ROLLBACK_COOLDOWN_SEC_DEFAULT)
    parser.add_argument("--double-open-window-sec", type=int, default=DOUBLE_OPEN_WINDOW_SEC_DEFAULT)
    parser.add_argument("--double-open-count", type=int, default=2)
    parser.add_argument("--guard-reset-window-sec", type=int, default=GUARD_RESET_WINDOW_SEC_DEFAULT)
    parser.add_argument("--trigger-ts", type=int)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    now = int(time.time()) if not args.trigger_ts else args.trigger_ts
    if args.signal == "double-open" and args.double_open_count < 2:
        fail("double-open signal requires at least two open events")
    state = load_json(OVERRIDE_STATE_FILE, {
        "nextAllowedOverrideAt": 0,
        "hiddenRetryGuard": False,
        "forceCooldownUntil": 0,
        "rollbackCooldownUntil": 0,
        "lastRollbackTrigger": None,
    })
    rollback_state = load_json(ROLLBACK_STATE_FILE, {})
    entry = rollback_state.get(args.action_id)
    if entry and entry.get("status") == "executed":
        response = {
            "status": "ignored",
            "reason": "already_executed",
            "actionId": args.action_id,
            "triggerSignal": args.signal,
        }
        print(json.dumps(response, ensure_ascii=False))
        return
    if now < state.get("rollbackCooldownUntil", 0):
        fail("rollback cooldown active")
    rollback_action_id = str(uuid.uuid4())

    # Fail-closed gate: audit must succeed before any rollback-side effects.
    call_audit_sink(
        action_id=args.action_id,
        signal=args.signal,
        command_class=args.command_class,
        detector_id=args.detector_id,
        rollback_plan=args.rollback_plan,
        evidence=args.evidence,
        now=now,
    )

    rollback_state[args.action_id] = {
        "status": "executed",
        "signal": args.signal,
        "commandClass": args.command_class,
        "detectorId": args.detector_id,
        "rollbackPlan": args.rollback_plan,
        "triggeredAt": now,
        "rollbackActionId": rollback_action_id,
        "monitoringWindowSec": args.monitoring_window_sec,
        "doubleOpenWindowSec": args.double_open_window_sec,
        "evidence": args.evidence,
    }
    state["hiddenRetryGuard"] = True
    state["nextAllowedOverrideAt"] = max(state.get("nextAllowedOverrideAt", 0), now + args.guard_reset_window_sec)
    state["rollbackCooldownUntil"] = now + args.rollback_cooldown_sec
    state["lastRollbackTrigger"] = {
        "actionId": args.action_id,
        "signal": args.signal,
        "triggeredAt": now,
        "rollbackActionId": rollback_action_id,
    }
    persist_json(ROLLBACK_STATE_FILE, rollback_state)
    persist_json(OVERRIDE_STATE_FILE, state)
    run_guard_safe_mode(True, f"rollback:{args.signal}", now)
    append_rollback_log({
        "timestamp": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "actionId": args.action_id,
        "signal": args.signal,
        "rollbackActionId": rollback_action_id,
        "detectorId": args.detector_id,
        "commandClass": args.command_class,
        "rollbackPlan": args.rollback_plan,
        "evidence": args.evidence,
        "guardState": "rollback-paused",
    })
    print(json.dumps({
        "status": "executed",
        "actionId": args.action_id,
        "signal": args.signal,
        "rollbackActionId": rollback_action_id,
        "hiddenRetryGuard": True,
        "nextAllowedOverrideAt": state["nextAllowedOverrideAt"],
        "guardState": "rollback-paused",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
