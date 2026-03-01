#!/usr/bin/env python3
"""Operator override command surface (T637) that gates manual pause/resume/force actions."""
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
DEFAULT_STATE_FILE = WORKSPACE / "data" / "recovery" / "watchdog-recovery-state.json"
OVERRIDE_STATE_FILE = WORKSPACE / "data" / "recovery" / "override-state.json"
OVERRIDE_LOG_FILE = WORKSPACE / "data" / "recovery" / "override-log.jsonl"
COMMAND_COOLDOWN = 3600
REASON_MIN_LEN = 20
ALLOWED_ROLES: dict[str, set[str]] = {
    "pauseAutomation": {"hermes", "orchestrator"},
    "resumeAutomation": {"hermes", "orchestrator"},
    "forceRecover": {"hermes", "orchestrator", "approved-override"},
}


def fail(message: str, *, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def ensure_scripts() -> None:
    if not GUARD_SCRIPT.is_file():
        fail(f"missing guard script at {GUARD_SCRIPT}")
    if not AUDIT_SCRIPT.is_file():
        fail(f"missing audit sink at {AUDIT_SCRIPT}")


def ensure_path(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def load_override_state() -> dict[str, object]:
    if not OVERRIDE_STATE_FILE.exists():
        return {
            "nextAllowedOverrideAt": 0,
            "hiddenRetryGuard": False,
            "lastCommand": None,
            "forceCooldownUntil": 0,
        }
    try:
        return json.loads(OVERRIDE_STATE_FILE.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - best effort
        fail(f"failed to load override state: {exc}")


def persist_override_state(state: dict[str, object]) -> None:
    ensure_path(OVERRIDE_STATE_FILE)
    OVERRIDE_STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def append_override_log(entry: dict[str, object]) -> None:
    ensure_path(OVERRIDE_LOG_FILE)
    with OVERRIDE_LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_guard_safe_mode(state_file: Path, active: bool, reason: str, now: int) -> None:
    ensure_path(state_file)
    cmd = [
        "python3",
        str(GUARD_SCRIPT),
        "set-safe-mode",
        "--state-file",
        str(state_file),
        "--active",
        "true" if active else "false",
        "--reason",
        reason,
        "--now",
        str(now),
    ]
    env = os.environ.copy()
    env.setdefault("OPENCLAW_STATE_DIR", str(WORKSPACE))
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        fail(f"guard set-safe-mode failed: {result.stderr.strip() or result.stdout.strip()}")


def call_audit_sink(command: str, payload: dict[str, object], operator_id: str, operator_role: str, command_id: str, correlation_id: str | None) -> str:
    env = os.environ.copy()
    env.setdefault("OPENCLAW_STATE_DIR", str(WORKSPACE))
    env.setdefault("OPENCLAW_DISABLE_INCIDENT_TELEGRAM", "1")
    cmd = [
        "python3",
        str(AUDIT_SCRIPT),
        "--task-id",
        "637",
        "--action-class",
        command,
        "--detector",
        payload.get("targetDetector", "override"),
        "--phase",
        "override",
        "--severity",
        "warning",
        "--summary",
        f"override:{command}",
        "--detail",
        json.dumps(payload, ensure_ascii=False),
    ]
    if correlation_id:
        cmd.extend(["--run-id", correlation_id])
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        fail(f"audit sink failed: {result.stderr.strip() or result.stdout.strip()}")
    return f"override:{command}:{command_id}"


def validate_reason(reason: str) -> str:
    cleaned = (reason or "").strip()
    if len(cleaned) < REASON_MIN_LEN:
        fail(f"reason must be at least {REASON_MIN_LEN} characters")
    return cleaned


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Operator override command surface (pause/resume/force)")
    parser.add_argument("--state-file", default=str(DEFAULT_STATE_FILE), help="Guard state file to patch")
    parser.add_argument("--command-id", help="Deterministic override command id (UUID) if provided")
    parser.add_argument("--correlation-id", help="Journey/correlation id for telemetry")
    parser.add_argument("--source", default="cli", help="Override source (ui/api/cli)")

    sub = parser.add_subparsers(dest="command", required=True)
    base_args = ["--operator-id", "--operator-role", "--reason", "--incident-id", "--ticket-link"]

    pause = sub.add_parser("pauseAutomation")
    pause.add_argument("--operator-id", required=True)
    pause.add_argument("--operator-role", required=True)
    pause.add_argument("--reason", required=True)
    pause.add_argument("--incident-id")
    pause.add_argument("--ticket-link")
    pause.add_argument("--expected-resume-window", type=int, default=COMMAND_COOLDOWN)

    resume = sub.add_parser("resumeAutomation")
    resume.add_argument("--operator-id", required=True)
    resume.add_argument("--operator-role", required=True)
    resume.add_argument("--reason", required=True)
    resume.add_argument("--incident-id")
    resume.add_argument("--ticket-link")
    resume.add_argument("--guard-reset-token")

    force = sub.add_parser("forceRecover")
    force.add_argument("--operator-id", required=True)
    force.add_argument("--operator-role", required=True)
    force.add_argument("--reason", required=True)
    force.add_argument("--incident-id")
    force.add_argument("--ticket-link")
    force.add_argument("--target-detector-id", required=True)
    force.add_argument("--action-class", required=True)
    force.add_argument("--expected-rollback-plan", required=True)
    force.add_argument("--validation-evidence", action="append", default=[])

    return parser.parse_args()


def ensure_incident_reference(incident_id: str | None, ticket_link: str | None, command: str) -> None:
    if not incident_id and not ticket_link:
        fail(f"{command} requires incident reference (incident-id or ticket-link)")


def main() -> None:
    ensure_scripts()
    args = parse_args()
    command = args.command
    operator_id = getattr(args, "operator_id")
    operator_role = getattr(args, "operator_role")
    reason = validate_reason(getattr(args, "reason"))
    incident_id = getattr(args, "incident_id", None)
    ticket_link = getattr(args, "ticket_link", None)
    ensure_incident_reference(incident_id, ticket_link, command)

    if operator_role not in ALLOWED_ROLES.get(command, set()):
        fail("operator role not authorized for this command", code=403)

    command_id = args.command_id or str(uuid.uuid4())
    correlation_id = getattr(args, "correlation_id", None)
    now = int(time.time())

    state_file = Path(args.state_file)
    state = load_override_state()
    details: dict[str, object] = {
        "command": command,
        "operatorId": operator_id,
        "operatorRole": operator_role,
        "reason": reason,
        "incidentId": incident_id,
        "ticketLink": ticket_link,
        "source": args.source,
        "commandId": command_id,
        "correlationId": correlation_id,
    }

    if command == "pauseAutomation":
        expected_window = getattr(args, "expected_resume_window", COMMAND_COOLDOWN)
        details["expectedResumeWindow"] = expected_window
    elif command == "resumeAutomation":
        details["guardResetToken"] = getattr(args, "guard_reset_token", None)
    elif command == "forceRecover":
        force_cooldown_until = int(state.get("forceCooldownUntil", 0))
        if now < force_cooldown_until:
            fail(f"forceRecover cooldown active until {force_cooldown_until}")
        target_detector = getattr(args, "target_detector_id")
        action_class = getattr(args, "action_class")
        rollback_plan = getattr(args, "expected_rollback_plan")
        evidence = getattr(args, "validation_evidence", []) or []
        details.update(
            {
                "targetDetector": target_detector,
                "actionClass": action_class,
                "expectedRollbackPlan": rollback_plan,
                "validationEvidence": evidence,
                "performedActionId": str(uuid.uuid4()),
            }
        )
    else:
        fail(f"unknown override command {command}")

    # Fail-closed guard: no state mutation or guard toggles before audit succeeds.
    audit_ref = call_audit_sink(command, details, operator_id, operator_role, command_id, correlation_id)

    if command == "pauseAutomation":
        run_guard_safe_mode(state_file, True, f"override:pause:{reason}", now)
        expected_window = int(details["expectedResumeWindow"])
        state["hiddenRetryGuard"] = True
        state["nextAllowedOverrideAt"] = now + max(expected_window, 0)
        state["lastCommand"] = details
    elif command == "resumeAutomation":
        run_guard_safe_mode(state_file, False, f"override:resume:{reason}", now)
        state["hiddenRetryGuard"] = False
        state["nextAllowedOverrideAt"] = now
        state["lastCommand"] = details
    elif command == "forceRecover":
        run_guard_safe_mode(state_file, True, f"override:force:{reason}", now)
        state["hiddenRetryGuard"] = True
        next_allowed = now + COMMAND_COOLDOWN
        state["nextAllowedOverrideAt"] = next_allowed
        state["forceCooldownUntil"] = next_allowed
        state["lastCommand"] = details

    persist_override_state(state)
    ts = datetime.fromtimestamp(now, timezone.utc).isoformat()
    append_override_log(
        {
            "timestamp": ts,
            "commandId": command_id,
            "command": command,
            "operatorId": operator_id,
            "operatorRole": operator_role,
            "reason": reason,
            "incidentId": incident_id,
            "ticketLink": ticket_link,
            "hiddenRetryGuard": state["hiddenRetryGuard"],
            "nextAllowedOverrideAt": state["nextAllowedOverrideAt"],
            "details": details,
        }
    )

    print(
        json.dumps(
            {
                "commandId": command_id,
                "command": command,
                "status": "completed",
                "auditRef": audit_ref,
                "nextAllowedOverrideAt": state["nextAllowedOverrideAt"],
                "hiddenRetryGuardState": state["hiddenRetryGuard"],
                "details": details,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
