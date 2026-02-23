#!/usr/bin/env python3
"""Normalize cron delivery contracts in jobs.json.

Rule enforced:
- If delivery.mode == "none", strip delivery target fields: channel, to, threadId.

This is a deterministic migration helper for existing jobs.json content.
It can run in --check mode (no writes) for CI/cron linting.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DEFAULT_JOBS = Path("/home/ubuntu/.openclaw/cron/jobs.json")
TARGET_FIELDS = ("channel", "to", "threadId")


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("unexpected jobs.json format")
    jobs = data.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("jobs.json missing jobs[]")
    return data


def normalize(data: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    changes: list[dict[str, Any]] = []
    jobs = data.get("jobs") or []
    for j in jobs:
        if not isinstance(j, dict):
            continue
        delivery = j.get("delivery")
        if not isinstance(delivery, dict):
            continue
        mode = str(delivery.get("mode") or "").strip().lower()
        if mode != "none":
            continue

        removed: list[str] = []
        for k in TARGET_FIELDS:
            if delivery.get(k) not in (None, ""):
                delivery.pop(k, None)
                removed.append(k)

        if removed:
            changes.append(
                {
                    "id": str(j.get("id") or ""),
                    "name": str(j.get("name") or ""),
                    "removed": removed,
                }
            )

    return data, changes


def main() -> int:
    ap = argparse.ArgumentParser(description="Normalize cron delivery.mode=none target fields")
    ap.add_argument("--jobs", default=str(DEFAULT_JOBS), help="Path to jobs.json")
    ap.add_argument("--check", action="store_true", help="Do not write; exit 1 if changes needed")
    args = ap.parse_args()

    path = Path(args.jobs)
    data = _load(path)
    updated, changes = normalize(data)

    if not changes:
        print("NO_REPLY")
        return 0

    for c in changes:
        removed = ",".join(c["removed"])
        print(f"normalized id={c['id']} name={c['name']} removed={removed}")

    if args.check:
        return 1

    path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
