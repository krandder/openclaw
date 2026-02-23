#!/usr/bin/env python3
"""Deterministic host safety probe.

Outputs either:
- NO_REPLY (healthy, no state change)
- A single-line WARN/CRITICAL/CLEAR message with exact metrics + triggers

This is intended to be called from cron jobs to avoid LLM overhead.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
STATE_PATH = WORKSPACE / "data" / "host_safety_state.json"
SAFE_MODE_PATH = WORKSPACE / "data" / "safe_mode.json"


@dataclass
class Metrics:
    mem_available_pct: float
    swap_used_pct: float | None
    load1: float
    cpu_cores: int
    load_ratio: float
    disk_root_used_pct: float
    restart_events_10m: int
    restart_events_30m: int
    oom_events_30m: int


def sh(cmd: list[str], timeout: float = 3.0) -> str:
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=timeout).strip()


def read_mem_available_pct() -> float:
    meminfo = (WORKSPACE / "/proc/meminfo").read_text() if False else Path("/proc/meminfo").read_text()
    # kB
    d = {}
    for line in meminfo.splitlines():
        m = re.match(r"^(\w+):\s+(\d+)", line)
        if m:
            d[m.group(1)] = int(m.group(2))
    mem_total = d.get("MemTotal")
    mem_avail = d.get("MemAvailable")
    if not mem_total or not mem_avail:
        raise RuntimeError("missing MemTotal/MemAvailable in /proc/meminfo")
    return (mem_avail / mem_total) * 100.0


def read_swap_used_pct() -> float | None:
    # No swap configured => None
    try:
        out = sh(["/sbin/swapon", "--noheadings", "--bytes", "--show=SIZE,USED"], timeout=2.0)
    except Exception:
        # swapon may be absent in minimal images
        return None
    if not out:
        return None
    total = 0
    used = 0
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            total += int(parts[0])
            used += int(parts[1])
    if total <= 0:
        return None
    return (used / total) * 100.0


def read_load() -> tuple[float, int, float]:
    la = Path("/proc/loadavg").read_text().split()
    load1 = float(la[0])
    cores = os.cpu_count() or 1
    ratio = load1 / max(1, cores)
    return load1, cores, ratio


def read_disk_root_used_pct() -> float:
    out = sh(["/bin/df", "-P", "/"], timeout=3.0)
    lines = out.splitlines()
    if len(lines) < 2:
        raise RuntimeError("df output too short")
    # Filesystem 1024-blocks Used Available Capacity Mounted on
    parts = lines[1].split()
    cap = parts[4]
    if not cap.endswith("%"):
        raise RuntimeError(f"unexpected df capacity field: {cap}")
    return float(cap[:-1])


def journal_count(unit: str, since: str, pattern: str | None = None) -> int:
    cmd = ["/bin/journalctl", "-u", unit, "--since", since, "--no-pager"]
    try:
        out = sh(cmd, timeout=4.0)
    except Exception:
        return 0
    if not out:
        return 0
    if pattern is None:
        return len(out.splitlines())
    rx = re.compile(pattern)
    return sum(1 for line in out.splitlines() if rx.search(line))


def collect() -> Metrics:
    mem_available_pct = read_mem_available_pct()
    swap_used_pct = read_swap_used_pct()
    load1, cpu_cores, load_ratio = read_load()
    disk_root_used_pct = read_disk_root_used_pct()

    # counts: keep lightweight; journalctl itself is bounded by since.
    unit = "openclaw-gateway.service"
    restart_events_10m = journal_count(unit, "10 min ago", pattern=r"(Started|Starting) OpenClaw Gateway")
    restart_events_30m = journal_count(unit, "30 min ago", pattern=r"(Started|Starting) OpenClaw Gateway")
    oom_events_30m = journal_count(unit, "30 min ago", pattern=r"Out of memory|Killed process|oom-kill")

    return Metrics(
        mem_available_pct=mem_available_pct,
        swap_used_pct=swap_used_pct,
        load1=load1,
        cpu_cores=cpu_cores,
        load_ratio=load_ratio,
        disk_root_used_pct=disk_root_used_pct,
        restart_events_10m=restart_events_10m,
        restart_events_30m=restart_events_30m,
        oom_events_30m=oom_events_30m,
    )


def classify(m: Metrics) -> tuple[str, list[str]]:
    triggers: list[str] = []

    def gt(v: float | None, thr: float) -> bool:
        return v is not None and v > thr

    def lt(v: float | None, thr: float) -> bool:
        return v is not None and v < thr

    warn = False
    crit = False

    if lt(m.mem_available_pct, 20):
        warn = True
        triggers.append(f"MemAvailable<{20}%")
    if lt(m.mem_available_pct, 12):
        crit = True
        triggers.append(f"MemAvailable<{12}%")

    if gt(m.swap_used_pct, 25):
        warn = True
        triggers.append(f"SwapUsed>{25}%")
    if gt(m.swap_used_pct, 40):
        crit = True
        triggers.append(f"SwapUsed>{40}%")

    if m.disk_root_used_pct > 85:
        warn = True
        triggers.append(f"disk_root_used>{85}%")
    if m.disk_root_used_pct > 92:
        crit = True
        triggers.append(f"disk_root_used>{92}%")

    if m.load_ratio > 1.5:
        warn = True
        triggers.append(f"load_ratio>{1.5}")
    if m.load_ratio > 2.0:
        crit = True
        triggers.append(f"load_ratio>{2.0}")

    if m.oom_events_30m >= 1:
        crit = True
        triggers.append("oom_events_30m>=1")

    # Anti-noise: do not trigger CRITICAL for a single restart.
    if m.restart_events_10m >= 3:
        crit = True
        triggers.append("restart_events_10m>=3")
    if m.restart_events_30m >= 1:
        warn = True
        triggers.append("restart_events_30m>=1")

    if crit:
        level = "CRITICAL"
    elif warn:
        level = "WARN"
    else:
        level = "CLEAR"

    return level, triggers


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True))
    tmp.replace(STATE_PATH)


def write_safe_mode(level: str, triggers: list[str], msg: str) -> None:
    """Persist a simple host-wide safe-mode flag other jobs can consult.

    Semantics:
    - level CLEAR  => safeMode=false
    - level WARN/CRITICAL => safeMode=true

    This is intentionally tiny and deterministic.
    """
    SAFE_MODE_PATH.parent.mkdir(parents=True, exist_ok=True)
    safe = level in {"WARN", "CRITICAL"}
    payload = {
        "safeMode": safe,
        "level": level,
        "triggers": triggers,
        "updatedAt": time.time(),
        "message": msg,
    }
    tmp = SAFE_MODE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True))
    tmp.replace(SAFE_MODE_PATH)


def fmt(m: Metrics, level: str, triggers: list[str]) -> str:
    swap_str = "n/a" if m.swap_used_pct is None else f"{m.swap_used_pct:.1f}%"
    return (
        f"HOST_SAFETY {level} | MemAvail={m.mem_available_pct:.1f}% SwapUsed={swap_str} "
        f"load1={m.load1:.2f} cores={m.cpu_cores} load_ratio={m.load_ratio:.2f} "
        f"disk_root_used={m.disk_root_used_pct:.1f}% "
        f"restarts_10m={m.restart_events_10m} restarts_30m={m.restart_events_30m} "
        f"oom_30m={m.oom_events_30m} | triggers={','.join(triggers) if triggers else 'none'}"
    )


def main() -> int:
    m = collect()
    level, triggers = classify(m)

    state = load_state()
    prev_level = state.get("level")

    # Emit only on WARN/CRITICAL or state transitions.
    if level == "CLEAR" and prev_level in (None, "CLEAR"):
        save_state({"level": level, "ts": time.time()})
        # Keep safe-mode flag updated even on quiet CLEAR runs.
        write_safe_mode(level, triggers, fmt(m, level, triggers))
        print("NO_REPLY")
        return 0

    if level == prev_level and level == "CLEAR":
        print("NO_REPLY")
        return 0

    msg = fmt(m, level, triggers)

    # Special case: transition back to CLEAR should be explicit.
    if level == "CLEAR" and prev_level in ("WARN", "CRITICAL"):
        msg = "HOST_SAFETY CLEAR (recovered) | " + msg.split(" | ", 1)[1]

    save_state({"level": level, "ts": time.time(), "last": msg})
    write_safe_mode(level, triggers, msg)
    print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
