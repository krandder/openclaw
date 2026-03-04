#!/usr/bin/env python3
"""Session delivery guard — validates deliveryContext on all group sessions.

For any group session with a missing or inconsistent delivery target:
  1. Logs an incident
  2. Clears delivery fields so the gateway can't send to the wrong place

Run via cron every 5 minutes. Safe to run repeatedly (idempotent).
"""

import json
import sys
import subprocess
from pathlib import Path
from datetime import datetime, timezone

AGENTS_DIR = Path.home() / ".openclaw/agents"
TELEGRAM_AGENTS = ["hermes", "ceo"]
INCIDENT_SCRIPT = Path.home() / ".openclaw/workspace/scripts/incident.py"


def log_incident(summary: str, detail: str = ""):
    """Log via incident.py if available, else stderr."""
    if INCIDENT_SCRIPT.exists():
        cmd = [
            sys.executable, str(INCIDENT_SCRIPT),
            "--severity", "warning",
            "--category", "data-inconsistency",
            "--source", "session-delivery-guard",
            "--summary", summary,
        ]
        if detail:
            cmd += ["--detail", detail[:2000]]
        subprocess.run(cmd, timeout=10, capture_output=True)
    print(f"[WARN] {summary}", file=sys.stderr)


def check_agent(agent_name: str) -> int:
    """Check all group sessions for an agent. Returns count of issues fixed."""
    sess_path = AGENTS_DIR / agent_name / "sessions" / "sessions.json"
    if not sess_path.exists():
        return 0

    try:
        data = json.loads(sess_path.read_text())
    except PermissionError:
        return 0  # file owned by another user (e.g. taskcore); skip silently
    except Exception as e:
        log_incident(
            f"Cannot parse {agent_name} sessions.json",
            str(e)[:200],
        )
        return 0

    fixed = 0
    dirty = False

    for key, entry in data.items():
        if ":group:" not in key:
            continue

        dc = entry.get("deliveryContext") or {}
        dc_to = dc.get("to")
        last_to = entry.get("lastTo")

        # Extract expected group ID from session key
        # Key format: agent:<agentId>:telegram:group:<groupId>
        parts = key.split(":")
        expected_group_id = parts[-1] if len(parts) >= 5 else None

        issues = []

        # Check 1: deliveryContext.to must exist
        if not dc_to:
            issues.append("deliveryContext.to is missing")

        # Check 2: if deliveryContext.to exists, it must match the session key's group ID
        if dc_to and expected_group_id:
            if expected_group_id not in dc_to:
                issues.append(
                    f"deliveryContext.to={dc_to} doesn't match session key group={expected_group_id}"
                )

        # Check 3: lastTo must be consistent with deliveryContext.to
        if dc_to and last_to and dc_to != last_to:
            issues.append(f"lastTo={last_to} != deliveryContext.to={dc_to}")

        if not issues:
            continue

        # Safety: clear delivery fields so nothing can route to wrong place
        display = entry.get("displayName", key)
        detail = f"session={key} display={display} issues={issues}"
        log_incident(
            f"Group session {display} has broken delivery target — cleared for safety",
            detail,
        )

        entry["deliveryContext"] = {"channel": "telegram"}
        entry["lastTo"] = None
        entry["lastAccountId"] = None
        entry["lastChannel"] = None
        data[key] = entry
        dirty = True
        fixed += 1

    if dirty:
        sess_path.write_text(json.dumps(data, ensure_ascii=False))

    return fixed


def main():
    total_fixed = 0
    for agent in TELEGRAM_AGENTS:
        total_fixed += check_agent(agent)

    if total_fixed:
        print(f"Fixed {total_fixed} broken group session(s)", file=sys.stderr)
    else:
        print("All group sessions OK", file=sys.stderr)


if __name__ == "__main__":
    main()
