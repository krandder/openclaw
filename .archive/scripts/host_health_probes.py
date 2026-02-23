#!/usr/bin/env python3
"""Deterministic host health probes.

- Writes a compact JSON snapshot to: data/host-health/probes.json
- Emits NO_REPLY when everything is healthy (quiet by default)
- Emits one-line WARN/CRITICAL summary if anything is unhealthy

Designed to be fast (<1s) and safe to call from cron/systemd timers.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

OUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data",
    "host-health",
    "probes.json",
)

DEFAULT_SERVICES = [
    "openclaw-gateway.service",
    "task-dashboard.service",
    "whatsapp-personal-listener.service",
    "openclaw-chromium.service",
]


@dataclass
class Finding:
    level: str  # CLEAR|WARN|CRITICAL
    code: str
    message: str


def _run(cmd: List[str], timeout: float = 2.0) -> Tuple[int, str, str]:
    p = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def systemctl_is_active(unit: str) -> Optional[str]:
    try:
        rc, out, _ = _run(["systemctl", "--user", "is-active", unit], timeout=2.0)
        if rc == 0:
            return out or "active"
        return out or "inactive"
    except Exception:
        return None


def read_meminfo_kb() -> Dict[str, int]:
    out: Dict[str, int] = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                parts = v.strip().split()
                if not parts:
                    continue
                try:
                    out[k] = int(parts[0])
                except ValueError:
                    pass
    except FileNotFoundError:
        pass
    return out


def snapshot(services: List[str]) -> Tuple[Dict[str, Any], List[Finding]]:
    findings: List[Finding] = []

    # Disk
    du = shutil.disk_usage("/")
    disk_used_pct = (du.used / du.total) * 100 if du.total else 0.0
    if disk_used_pct >= 95:
        findings.append(Finding("CRITICAL", "disk_usage", f"Disk usage {disk_used_pct:.1f}%"))
    elif disk_used_pct >= 90:
        findings.append(Finding("WARN", "disk_usage", f"Disk usage {disk_used_pct:.1f}%"))

    # Memory
    mem = read_meminfo_kb()
    mem_total_kb = mem.get("MemTotal", 0)
    mem_avail_kb = mem.get("MemAvailable", 0)
    mem_avail_pct = (mem_avail_kb / mem_total_kb) * 100 if mem_total_kb else None
    if mem_avail_pct is not None:
        if mem_avail_pct <= 5:
            findings.append(Finding("CRITICAL", "mem_available", f"MemAvailable {mem_avail_pct:.1f}%"))
        elif mem_avail_pct <= 10:
            findings.append(Finding("WARN", "mem_available", f"MemAvailable {mem_avail_pct:.1f}%"))

    # CPU load
    try:
        load1, load5, load15 = os.getloadavg()
    except OSError:
        load1 = load5 = load15 = None

    # Services
    svc_status: Dict[str, Any] = {}
    for s in services:
        status = systemctl_is_active(s)
        svc_status[s] = status
        if status not in ("active", "activating"):
            findings.append(Finding("CRITICAL", "service_down", f"Service not active: {s} ({status})"))

    # Gateway port quick check (best-effort)
    gateway_listening = None
    try:
        rc, out, _ = _run(["bash", "-lc", "ss -ltnH | awk '{print $4}' | grep -E ':(18801|3000|8080)$' | sort -u"], timeout=2.0)
        gateway_listening = out.splitlines() if out else []
    except Exception:
        gateway_listening = None

    snap: Dict[str, Any] = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "disk": {
            "totalBytes": du.total,
            "usedBytes": du.used,
            "freeBytes": du.free,
            "usedPct": round(disk_used_pct, 2),
        },
        "mem": {
            "memTotalKb": mem_total_kb,
            "memAvailableKb": mem_avail_kb,
            "memAvailablePct": round(mem_avail_pct, 2) if mem_avail_pct is not None else None,
        },
        "cpu": {
            "load1": load1,
            "load5": load5,
            "load15": load15,
        },
        "services": svc_status,
        "ports": {
            "listening": gateway_listening,
        },
        "findings": [f.__dict__ for f in findings],
    }

    return snap, findings


def main(argv: List[str]) -> int:
    services = DEFAULT_SERVICES
    if "--services" in argv:
        i = argv.index("--services")
        services = [s.strip() for s in argv[i + 1].split(",") if s.strip()]

    snap, findings = snapshot(services)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2, sort_keys=True)
        f.write("\n")

    if not findings:
        print("NO_REPLY")
        return 0

    # Highest severity summary line
    sev_order = {"CRITICAL": 2, "WARN": 1, "CLEAR": 0}
    findings_sorted = sorted(findings, key=lambda x: sev_order.get(x.level, 0), reverse=True)
    top = findings_sorted[0]
    print(f"{top.level}: {top.code} {top.message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
