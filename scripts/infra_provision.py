#!/usr/bin/env python3
"""Atomic infrastructure provisioning.

Symlinks a systemd unit into ~/.config/systemd/user/, enables it, and updates
infra/infrastructure-manifest.yaml in one atomic operation. Agents can't
forget the manifest because it's a side effect of the install action.

Usage:
    python scripts/infra_provision.py install <unit-file> [--start] [--expected enabled|dead|static]
    python scripts/infra_provision.py uninstall <service-name> [--stop]
    python scripts/infra_provision.py status [<service-name>]
    python scripts/infra_provision.py sync
"""
from __future__ import annotations

import argparse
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
SYSTEMD_DIR = Path.home() / ".config" / "systemd" / "user"
REPO_UNIT_DIR = WORKSPACE / "infra" / "host" / "systemd"

MANIFEST_HEADER = """\
# Infrastructure Manifest — single source of truth for all out-of-repo
# infrastructure this project owns on the host machine.
#
# The drift reconciler (scripts/infra_drift_reconciler.py) checks live state
# against this file and reports discrepancies as incidents.
#
# expected values:
#   enabled  — service/timer should be enabled and active
#   dead     — should not be running (disabled, masked, or absent)
#   static   — timer-triggered oneshot; just verify unit file exists

"""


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


def systemd_state(name: str) -> dict[str, str]:
    """Return {'active': ..., 'enabled': ...} for a user systemd unit."""
    active, _ = run_cmd(["systemctl", "--user", "is-active", name])
    enabled, _ = run_cmd(["systemctl", "--user", "is-enabled", name])
    return {"active": active, "enabled": enabled}


def daemon_reload() -> None:
    run_cmd(["systemctl", "--user", "daemon-reload"])


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        print(f"ERROR: manifest not found: {MANIFEST_PATH}", file=sys.stderr)
        sys.exit(2)
    with open(MANIFEST_PATH) as f:
        return yaml.safe_load(f)


def save_manifest(manifest: dict) -> None:
    raw = yaml.dump(manifest, default_flow_style=False, sort_keys=False)
    with open(MANIFEST_PATH, "w") as f:
        f.write(MANIFEST_HEADER)
        f.write(raw)


def unit_type(name: str) -> str:
    """Determine manifest section key from unit name."""
    if name.endswith(".timer"):
        return "systemd_user_timers"
    return "systemd_user_services"


def find_manifest_entry(manifest: dict, name: str) -> tuple[str, int | None]:
    """Find entry in manifest. Returns (section_key, index) or (section_key, None)."""
    section = unit_type(name)
    for i, entry in enumerate(manifest.get(section, [])):
        if entry["name"] == name:
            return section, i
    return section, None


