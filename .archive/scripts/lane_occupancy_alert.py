#!/usr/bin/env python3
"""Alert helper for low lane occupancy.

Prints NO_REPLY unless lane occupancy is below threshold while runnable tasks exist.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
PROBE = WORKSPACE / "scripts" / "lane_occupancy_probe.py"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser(description="Emit alert text for actionable lane starvation.")
    ap.add_argument("--min-lanes", type=int, default=2)
    args = ap.parse_args()

    proc = subprocess.run(
        ["python3", str(PROBE), "--min-lanes", str(args.min_lanes), "--json"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    try:
        payload = json.loads((proc.stdout or "").strip())
    except Exception:
        payload = {}

    active = int(payload.get("activeCount") or 0)
    reason = str(payload.get("reason") or "unknown")

    if active >= args.min_lanes:
        print("NO_REPLY")
        return 0

    # Do not spam alerts when queue is legitimately empty.
    if reason == "no_runnable_tasks":
        print("NO_REPLY")
        return 0

    print(
        "[lane-occupancy-alert] "
        f"{utc_now()} active={active} min={args.min_lanes} reason={reason}. "
        "Action: run worker_kick and inspect task_picker blockers/dependencies."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
