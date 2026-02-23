#!/usr/bin/env python3
"""Delta-only Taskmaster digest.

Prints either:
- NO_REPLY (if digest content unchanged since last run)
- A compact digest text

State is stored at: data/task_digest_state.json
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
STATE_PATH = WORKSPACE / "data" / "task_digest_state.json"


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _digest_text(tasks: list[dict]) -> str:
    open_tasks = [t for t in tasks if t.get("status") in {"pending", "in-progress", "blocked"}]
    open_tasks.sort(key=lambda t: t.get("id", 10**9))

    lines = []
    lines.append(f"Task digest (delta-only) @ {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")

    if not open_tasks:
        lines.append("No open tasks.")
        return "\n".join(lines)

    for t in open_tasks:
        tid = t.get("id")
        status = t.get("status")
        title = (t.get("title") or "").strip()
        deps = t.get("dependencies") or []
        dep_s = f" deps={deps}" if deps else ""
        lines.append(f"- T{tid} [{status}]{dep_s}: {title}")

    return "\n".join(lines)


def main() -> int:
    if not TASKS_JSON.exists():
        print(f"ERROR: missing {TASKS_JSON}")
        return 2

    data = _load_json(TASKS_JSON)
    tasks = data.get("master", {}).get("tasks", [])
    digest = _digest_text(tasks)

    digest_hash = hashlib.sha256(digest.encode("utf-8")).hexdigest()

    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    prev_hash = None
    if STATE_PATH.exists():
        try:
            prev = _load_json(STATE_PATH)
            prev_hash = prev.get("digestHash")
        except Exception:
            prev_hash = None

    if prev_hash == digest_hash:
        print("NO_REPLY")
        return 0

    STATE_PATH.write_text(
        json.dumps(
            {
                "digestHash": digest_hash,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
