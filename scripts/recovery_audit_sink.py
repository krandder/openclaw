#!/usr/bin/env python3
"""Mandatory fail-closed recovery audit sink.

Writes BOTH:
1) TASK_LOG entry (append-only)
2) incident record (JSONL)

If either sink write fails, returns non-zero so caller can abort action.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))
SCRIPT_DIR = WORKSPACE / "scripts"
TASK_LOG_APPEND = SCRIPT_DIR / "task_log_append.py"
INCIDENT_SCRIPT = SCRIPT_DIR / "incident.py"
FALLBACK_DIAG = WORKSPACE / "data" / "recovery" / "audit-failures.jsonl"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _task_log_default() -> Path:
    team = WORKSPACE / "team" / "TASK_LOG.md"
    if team.exists():
        return team
    return WORKSPACE / "TASK_LOG.md"


def _run(cmd: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, env=env)


def _fallback_diag(payload: dict) -> None:
    FALLBACK_DIAG.parent.mkdir(parents=True, exist_ok=True)
    with open(FALLBACK_DIAG, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload) + "\n")


def _phase_simulated(env_name: str, phase: str) -> bool:
    value = os.environ.get(env_name, "").strip()
    if not value:
        return False
    if value == "*":
        return True
    phases = {part.strip() for part in value.split(",") if part.strip()}
    return phase in phases


def write_task_log(
    *,
    task_id: int,
    action: str,
    evidence: str,
    status: str,
    phase: str,
    reason_code: str,
    task_log_path: Path,
) -> tuple[bool, str]:
    if os.environ.get("RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL") == "1" or _phase_simulated(
        "RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL_PHASE", phase
    ):
        return False, "simulated_task_log_failure"

    cmd = [
        "python3",
        str(TASK_LOG_APPEND),
        "--path",
        str(task_log_path),
        "--task-id",
        str(task_id),
        "--action",
        action,
        "--evidence",
        evidence,
        "--status",
        status,
        "--blocker",
        "none",
        "--next",
        "none",
        "--phase",
        phase,
        "--reason-code",
        reason_code,
    ]
    cp = _run(cmd)
    if cp.returncode != 0:
        return False, (cp.stderr or cp.stdout or "task_log_append_failed").strip()
    return True, "ok"


def write_incident(*, severity: str, summary: str, detail: str, source: str, phase: str) -> tuple[bool, str]:
    if os.environ.get("RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL") == "1" or _phase_simulated(
        "RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL_PHASE", phase
    ):
        return False, "simulated_incident_failure"

    cmd = [
        "python3",
        str(INCIDENT_SCRIPT),
        "--severity",
        severity,
        "--category",
        "unexpected-behavior",
        "--summary",
        summary,
        "--source",
        source,
        "--detail",
        detail,
    ]
    cp = _run(cmd)
    if cp.returncode != 0:
        return False, (cp.stderr or cp.stdout or "incident_write_failed").strip()
    out = (cp.stdout or "").strip()
    return True, out or "ok"


def main() -> int:
    ap = argparse.ArgumentParser(description="Fail-closed recovery audit sink")
    ap.add_argument("--task-id", type=int, required=True)
    ap.add_argument("--action-class", required=True)
    ap.add_argument("--detector", required=True)
    ap.add_argument("--phase", required=True)
    ap.add_argument("--status", default="in-progress")
    ap.add_argument("--severity", default="info")
    ap.add_argument("--summary", required=True)
    ap.add_argument("--detail", default="")
    ap.add_argument("--task-log-path", default=str(_task_log_default()))
    ap.add_argument("--source", default="watchdog")
    ap.add_argument("--run-id", default="")
    args = ap.parse_args()

    ts = _now()
    run_fragment = f" runId={args.run_id}" if args.run_id else ""
    evidence = (
        f"recovery_audit ts={ts} detector={args.detector} actionClass={args.action_class} "
        f"phase={args.phase}{run_fragment} summary={args.summary} detail={args.detail}"
    )

    ok_task, task_msg = write_task_log(
        task_id=args.task_id,
        action="recovery_audit",
        evidence=evidence,
        status=args.status,
        phase=args.phase,
        reason_code=f"recovery:{args.action_class}",
        task_log_path=Path(args.task_log_path),
    )

    if not ok_task:
        payload = {
            "ts": ts,
            "sink": "task_log",
            "ok": False,
            "taskId": args.task_id,
            "actionClass": args.action_class,
            "phase": args.phase,
            "runId": args.run_id or None,
            "error": task_msg,
        }
        _fallback_diag(payload)
        print(json.dumps(payload), file=sys.stderr)
        return 20

    ok_inc, inc_msg = write_incident(
        severity=args.severity,
        summary=f"recovery-audit:{args.action_class}:{args.phase}",
        detail=f"{args.summary} | {args.detail}",
        source=args.source,
        phase=args.phase,
    )

    if not ok_inc:
        payload = {
            "ts": ts,
            "sink": "incident",
            "ok": False,
            "taskId": args.task_id,
            "actionClass": args.action_class,
            "phase": args.phase,
            "runId": args.run_id or None,
            "error": inc_msg,
            "fallback": str(FALLBACK_DIAG),
        }
        _fallback_diag(payload)
        print(json.dumps(payload), file=sys.stderr)
        return 21

    out = {
        "ok": True,
        "taskId": args.task_id,
        "actionClass": args.action_class,
        "phase": args.phase,
        "runId": args.run_id or None,
        "taskLog": "written",
        "incident": inc_msg,
    }
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
