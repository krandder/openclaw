#!/usr/bin/env python3
"""Minimal guard for cron-health telemetry freshness.

Split-A intent (T327): isolate stale-detection + optional refresh trigger
for data/cron-health.json generatedAt timestamp.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HEALTH_PATH = ROOT / "data/cron-health.json"
DEFAULT_REFRESH_CMD = ["python3", str(ROOT / "scripts/task_state_export.py"), "--write"]


def _parse_iso(ts: str) -> datetime:
    txt = ts.strip()
    if txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    return datetime.fromisoformat(txt)


def _load_generated_at(path: Path) -> datetime:
    payload = json.loads(path.read_text(encoding="utf-8"))
    raw = payload.get("generatedAt")
    if not raw:
        raise ValueError("missing generatedAt")
    dt = _parse_iso(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def main() -> int:
    ap = argparse.ArgumentParser(description="Guard cron-health freshness")
    ap.add_argument("--path", default=str(DEFAULT_HEALTH_PATH))
    ap.add_argument("--max-age-minutes", type=float, default=10)
    ap.add_argument("--apply", action="store_true", help="run refresh command when stale")
    ap.add_argument("--refresh-cmd", nargs="+", default=DEFAULT_REFRESH_CMD)
    args = ap.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"STALE reason=missing_file path={path}")
        if args.apply:
            subprocess.run(args.refresh_cmd, cwd=str(ROOT), check=True)
            print("REFRESHED reason=missing_file")
        return 0

    try:
        generated_at = _load_generated_at(path)
    except Exception as exc:  # deterministic single-line output
        print(f"STALE reason=invalid_generatedAt error={type(exc).__name__}")
        if args.apply:
            subprocess.run(args.refresh_cmd, cwd=str(ROOT), check=True)
            print("REFRESHED reason=invalid_generatedAt")
        return 0

    now = datetime.now(timezone.utc)
    age_minutes = (now - generated_at).total_seconds() / 60.0
    if age_minutes <= args.max_age_minutes:
        print("NO_REPLY")
        return 0

    print(
        f"STALE age_minutes={age_minutes:.2f} generatedAt={generated_at.strftime('%Y-%m-%dT%H:%M:%SZ')} "
        f"max_age_minutes={args.max_age_minutes}"
    )
    if args.apply:
        subprocess.run(args.refresh_cmd, cwd=str(ROOT), check=True)
        print("REFRESHED reason=stale")
    return 0


if __name__ == "__main__":
    sys.exit(main())
