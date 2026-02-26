#!/usr/bin/env python3
"""List and query tasks from tasks.json.

Usage:
    python3 tasks.py                          # all non-done tasks
    python3 tasks.py --status pending         # pending only
    python3 tasks.py --assignee coder         # tasks assigned to coder
    python3 tasks.py --status all --limit 50  # everything, last 50
    python3 tasks.py --json                   # JSON output
    python3 tasks.py --task-id 502            # single task detail
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"

VALID_STATUSES = {"pending", "in-progress", "in_progress", "review", "blocked", "done", "all"}

# Status display colors (ANSI)
STATUS_COLORS = {
    "pending": "\033[33m",     # yellow
    "in-progress": "\033[36m", # cyan
    "review": "\033[35m",      # magenta
    "blocked": "\033[31m",     # red
    "done": "\033[32m",        # green
}
RESET = "\033[0m"
BOLD = "\033[1m"


def _load_tasks() -> list:
    data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    return data.get("master", {}).get("tasks", [])


def _format_task_line(t: dict) -> str:
    tid = t.get("id", "?")
    title = t.get("title", "(no title)")
    status = t.get("status", "?")
    priority = t.get("priority", "medium")
    assignee = t.get("assignee") or "-"
    reviewer = t.get("reviewer") or "-"

    color = STATUS_COLORS.get(status, "")
    # Truncate title to 60 chars
    if len(title) > 60:
        title = title[:57] + "..."

    return f"  {BOLD}T{tid:<4}{RESET} {color}{status:<12}{RESET} {priority:<8} {assignee:<12} {reviewer:<12} {title}"


def main() -> int:
    ap = argparse.ArgumentParser(description="List and query tasks")
    ap.add_argument("--status", default=None, help="Filter by status (pending, in-progress, review, blocked, done, all)")
    ap.add_argument("--assignee", default=None, help="Filter by assignee")
    ap.add_argument("--reviewer", default=None, help="Filter by reviewer")
    ap.add_argument("--priority", default=None, help="Filter by priority")
    ap.add_argument("--limit", type=int, default=20, help="Max tasks to show (default: 20)")
    ap.add_argument("--json", dest="json_output", action="store_true", help="Output as JSON")
    ap.add_argument("--task-id", type=int, default=None, help="Show a single task in detail")
    args = ap.parse_args()

    if not TASKS_JSON.exists():
        print(f"Tasks file not found: {TASKS_JSON}", file=sys.stderr)
        return 1

    tasks = _load_tasks()

    # Single task detail
    if args.task_id:
        target = next((t for t in tasks if t.get("id") == args.task_id), None)
        if not target:
            print(json.dumps({"error": f"Task {args.task_id} not found"}))
            return 1
        if args.json_output:
            print(json.dumps(target, indent=2))
        else:
            print(f"\n{BOLD}T{target['id']}: {target.get('title', '(no title)')}{RESET}")
            print(f"  Status:   {target.get('status', '?')}")
            print(f"  Priority: {target.get('priority', 'medium')}")
            print(f"  Assignee: {target.get('assignee') or '-'}")
            print(f"  Reviewer: {target.get('reviewer') or '-'}")
            print(f"  Consulted: {target.get('consulted') or '-'}")
            informed = target.get("informed")
            if isinstance(informed, list):
                informed_display = ", ".join(str(x) for x in informed if str(x).strip()) or "-"
            elif informed is None:
                informed_display = "-"
            else:
                informed_display = str(informed)
            print(f"  Informed: {informed_display}")
            if target.get("description"):
                desc = target["description"]
                if len(desc) > 500:
                    desc = desc[:497] + "..."
                print(f"\n  Description:\n    {desc}")
            if target.get("evidence"):
                print(f"\n  Evidence:\n    {target['evidence']}")
            meta = target.get("metadata", {})
            if meta:
                print(f"\n  Metadata:")
                for k, v in meta.items():
                    print(f"    {k}: {v}")
        return 0

    # Filter
    filtered = tasks

    if args.status and args.status != "all":
        # Normalize underscore
        s = args.status.replace("_", "-")
        filtered = [t for t in filtered if t.get("status") == s]
    elif not args.status:
        # Default: show non-done tasks
        filtered = [t for t in filtered if t.get("status") != "done"]

    if args.assignee:
        filtered = [t for t in filtered if t.get("assignee") == args.assignee]

    if args.reviewer:
        filtered = [t for t in filtered if t.get("reviewer") == args.reviewer]

    if args.priority:
        filtered = [t for t in filtered if t.get("priority") == args.priority]

    # Limit (take last N for recency)
    if args.limit and len(filtered) > args.limit:
        filtered = filtered[-args.limit:]

    if args.json_output:
        output = [
            {
                "id": t.get("id"),
                "title": t.get("title"),
                "status": t.get("status"),
                "priority": t.get("priority"),
                "assignee": t.get("assignee"),
                "reviewer": t.get("reviewer"),
                "informed": t.get("informed"),
            }
            for t in filtered
        ]
        print(json.dumps(output, indent=2))
        return 0

    # Human-readable output
    if not filtered:
        print("No tasks match the filter.")
        return 0

    print(f"\n  {BOLD}{'ID':<6} {'Status':<12} {'Priority':<8} {'Assignee':<12} {'Reviewer':<12} Title{RESET}")
    print(f"  {'─' * 80}")
    for t in filtered:
        print(_format_task_line(t))

    # Summary
    by_status = {}
    for t in filtered:
        s = t.get("status", "?")
        by_status[s] = by_status.get(s, 0) + 1
    summary = " | ".join(f"{k}: {v}" for k, v in sorted(by_status.items()))
    print(f"\n  {len(filtered)} tasks shown ({summary})")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
