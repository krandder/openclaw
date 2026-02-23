#!/usr/bin/env python3
"""Lightweight anomaly detection for host metrics.

Goal: detect *unexpected changes* (spikes/drops) in basic health metrics without
hardcoding only absolute thresholds.

Behavior:
- Reads current metrics (same primitives as host_safety_probe).
- Maintains an EWMA baseline + EWM variance in data/host_metrics_anomaly_state.json.
- Emits a single-line message only when:
  - z-score magnitude crosses threshold AND
  - the anomalous signal is stable enough (min samples) AND
  - it's a new anomaly (state transition) to avoid spam.

Outputs:
- NO_REPLY
- HOST_ANOMALY WARN | ...
- HOST_ANOMALY CLEAR (recovered) | ...

This script is deterministic and intended for cron/systemd timers.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import time
from dataclasses import dataclass, asdict
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
STATE_PATH = WORKSPACE / "data" / "host_metrics_anomaly_state.json"


@dataclass
class Snapshot:
    ts: float
    mem_available_pct: float
    load_ratio: float
    disk_root_used_pct: float


def sh(cmd: list[str], timeout: float = 3.0) -> str:
    return subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=timeout).strip()


def read_mem_available_pct() -> float:
    meminfo = Path("/proc/meminfo").read_text()
    d: dict[str, int] = {}
    for line in meminfo.splitlines():
        m = re.match(r"^(\w+):\s+(\d+)", line)
        if m:
            d[m.group(1)] = int(m.group(2))
    mem_total = d.get("MemTotal")
    mem_avail = d.get("MemAvailable")
    if not mem_total or not mem_avail:
        raise RuntimeError("missing MemTotal/MemAvailable in /proc/meminfo")
    return (mem_avail / mem_total) * 100.0


def read_load_ratio() -> float:
    la = Path("/proc/loadavg").read_text().split()
    load1 = float(la[0])
    cores = os.cpu_count() or 1
    return load1 / max(1, cores)


def read_disk_root_used_pct() -> float:
    out = sh(["/bin/df", "-P", "/"], timeout=3.0)
    lines = out.splitlines()
    if len(lines) < 2:
        raise RuntimeError("df output too short")
    cap = lines[1].split()[4]
    if not cap.endswith("%"):
        raise RuntimeError(f"unexpected df capacity field: {cap}")
    return float(cap[:-1])


def collect() -> Snapshot:
    return Snapshot(
        ts=time.time(),
        mem_available_pct=read_mem_available_pct(),
        load_ratio=read_load_ratio(),
        disk_root_used_pct=read_disk_root_used_pct(),
    )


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


def ew_update(mu: float, var: float, x: float, alpha: float) -> tuple[float, float]:
    # Exponentially-weighted mean/variance update.
    # var is EW variance around mu.
    mu2 = (1 - alpha) * mu + alpha * x
    # use previous mean for variance update (stable enough for EW use-case)
    var2 = (1 - alpha) * var + alpha * (x - mu) ** 2
    return mu2, var2


def zscore(x: float, mu: float, var: float) -> float:
    sd = math.sqrt(max(var, 1e-9))
    return (x - mu) / sd


def fmt(s: Snapshot, level: str, triggers: list[str], zs: dict[str, float]) -> str:
    return (
        f"HOST_ANOMALY {level} | MemAvail={s.mem_available_pct:.1f}% load_ratio={s.load_ratio:.2f} "
        f"disk_root_used={s.disk_root_used_pct:.1f}% | z={{mem:{zs['mem']:.2f},load:{zs['load']:.2f},disk:{zs['disk']:.2f}}} "
        f"| triggers={','.join(triggers) if triggers else 'none'}"
    )


def main() -> int:
    # Tunables: conservative defaults for low-noise ops.
    alpha = 0.20
    min_samples = 12
    z_warn = 3.5

    s = collect()
    st = load_state()

    baseline = st.get("baseline") or {}
    n = int(st.get("n") or 0)

    # Initialize baseline on first run.
    if not baseline:
        baseline = {
            "mem": {"mu": s.mem_available_pct, "var": 1.0},
            "load": {"mu": s.load_ratio, "var": 0.01},
            "disk": {"mu": s.disk_root_used_pct, "var": 0.25},
        }
        st = {"n": 1, "baseline": baseline, "level": "CLEAR", "ts": s.ts}
        save_state(st)
        print("NO_REPLY")
        return 0

    # Compute z-scores against existing baseline (before update).
    zs = {
        "mem": zscore(s.mem_available_pct, baseline["mem"]["mu"], baseline["mem"]["var"]),
        "load": zscore(s.load_ratio, baseline["load"]["mu"], baseline["load"]["var"]),
        "disk": zscore(s.disk_root_used_pct, baseline["disk"]["mu"], baseline["disk"]["var"]),
    }

    triggers: list[str] = []
    if n >= min_samples:
        # mem anomaly: either big drop or big rise (but drops matter more). still treat symmetric.
        if abs(zs["mem"]) >= z_warn:
            triggers.append(f"mem_z={zs['mem']:.2f}")
        if abs(zs["load"]) >= z_warn:
            triggers.append(f"load_z={zs['load']:.2f}")
        if abs(zs["disk"]) >= z_warn:
            triggers.append(f"disk_z={zs['disk']:.2f}")

    level = "WARN" if triggers else "CLEAR"
    prev = st.get("level") or "CLEAR"

    # Update baseline after classification so anomalies don't immediately self-heal.
    baseline["mem"]["mu"], baseline["mem"]["var"] = ew_update(
        baseline["mem"]["mu"], baseline["mem"]["var"], s.mem_available_pct, alpha
    )
    baseline["load"]["mu"], baseline["load"]["var"] = ew_update(
        baseline["load"]["mu"], baseline["load"]["var"], s.load_ratio, alpha
    )
    baseline["disk"]["mu"], baseline["disk"]["var"] = ew_update(
        baseline["disk"]["mu"], baseline["disk"]["var"], s.disk_root_used_pct, alpha
    )

    st_out = {"n": n + 1, "baseline": baseline, "level": level, "ts": s.ts, "last": asdict(s)}
    save_state(st_out)

    # Anti-noise: emit only on state transitions.
    # - CLEAR->CLEAR: quiet
    # - WARN->WARN: quiet (avoid spam if anomaly persists)
    # - CLEAR->WARN: emit WARN once
    # - WARN->CLEAR: emit recovered once
    if level == prev:
        print("NO_REPLY")
        return 0

    msg = fmt(s, level, triggers, zs)
    if level == "CLEAR" and prev == "WARN":
        msg = "HOST_ANOMALY CLEAR (recovered) | " + msg.split(" | ", 1)[1]

    print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
