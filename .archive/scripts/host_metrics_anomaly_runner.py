#!/usr/bin/env python3
"""Runner wrapper for host_metrics_anomaly.py.

Purpose:
- Execute deterministic anomaly detector on a fixed cadence.
- Persist last output (for dashboard/UI consumption).
- Append anomaly state transitions to an events log (local only; no messaging).

Outputs:
- NO_REPLY (always; this runner is for timers/cron-style contexts)

Design notes:
- The underlying detector already de-dupes by emitting only on WARN transitions and
  WARN->CLEAR recovery. This runner just persists those emissions.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
OUT_DIR = WORKSPACE / "data" / "host-health"
LAST_PATH = OUT_DIR / "metrics_anomaly_last.json"
EVENTS_PATH = OUT_DIR / "metrics_anomaly_events.log"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    p = subprocess.run(
        ["/usr/bin/env", "python3", str(WORKSPACE / "scripts" / "host_metrics_anomaly.py")],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=10,
    )
    out = (p.stdout or "").strip()

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    payload = {"ts": now_iso, "exitCode": p.returncode, "output": out}
    LAST_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")

    if out and out != "NO_REPLY":
        EVENTS_PATH.open("a", encoding="utf-8").write(f"{now_iso} | {out}\n")

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
