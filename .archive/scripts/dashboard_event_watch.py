#!/usr/bin/env python3
"""Emit system events to the main session when dashboard writes occur.

Reads JSONL events written by task_dashboard_server.py and prints one summary line
per new event. A cron job can inject that output as a systemEvent into the main
session so Hermes sees changes without notifying Kas directly.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("/home/ubuntu/.openclaw/workspace")
EVENTS = ROOT / "data/task-dashboard/events.jsonl"
CURSOR = ROOT / "data/task-dashboard/events.cursor"


def load_cursor() -> int:
    try:
        return int(CURSOR.read_text(encoding="utf-8").strip())
    except Exception:
        return 0


def save_cursor(n: int) -> None:
    CURSOR.parent.mkdir(parents=True, exist_ok=True)
    CURSOR.write_text(str(n) + "\n", encoding="utf-8")


def main() -> None:
    if not EVENTS.exists():
        return
    last = load_cursor()
    lines = EVENTS.read_text(encoding="utf-8", errors="replace").splitlines()
    if last >= len(lines):
        return

    new_lines = lines[last:]
    for raw in new_lines[-20:]:  # cap burst
        try:
            evt = json.loads(raw)
        except Exception:
            continue
        kind = evt.get("kind", "")
        task = evt.get("task", "")
        by = evt.get("by", "Kas")
        ts = evt.get("ts", "")
        if kind == "status":
            old = evt.get("from")
            new = evt.get("to")
            print(f"DASHBOARD_CHANGE: {ts} {by} changed {task} status {old} -> {new}")
        elif kind == "note":
            note = evt.get("note", "")
            if len(note) > 240:
                note = note[:240] + "…"
            print(f"DASHBOARD_CHANGE: {ts} {by} added note on {task}: {note}")
        else:
            print(f"DASHBOARD_CHANGE: {ts} {by} event {kind} on {task}")

    save_cursor(len(lines))


if __name__ == "__main__":
    main()
