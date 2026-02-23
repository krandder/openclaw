#!/usr/bin/env python3
"""models_guard_runner.py

Systemd-friendly wrapper around scripts/models_guard.py.

- Runs models_guard in apply+quiet mode.
- If it makes a repair, append an event to data/ops/models_guard_events.jsonl.

This is intentionally deterministic and low-noise.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
EVENTS = WORKSPACE / "data" / "ops" / "models_guard_events.jsonl"
MODELS_GUARD = WORKSPACE / "scripts" / "models_guard.py"


def _utcnow_iso_z() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def main() -> int:
    if not MODELS_GUARD.exists():
        print("ERROR missing models_guard.py")
        return 2

    try:
        p = subprocess.run(
            ["python3", str(MODELS_GUARD), "--apply", "--quiet"],
            cwd=str(WORKSPACE),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=25,
        )
    except Exception as e:
        print(f"ERROR models_guard_runner: {type(e).__name__}: {e}")
        return 2

    out = (p.stdout or "").strip()
    line = out.splitlines()[0].strip() if out else ""
    if p.returncode != 0:
        print(line or f"ERROR models_guard_runner: rc={p.returncode}")
        return 2

    if line and line != "NO_REPLY":
        EVENTS.parent.mkdir(parents=True, exist_ok=True)
        evt = {"ts": _utcnow_iso_z(), "note": line}
        with EVENTS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(evt, ensure_ascii=False) + "\n")
        print(line)
        return 0

    print("NO_REPLY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