def repo_unit_path(unit_file: Path) -> str:
    """Return repo-relative path for a unit file."""
    try:
        return str(unit_file.resolve().relative_to(WORKSPACE))
    except ValueError:
        return str(unit_file)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_install(args: argparse.Namespace) -> int:
    unit_file = Path(args.unit_file)

    # Resolve relative to CWD, then verify it's under the repo systemd dir
    if not unit_file.is_absolute():
        unit_file = (WORKSPACE / unit_file).resolve()
    else:
        unit_file = unit_file.resolve()

    if not unit_file.exists():
        print(f"ERROR: unit file not found: {unit_file}", file=sys.stderr)
        return 1

    if not str(unit_file).startswith(str(REPO_UNIT_DIR)):
        print(f"ERROR: unit file must be under {REPO_UNIT_DIR}", file=sys.stderr)
        return 1

    name = unit_file.name
    expected = args.expected
    symlink_dest = SYSTEMD_DIR / name

    # 1. Symlink
    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    if symlink_dest.is_symlink():
        current_target = symlink_dest.resolve()
        if current_target == unit_file:
            print(f"  symlink: {name} -> already correct")
        else:
            symlink_dest.unlink()
            symlink_dest.symlink_to(unit_file)
            print(f"  symlink: {name} -> updated (was {current_target})")
    elif symlink_dest.exists():
        # Existing regular file (copy from setup.sh) — replace with symlink
        symlink_dest.unlink()
        symlink_dest.symlink_to(unit_file)
        print(f"  symlink: {name} -> replaced copy with symlink")
    else:
        symlink_dest.symlink_to(unit_file)
        print(f"  symlink: {name} -> created")

    # 2. daemon-reload
    daemon_reload()

    # 3. Enable (unless expected dead)
    if expected != "dead":
        out, rc = run_cmd(["systemctl", "--user", "enable", name])
        if rc == 0:
            print(f"  enable:  {name} -> ok")
        else:
            print(f"  enable:  {name} -> FAILED ({out})")

    # 4. Start if requested
    if args.start and expected != "dead":
        out, rc = run_cmd(["systemctl", "--user", "start", name])
        if rc == 0:
            print(f"  start:   {name} -> ok")
        else:
            print(f"  start:   {name} -> FAILED ({out})")

    # 5. Update manifest
    manifest = load_manifest()
    section, idx = find_manifest_entry(manifest, name)

    entry = {
        "name": name,
        "expected": expected,
        "repo_unit": repo_unit_path(unit_file),
    }

    if idx is not None:
        # Preserve existing note if any
        old = manifest[section][idx]
        if "note" in old:
            entry["note"] = old["note"]
        manifest[section][idx] = entry
        print(f"  manifest: updated {section}[{idx}]")
    else:
        manifest.setdefault(section, []).append(entry)
        print(f"  manifest: added to {section}")

    save_manifest(manifest)
    print(f"\nInstalled: {name} (expected: {expected})")
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    name = args.service_name

    # 1. Disable
    out, rc = run_cmd(["systemctl", "--user", "disable", name])
    if rc == 0:
        print(f"  disable: {name} -> ok")
    else:
        print(f"  disable: {name} -> {out}")

    # 2. Stop if requested
    if args.stop:
        out, rc = run_cmd(["systemctl", "--user", "stop", name])
        if rc == 0:
            print(f"  stop:    {name} -> ok")
        else:
            print(f"  stop:    {name} -> {out}")

    # 3. Remove symlink
    symlink_dest = SYSTEMD_DIR / name
    if symlink_dest.is_symlink():
        symlink_dest.unlink()
        print(f"  symlink: {name} -> removed")
    elif symlink_dest.exists():
        symlink_dest.unlink()
        print(f"  file:    {name} -> removed")
    else:
        print(f"  symlink: {name} -> not present")

    # 4. daemon-reload
    daemon_reload()

    # 5. Update manifest to dead (keep for audit trail)
    manifest = load_manifest()
    section, idx = find_manifest_entry(manifest, name)

    if idx is not None:
        manifest[section][idx]["expected"] = "dead"
        print(f"  manifest: {section}[{idx}] -> expected: dead")
    else:
        manifest.setdefault(section, []).append({
            "name": name,
            "expected": "dead",
        })
        print(f"  manifest: added to {section} as dead")

    save_manifest(manifest)
    print(f"\nUninstalled: {name}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    manifest = load_manifest()

    if args.service_name:
        name = args.service_name
        section, idx = find_manifest_entry(manifest, name)
        state = systemd_state(name)

        print(f"Unit: {name}")
        print(f"  Live state:  active={state['active']}  enabled={state['enabled']}")

        if idx is not None:
            entry = manifest[section][idx]
            print(f"  Manifest:    expected={entry['expected']}  section={section}")
            if entry.get("repo_unit"):
                print(f"  Repo unit:   {entry['repo_unit']}")
            if entry.get("note"):
                print(f"  Note:        {entry['note']}")
        else:
            print(f"  Manifest:    NOT DECLARED")

        # Check symlink
        symlink_dest = SYSTEMD_DIR / name
        if symlink_dest.is_symlink():
            print(f"  Installed:   symlink -> {symlink_dest.resolve()}")
        elif symlink_dest.exists():
            print(f"  Installed:   file (copy)")
        else:
            print(f"  Installed:   not present")

        return 0

    # No name: show all manifest entries with live state
    print(f"{'NAME':<45} {'EXPECTED':<10} {'ACTIVE':<12} {'ENABLED':<12}")
    print("-" * 79)

    for section_key in ("systemd_user_services", "systemd_user_timers"):
        for entry in manifest.get(section_key, []):
            name = entry["name"]
            state = systemd_state(name)
            print(f"{name:<45} {entry['expected']:<10} {state['active']:<12} {state['enabled']:<12}")

    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    actions: list[str] = []

    for section_key in ("systemd_user_services", "systemd_user_timers"):
        for entry in manifest.get(section_key, []):
            name = entry["name"]
            expected = entry["expected"]
            repo_unit = entry.get("repo_unit")

            if expected in ("enabled", "static") and repo_unit:
                unit_file = (WORKSPACE / repo_unit).resolve()
                if not unit_file.exists():
                    print(f"  SKIP {name}: repo unit not found ({repo_unit})")
                    continue

                symlink_dest = SYSTEMD_DIR / name
                need_symlink = False

                if symlink_dest.is_symlink():
                    if symlink_dest.resolve() != unit_file:
                        symlink_dest.unlink()
                        need_symlink = True
                elif symlink_dest.exists():
                    # Copy exists — don't replace during sync (conservative)
                    pass
                else:
                    need_symlink = True

                if need_symlink:
                    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
                    symlink_dest.symlink_to(unit_file)
                    actions.append(f"symlink {name}")
                    print(f"  symlink: {name} -> {unit_file}")

                if expected == "enabled":
                    state = systemd_state(name)
                    if state["enabled"] not in ("enabled", "enabled-runtime"):
                        run_cmd(["systemctl", "--user", "enable", name])
                        actions.append(f"enable {name}")
                        print(f"  enable:  {name}")

            elif expected == "dead":
                state = systemd_state(name)
                if state["enabled"] in ("enabled", "enabled-runtime"):
                    run_cmd(["systemctl", "--user", "disable", name])
                    actions.append(f"disable {name}")
                    print(f"  disable: {name}")

    if actions:
        daemon_reload()
        print(f"\nSync complete: {len(actions)} action(s)")
    else:
        print("Sync complete: nothing to do")

    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Atomic infrastructure provisioning",
        prog="infra_provision.py",
    )
    sub = parser.add_subparsers(dest="command")

    # install
    p_install = sub.add_parser("install", help="Install a unit file")
    p_install.add_argument("unit_file", help="Path to unit file (under infra/host/systemd/)")
    p_install.add_argument("--start", action="store_true", help="Start the unit after enabling")
    p_install.add_argument("--expected", default="enabled",
                           choices=["enabled", "dead", "static"],
                           help="Expected state in manifest (default: enabled)")

    # uninstall
    p_uninstall = sub.add_parser("uninstall", help="Uninstall a service")
    p_uninstall.add_argument("service_name", help="Service/timer name (e.g. foo.service)")
    p_uninstall.add_argument("--stop", action="store_true", help="Stop the unit before disabling")

    # status
    p_status = sub.add_parser("status", help="Show status of services")
    p_status.add_argument("service_name", nargs="?", help="Service name (omit for all)")

    # sync
    sub.add_parser("sync", help="Bootstrap from manifest: ensure symlinks and enable states")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 1

    dispatch = {
        "install": cmd_install,
        "uninstall": cmd_uninstall,
        "status": cmd_status,
        "sync": cmd_sync,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
