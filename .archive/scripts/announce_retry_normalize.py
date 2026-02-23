#!/usr/bin/env python3
"""Normalize announce retry behavior in cron jobs state.

If an enabled announce-delivery job has a non-retryable lastError, mark the
job as terminal (disable it) to prevent retry storms.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scripts.announce_retry_policy import decide_announce_retry

JOBS_PATH = Path("/home/ubuntu/.openclaw/cron/jobs.json")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, obj: dict[str, Any]) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize(obj: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    jobs = obj.get("jobs") if isinstance(obj, dict) else None
    if not isinstance(jobs, list):
        return obj, []

    changes: list[str] = []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        if job.get("enabled") is False:
            continue
        delivery = job.get("delivery")
        if not isinstance(delivery, dict) or str(delivery.get("mode") or "").strip().lower() != "announce":
            continue

        st = job.get("state")
        if not isinstance(st, dict):
            continue
        last_error = st.get("lastError")
        if not isinstance(last_error, str) or not last_error.strip():
            continue
        attempt = int(st.get("consecutiveErrors") or 1)
        decision = decide_announce_retry(last_error, attempt=max(1, attempt), max_attempts=3)
        if decision.get("terminal") and not decision.get("retry"):
            job["enabled"] = False
            st["permanentFailure"] = {
                "reason": decision.get("reason"),
                "metricKey": decision.get("metricKey"),
                "message": decision.get("message"),
                "attempt": decision.get("attempt"),
                "maxAttempts": decision.get("maxAttempts"),
            }
            changes.append(f"{job.get('id')}:{decision.get('reason')}")
    return obj, changes


def main() -> int:
    ap = argparse.ArgumentParser(description="Disable announce jobs on non-retryable errors")
    ap.add_argument("--path", default=str(JOBS_PATH))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    path = Path(args.path)
    if not path.exists():
        print("NO_REPLY")
        return 0

    data = _load(path)
    out, changes = normalize(data)
    if not changes:
        print("NO_REPLY")
        return 0

    if not args.check:
        _save(path, out)
    print("normalized_announce_retry " + ",".join(changes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
