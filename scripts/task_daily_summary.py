#!/usr/bin/env python3
"""Send a daily task summary to Telegram status-updates group."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
from pathlib import Path

WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TELEGRAM_STATUS_TARGET = os.environ.get("OPENCLAW_TELEGRAM_STATUS_TARGET", "-5270769777")


def _load_tasks() -> list[dict]:
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    return data.get("master", {}).get("tasks", [])


def _status(task: dict) -> str:
    raw = str(task.get("status") or "pending")
    return {
        "in_progress": "in-progress",
        "changes_requested": "changes-requested",
    }.get(raw, raw)


def _iso_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except Exception:
        return None


def build_summary(now: dt.datetime, tasks: list[dict]) -> str:
    totals = {
        "pending": 0,
        "in-progress": 0,
        "review": 0,
        "blocked": 0,
        "done": 0,
        "changes-requested": 0,
        "other": 0,
    }
    done_today = blocked_today = review_today = started_today = 0
    today = now.date().isoformat()

    for task in tasks:
        s = _status(task)
        if s in totals:
            totals[s] += 1
        else:
            totals["other"] += 1

        meta = task.get("metadata") or {}
        completed = _iso_date(meta.get("completedAt"))
        last_updated = _iso_date(meta.get("lastUpdatedAt") or task.get("updatedAt"))
        dispatched = _iso_date(meta.get("lastDispatchedAt"))

        if completed == today:
            done_today += 1
        if s == "blocked" and last_updated == today:
            blocked_today += 1
        if s == "review" and last_updated == today:
            review_today += 1
        if dispatched == today:
            started_today += 1

    return (
        f"📊 Daily Task Summary ({today} UTC)\n"
        f"Total: {len(tasks)}\n"
        f"Pending: {totals['pending']} | In-progress: {totals['in-progress']} | Review: {totals['review']}\n"
        f"Blocked: {totals['blocked']} | Done: {totals['done']} | Changes req: {totals['changes-requested']}\n"
        f"Today → Started: {started_today}, Review: {review_today}, Done: {done_today}, Blocked: {blocked_today}"
    )


def send_summary(message: str) -> None:
    subprocess.run(
        [
            "openclaw",
            "message",
            "send",
            "--channel",
            "telegram",
            "--target",
            TELEGRAM_STATUS_TARGET,
            "--message",
            message,
        ],
        check=False,
        timeout=20,
        capture_output=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Send daily task summary to Telegram status group")
    parser.add_argument("--dry-run", action="store_true", help="Print summary instead of sending")
    args = parser.parse_args()

    if not TASKS_JSON.exists():
        raise SystemExit(f"Tasks file not found: {TASKS_JSON}")

    now = dt.datetime.now(dt.timezone.utc)
    tasks = _load_tasks()
    message = build_summary(now, tasks)

    if args.dry_run:
        print(message)
    else:
        send_summary(message)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
