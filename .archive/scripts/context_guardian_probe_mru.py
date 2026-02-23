#!/usr/bin/env python3
"""Minimal reproducible unit for T127 split A (probe cache TTL behavior).

Runs context_guardian_probe.py for orchestrator-main twice in immediate sequence and
reports whether cached output path is working deterministically (same output and
second run faster or equal within tolerance).
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
PROBE = WORKSPACE / "scripts" / "context_guardian_probe.py"


def run_probe() -> tuple[int, str, float]:
    t0 = time.monotonic()
    p = subprocess.run([str(PROBE), "orchestrator-main"], capture_output=True, text=True, timeout=6.0)
    dt_ms = (time.monotonic() - t0) * 1000.0
    return p.returncode, (p.stdout or "").strip(), dt_ms


def main() -> int:
    if not PROBE.exists():
        print("ERROR missing_probe")
        return 2

    rc1, out1, ms1 = run_probe()
    rc2, out2, ms2 = run_probe()

    same = out1 == out2
    valid = out1 not in {"", "NO_REPLY"}
    cache_like = ms2 <= (ms1 * 1.25)

    print(f"run1 rc={rc1} ms={ms1:.1f} out={out1}")
    print(f"run2 rc={rc2} ms={ms2:.1f} out={out2}")
    print(f"same_output={str(same).lower()} cache_like={str(cache_like).lower()} valid={str(valid).lower()}")

    if rc1 != 0 or rc2 != 0:
        return 1
    if not valid:
        return 1
    if not same:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
