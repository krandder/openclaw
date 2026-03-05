#!/usr/bin/env python3
"""Infrastructure drift reconciler.

Compares live machine state against infra/infrastructure-manifest.yaml
and reports discrepancies as incidents.

Exit codes:
    0 — no drift detected
    1 — drift detected (findings reported)
    2 — reconciler error (manifest missing, parse error, etc.)

Usage:
    python scripts/infra_drift_reconciler.py [--dry-run]
"""
from __future__ import annotations

import fnmatch
import re
import os
import subprocess
import sys
from pathlib import Path

import yaml

WORKSPACE = Path(os.environ.get(
    "OPENCLAW_STATE_DIR",
    f"{os.environ['HOME']}/.openclaw/workspace",
))
MANIFEST_PATH = WORKSPACE / "infra" / "infrastructure-manifest.yaml"

sys.path.insert(0, str(WORKSPACE / "scripts"))
from incident import append_incident  # noqa: E402

SOURCE = "drift-reconciler"

# Patterns for undeclared-service detection (catches rogue services)
WATCHED_PATTERNS = ["openclaw-*", "task*", "colony-*", "dashboard-*", "*-bot*"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run_cmd(args: list[str], timeout: int = 10) -> tuple[str, int]:
    """Run a command, return (stdout.strip(), returncode)."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip(), r.returncode
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return str(exc), 1


def systemd_state(name: str, user: bool) -> dict[str, str]:
    """Return {'active': ..., 'enabled': ...} for a systemd unit."""
    prefix = ["systemctl", "--user"] if user else ["sudo", "systemctl"]
    active, _ = run_cmd(prefix + ["is-active", name])
    enabled, _ = run_cmd(prefix + ["is-enabled", name])
    return {"active": active, "enabled": enabled}


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_systemd_services(manifest: dict, key: str, user: bool) -> list[dict]:
    """Check declared systemd services against live state."""
    findings: list[dict] = []

    for entry in manifest.get(key, []):
        name = entry["name"]
        expected = entry["expected"]
        state = systemd_state(name, user)

        if expected == "enabled":
            if state["active"] != "active":
                findings.append({
                    "check": key, "name": name,
                    "expected": "active",
                    "actual": state["active"],
                    "severity": "warning",
                    "detail": f"is-enabled={state['enabled']}",
                })
            if state["enabled"] not in ("enabled", "enabled-runtime"):
                findings.append({
                    "check": key, "name": name,
                    "expected": "enabled",
                    "actual": state["enabled"],
                    "severity": "warning",
                    "detail": f"is-active={state['active']}",
                })

        elif expected == "dead":
            if state["active"] in ("active", "activating", "reloading"):
                findings.append({
                    "check": key, "name": name,
                    "expected": "dead",
                    "actual": f"{state['active']} (enabled={state['enabled']})",
                    "severity": "error",
                    "detail": entry.get("note", ""),
                })
            # Supplementary: for user-level dead entries, check for orphan
            # processes running outside systemd. Skip for system-level entries
            # (pgrep can't distinguish user vs system scope).
            if user:
                svc_base = name.replace(".service", "")
                pgrep_out, rc = run_cmd(["pgrep", "-a", "-f", svc_base])
                if rc == 0 and state["active"] not in ("active", "activating"):
                    # Filter out log-viewing processes (false positives).
                    # A process is considered a log viewer if its first command
                    # is a known viewer, OR if svc_base only appears inside a
                    # log file path (e.g. bash -c 'tail -f ...taskcore-daemon.log').
                    _LOG_VIEWERS = {"tail", "less", "more", "cat", "grep", "vim", "nano", "view"}
                    real_procs = []
                    for pline in pgrep_out.splitlines():
                        parts = pline.split(None, 1)
                        if len(parts) < 2:
                            continue
                        cmdline = parts[1]
                        cmd_name = cmdline.split()[0].rsplit("/", 1)[-1] if cmdline.split() else ""
                        if cmd_name in _LOG_VIEWERS:
                            continue
                        # Check if svc_base only appears inside log-related paths
                        # by testing each whitespace-delimited token containing svc_base
                        all_log_refs = True
                        for token in cmdline.split():
                            if svc_base in token:
                                if ".log" not in token and "/logs/" not in token and "/log/" not in token:
                                    all_log_refs = False
                                    break
                        if all_log_refs:
                            continue
                        real_procs.append(pline)
                    if real_procs:
                        findings.append({
                            "check": key, "name": name,
                            "expected": "no matching process",
                            "actual": f"{len(real_procs)} process(es) via pgrep",
                            "severity": "warning",
                            "detail": f"systemd says {state['active']} but pgrep -f '{svc_base}' found {len(real_procs)} real match(es)",
                        })

        elif expected == "static":
            if state["enabled"] in ("not-found",):
                findings.append({
                    "check": key, "name": name,
                    "expected": "static (unit exists)",
                    "actual": "not-found",
                    "severity": "warning",
                })

    return findings


def check_systemd_timers(manifest: dict) -> list[dict]:
    """Check declared user timers."""
    findings: list[dict] = []

    for entry in manifest.get("systemd_user_timers", []):
        name = entry["name"]
        expected = entry["expected"]
        state = systemd_state(name, user=True)

        if expected == "enabled":
            if state["active"] != "active":
                findings.append({
                    "check": "systemd_user_timers", "name": name,
                    "expected": "active",
                    "actual": state["active"],
                    "severity": "warning",
                })
            if state["enabled"] != "enabled":
                findings.append({
                    "check": "systemd_user_timers", "name": name,
                    "expected": "enabled",
                    "actual": state["enabled"],
                    "severity": "warning",
                })

    return findings


def check_cron(manifest: dict) -> list[dict]:
    """Check user and root crontabs."""
    findings: list[dict] = []

    # --- User crontab ---
    user_cron, rc = run_cmd(["crontab", "-l"])
    cron_lines = []
    if rc == 0:
        cron_lines = [
            ln.strip() for ln in user_cron.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]

    for entry in manifest.get("cron_user", []):
        pattern = entry["command_contains"]
        schedule = entry.get("schedule", "")
        if not any(pattern in line for line in cron_lines):
            findings.append({
                "check": "cron_user",
                "name": f"cron: {pattern}",
                "expected": f"present (schedule: {schedule})",
                "actual": "missing",
                "severity": "warning",
            })

    # Flag unexpected entries
    declared = [e["command_contains"] for e in manifest.get("cron_user", [])]
    for line in cron_lines:
        if not any(p in line for p in declared):
            findings.append({
                "check": "cron_user",
                "name": "undeclared cron entry",
                "expected": "not present",
                "actual": line[:120],
                "severity": "warning",
            })

    # --- Root crontab ---
    root_section = manifest.get("cron_root", {})
    if root_section.get("expected_empty", False):
        root_cron, rc = run_cmd(["sudo", "crontab", "-l"])
        if rc == 0 and root_cron.strip():
            root_lines = [
                ln for ln in root_cron.splitlines()
                if ln.strip() and not ln.strip().startswith("#")
                and "no crontab" not in ln.lower()
            ]
            if root_lines:
                findings.append({
                    "check": "cron_root",
                    "name": "root crontab",
                    "expected": "empty",
                    "actual": f"{len(root_lines)} entries",
                    "severity": "warning",
                    "detail": root_lines[0][:120],
                })

    return findings


def check_undeclared_services(manifest: dict) -> list[dict]:
    """Detect user services matching watched patterns that aren't declared."""
    findings: list[dict] = []

    declared = set()
    for key in ("systemd_user_services", "systemd_user_timers"):
        for entry in manifest.get(key, []):
            declared.add(entry["name"])

    out, rc = run_cmd([
        "systemctl", "--user", "list-unit-files",
        "--type=service", "--no-legend", "--plain",
    ])
    if rc != 0:
        return findings

    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        unit_name = parts[0]
        if unit_name in declared:
            continue
        if any(fnmatch.fnmatch(unit_name, pat) for pat in WATCHED_PATTERNS):
            findings.append({
                "check": "undeclared_service",
                "name": unit_name,
                "expected": "declared in manifest",
                "actual": "not declared",
                "severity": "warning",
                "detail": "Matches watched pattern but missing from infrastructure manifest",
            })

    return findings


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    dry_run = "--dry-run" in sys.argv

    if not MANIFEST_PATH.exists():
        print(f"ERROR: manifest not found: {MANIFEST_PATH}", file=sys.stderr)
        return 2

    with open(MANIFEST_PATH) as f:
        manifest = yaml.safe_load(f)

    version = manifest.get("version", "?")
    print(f"Infrastructure drift reconciler — manifest v{version}")
    print(f"Manifest: {MANIFEST_PATH}")
    if dry_run:
        print("(dry-run — incidents will NOT be written)")
    print()

    all_findings: list[dict] = []
    all_findings.extend(check_systemd_services(manifest, "systemd_user_services", user=True))
    all_findings.extend(check_systemd_timers(manifest))
    all_findings.extend(check_systemd_services(manifest, "systemd_system_services", user=False))
    all_findings.extend(check_cron(manifest))
    all_findings.extend(check_undeclared_services(manifest))

    if not all_findings:
        print("No drift detected — all infrastructure matches manifest.")
        return 0

    print(f"{len(all_findings)} drift finding(s):\n")
    for finding in all_findings:
        sev = finding["severity"].upper()
        print(f"  [{sev}] {finding['check']}: {finding['name']}")
        print(f"         expected: {finding['expected']}")
        print(f"         actual:   {finding['actual']}")
        if finding.get("detail"):
            print(f"         detail:   {finding['detail']}")
        print()

        if not dry_run:
            append_incident(
                finding["severity"],
                "config-error",
                f"Drift: {finding['name']} — expected {finding['expected']}, got {finding['actual']}",
                source=SOURCE,
                tags=["drift", finding["check"]],
                context={
                    "check": finding["check"],
                    "name": finding["name"],
                    "expected": finding["expected"],
                    "actual": finding["actual"],
                },
            )

    return 1


if __name__ == "__main__":
    sys.exit(main())
