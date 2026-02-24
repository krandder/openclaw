#!/usr/bin/env python3
"""Task status updater — update a task's status with evidence and blocker info.

Replaces taskmaster_update_status.py. Used by all agents to report progress.

Usage:
    python3 task_update.py --task-id 502 --status review \
        --evidence "Added filter component to dashboard.jsx, tested locally"

    python3 task_update.py --task-id 502 --status blocked \
        --blocker "Need API schema for /api/filters. Ask: analyst"

    python3 task_update.py --task-id 502 --status done \
        --evidence "Reviewed and approved: all acceptance criteria met"

Valid statuses: pending, in_progress, in-progress, changes_requested, changes-requested, review, blocked, done
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path


TELEGRAM_TARGET = "1129753305"

STATUS_EMOJI = {
    "pending": "\u23f3",
    "in-progress": "\u2699\ufe0f",
    "changes-requested": "\U0001f4dd",
    "review": "\U0001f50d",
    "blocked": "\U0001f6ab",
    "done": "\u2705",
}


def _notify_telegram(task_id: int, title: str, old_status: str, new_status: str, evidence: str = "") -> None:
    """Send a short Telegram notification on task status change."""
    emoji = STATUS_EMOJI.get(new_status, "\U0001f4cc")
    msg = f"{emoji} T{task_id}: {old_status} -> {new_status}"
    if title:
        short_title = title[:60] + ("..." if len(title) > 60 else "")
        msg += f"\n{short_title}"
    if evidence and new_status in ("done", "blocked", "review"):
        short_ev = evidence[:120] + ("..." if len(evidence) > 120 else "")
        msg += f"\n{short_ev}"
    try:
        subprocess.run(
            ["openclaw", "message", "send",
             "--channel", "telegram",
             "--target", TELEGRAM_TARGET,
             "--message", msg,
             ""],
            check=False, timeout=15, capture_output=True,
        )
    except Exception:
        pass  # Never block task updates on notification failure

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG_APPEND = Path(__file__).resolve().parent / "task_log_append.py"

VALID_STATUSES = {
    "pending",
    "in_progress",
    "in-progress",
    "changes_requested",
    "changes-requested",
    "review",
    "blocked",
    "done",
}
# Canonical form uses hyphens
NORMALIZE = {"in_progress": "in-progress", "changes_requested": "changes-requested"}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _append_task_comment(target: dict, comment: str) -> dict:
    comment_text = (comment or "").strip()
    if not comment_text:
        return target

    comments = target.get("comments")
    if not isinstance(comments, list):
        comments = []

    next_round = 1
    for existing in comments:
        if not isinstance(existing, dict):
            continue
        try:
            r = int(existing.get("round", 0))
        except Exception:
            continue
        if r >= next_round:
            next_round = r + 1

    comments.append(
        {
            "author": os.getenv("TASK_UPDATE_COMMENT_AUTHOR", "task_update"),
            "timestamp": _now_iso(),
            "body": comment_text,
            "round": next_round,
        }
    )
    target["comments"] = comments
    return target


def _load_tasks() -> tuple[dict | list, list]:
    """Supports both formats: flat list [] or nested {"master": {"tasks": []}}."""
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data, data
    tasks = data.get("master", {}).get("tasks", [])
    return data, tasks


def _save_tasks(data: dict) -> None:
    tmp = TASKS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(TASKS_JSON)


def _log_to_task_log(task_id: int, action: str, evidence: str, status: str, blocker: str | None = None) -> None:
    if not TASK_LOG_APPEND.exists():
        return
    cmd = [
        sys.executable, str(TASK_LOG_APPEND),
        "--task-id", str(task_id),
        "--action", action,
        "--evidence", evidence,
        "--status", status,
    ]
    if blocker and blocker != "none":
        cmd.extend(["--blocker", blocker])
    try:
        subprocess.run(cmd, check=True, timeout=10, capture_output=True)
    except Exception as e:
        print(f"Warning: TASK_LOG append failed: {e}", file=sys.stderr)


def main() -> int:
    status_choices = [
        "pending",
        "in_progress",
        "in-progress",
        "changes_requested",
        "changes-requested",
        "review",
        "blocked",
        "done",
    ]

    ap = argparse.ArgumentParser(description="Update a task's status")
    ap.add_argument("--task-id", type=int, required=True, help="Task ID to update")
    ap.add_argument("--status", required=True, choices=status_choices, help="New status")
    ap.add_argument("--comment", default="", help="Append a task comment")
    ap.add_argument("--evidence", default="", help="What was done, which files changed, how to verify")
    ap.add_argument("--blocker", default="none", help="Blocker description (for blocked status)")
    ap.add_argument("--next", dest="next_step", default="", help="Next step description")
    args = ap.parse_args()

    if not TASKS_JSON.exists():
        print(json.dumps({"error": f"Tasks file not found: {TASKS_JSON}"}))
        return 1

    data, tasks = _load_tasks()
    target = None
    for t in tasks:
        if int(t.get("id", 0)) == args.task_id:
            target = t
            break

    if target is None:
        print(json.dumps({"error": f"Task {args.task_id} not found"}))
        return 1

    old_status = target.get("status", "?")
    now = _now_iso()

    # Normalize to canonical form
    canonical = NORMALIZE.get(args.status, args.status)

    # Update the task
    target["status"] = canonical

    # Store evidence on the task for reviewers
    if args.evidence:
        target["evidence"] = (
            f"{target.get('evidence', '')}\n---\n{args.evidence}".strip("- \n")
            if target.get("evidence")
            else args.evidence
        )

    # Append comment (if provided)
    if args.comment:
        _append_task_comment(target, args.comment)

    # Update metadata
    meta = target.get("metadata", {})
    meta["lastUpdatedAt"] = now
    meta["lastUpdatedBy"] = "task_update"
    if canonical == "done":
        meta["completedAt"] = now
    if canonical == "blocked" and args.blocker != "none":
        meta["blockerReason"] = args.blocker
    target["metadata"] = meta

    # Save
    if isinstance(data, list):
        pass
    else:
        data["master"]["tasks"] = tasks
    _save_tasks(data)

    # Determine action name for TASK_LOG
    action_map = {
        "done": "task_complete",
        "blocked": "task_blocked",
        "review": "task_review",
        "changes-requested": "task_changes_requested",
        "pending": "task_pending",
        "in-progress": "task_in_progress",
    }
    action = action_map.get(canonical, f"status_update_{canonical}")
    evidence = args.evidence or f"Status changed from '{old_status}' to '{canonical}'"

    _log_to_task_log(
        task_id=args.task_id,
        action=action,
        evidence=evidence,
        status=canonical,
        blocker=args.blocker if args.blocker != "none" else None,
    )

    _notify_telegram(args.task_id, target.get("title", ""), old_status, canonical, args.evidence)

    result = {
        "taskId": args.task_id,
        "title": target.get("title", ""),
        "oldStatus": old_status,
        "newStatus": canonical,
        "updatedAt": now,
    }
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
