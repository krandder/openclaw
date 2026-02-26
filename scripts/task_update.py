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
import re
import subprocess
import sys
from pathlib import Path


TELEGRAM_TARGET = "-5270769777"
EXPLICIT_EMPTY_INFORMED_MARKERS = {"none", "off", "false", "0", "-", "null"}
SESSION_INFORMED_MARKERS = {"session", "current-session", "telegram:session"}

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


def _send_telegram_message(target: str, message: str, account: str | None = None) -> tuple[bool, str]:
    cmd = [
        "openclaw",
        "message",
        "send",
        "--channel",
        "telegram",
        "--target",
        str(target),
        "--message",
        message,
    ]
    if account:
        cmd.extend(["--account", account])
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            timeout=20,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return True, ""
        err = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip()
        return False, err
    except Exception as exc:
        return False, str(exc)


def _parse_telegram_informed_from_session_key(session_key: str | None) -> str | None:
    if not session_key:
        return None
    parts = [p.strip() for p in str(session_key).split(":")]
    lowered = [p.lower() for p in parts]
    if "telegram" not in lowered:
        return None

    idx = lowered.index("telegram")
    scope = lowered[idx + 1] if idx + 1 < len(lowered) else ""
    if scope in {"direct", "group"}:
        target = ":".join(parts[idx + 2:]).strip()
        return f"telegram:{target}" if target else None

    account_id = parts[idx + 1] if idx + 1 < len(parts) else ""
    nested_scope = lowered[idx + 2] if idx + 2 < len(lowered) else ""
    if account_id and nested_scope in {"direct", "group"}:
        target = ":".join(parts[idx + 3:]).strip()
        return f"telegram:{account_id}:{target}" if target else None
    return None


def _normalize_informed_targets(raw: object) -> list[str]:
    out: list[str] = []
    if isinstance(raw, str):
        values = [raw]
    elif isinstance(raw, list):
        values = [item for item in raw if isinstance(item, str)]
    else:
        values = []

    session_key = (os.getenv("OPENCLAW_SESSION_KEY", "") or os.getenv("SESSION_KEY", "")).strip()

    for value in values:
        for chunk in value.split(","):
            token = chunk.strip()
            if not token:
                continue
            lowered = token.lower()
            if lowered in EXPLICIT_EMPTY_INFORMED_MARKERS:
                continue
            if lowered in SESSION_INFORMED_MARKERS:
                inferred = _parse_telegram_informed_from_session_key(session_key)
                if inferred:
                    out.append(inferred)
                continue
            out.append(token)

    seen: set[str] = set()
    deduped: list[str] = []
    for token in out:
        if token in seen:
            continue
        seen.add(token)
        deduped.append(token)
    return deduped


def _parse_telegram_informed_target(token: str) -> tuple[str | None, str] | None:
    raw = token.strip()
    if not raw:
        return None
    lowered = raw.lower()
    if lowered in {"status-group", "telegram:status-group"}:
        return None, TELEGRAM_TARGET

    if lowered.startswith("telegram:"):
        rest = raw[len("telegram:"):].strip()
        if not rest:
            return None
        parts = rest.split(":", 1)
        if len(parts) == 1:
            return None, parts[0].strip()
        account = parts[0].strip() or None
        target = parts[1].strip()
        if not target:
            return None
        return account, target

    if re.fullmatch(r"-?\d+", raw) or raw.startswith("@"):
        return None, raw
    return None


def _build_informed_message(
    task_id: int,
    title: str,
    old_status: str,
    new_status: str,
    evidence: str = "",
) -> str:
    emoji = STATUS_EMOJI.get(new_status, "\U0001f4cc")
    lines = [f"{emoji} T{task_id}: {old_status} -> {new_status}"]
    if title:
        short_title = title[:80] + ("..." if len(title) > 80 else "")
        lines.append(short_title)
    if evidence and new_status in {"review", "blocked", "done"}:
        short_ev = evidence[:180] + ("..." if len(evidence) > 180 else "")
        lines.append(short_ev)
    lines.append("Update generated by task_update.py")
    return "\n".join(lines)


def _notify_informed_targets(
    task_id: int,
    title: str,
    old_status: str,
    new_status: str,
    evidence: str,
    informed_targets: list[str],
) -> dict:
    result: dict[str, list[object]] = {"attempted": [], "sent": [], "failed": [], "skipped": []}
    if new_status not in {"review", "blocked", "done"}:
        return result
    if not informed_targets:
        return result

    message = _build_informed_message(task_id, title, old_status, new_status, evidence)
    seen_destinations: set[tuple[str | None, str]] = {(None, TELEGRAM_TARGET)}

    for target in informed_targets:
        parsed = _parse_telegram_informed_target(target)
        if parsed is None:
            result["failed"].append({"target": target, "error": "unsupported_informed_target"})
            continue

        account, chat_target = parsed
        destination = (account, chat_target)
        if destination in seen_destinations:
            result["skipped"].append({"target": target, "reason": "duplicate_destination"})
            continue
        seen_destinations.add(destination)

        result["attempted"].append({"target": target, "account": account, "chatTarget": chat_target})
        ok, err = _send_telegram_message(chat_target, message, account=account)
        if ok:
            result["sent"].append({"target": target, "account": account, "chatTarget": chat_target})
        else:
            result["failed"].append({"target": target, "account": account, "chatTarget": chat_target, "error": err})
    return result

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

VALID_REVIEW_VERDICTS = {"pass", "fail", "skip", "concern"}
REVIEW_CHECKLIST_REQUIRED_FIELDS = {"deliverableExists", "criteriaAlignment", "evidenceAccuracy"}
REVIEW_CODE_FIELDS = {"testsPass", "noRegressions", "codeQuality"}
REVIEW_CHECKLIST_REQUIRED_STATUS_TRANSITIONS = {"done", "pending", "changes-requested"}


REVIEW_CHECKLIST_REGEX = re.compile(r"```\s*review-checklist\s*([\s\S]*?)```", re.IGNORECASE)


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_status(status: str | None) -> str:
    if not status:
        return ""
    status_str = str(status)
    return NORMALIZE.get(status_str, status_str)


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


def _is_code_task(task: dict) -> bool:
    assignee = str(task.get("assignee") or "").lower().strip()
    return assignee in {"coder", "coder-lite"}


def _extract_review_checklist(evidence: str) -> dict | None:
    if not isinstance(evidence, str):
        return None

    for match in REVIEW_CHECKLIST_REGEX.finditer(evidence):
        body = match.group(1).strip()
        if not body:
            continue

        try:
            checklist = json.loads(body)
        except json.JSONDecodeError:
            continue

        if isinstance(checklist, dict):
            return checklist

    return None


def _valid_review_checklist(checklist: dict, is_code_task: bool) -> tuple[bool, str]:
    required = set(REVIEW_CHECKLIST_REQUIRED_FIELDS)
    if is_code_task:
        required |= REVIEW_CODE_FIELDS

    missing = [key for key in required if key not in checklist]
    if missing:
        return False, f"Missing required review checklist items: {', '.join(sorted(missing))}"

    for key in required:
        item = checklist.get(key)
        if not isinstance(item, dict):
            return False, f"review-checklist item '{key}' must be an object"

        verdict = (item.get("verdict") or "").strip().lower()
        evidence_text = item.get("evidence")
        comment = item.get("comment")

        if verdict not in VALID_REVIEW_VERDICTS:
            return False, f"review-checklist item '{key}' has invalid verdict '{verdict}'"

        if not isinstance(evidence_text, str) or not evidence_text.strip():
            return False, f"review-checklist item '{key}' is missing evidence text"

        if comment is not None and not isinstance(comment, str):
            return False, f"review-checklist item '{key}' comment must be a string if present"

    return True, ""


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
    old_status = _normalize_status(old_status)
    canonical = _normalize_status(args.status)

    # Enforce structured review checklist on review outcomes
    if old_status == "review" and canonical in REVIEW_CHECKLIST_REQUIRED_STATUS_TRANSITIONS:
        checklist = _extract_review_checklist(args.evidence)
        if not checklist:
            print(
                json.dumps(
                    {
                        "error": (
                            "Missing or invalid review-checklist block. "
                            "When moving from review -> done/pending/changes-requested, "
                            "review evidence must include a ```review-checklist``` JSON block "
                            "with required verdict fields."
                        )
                    }
                )
            )
            return 1

        is_code_task = _is_code_task(target)
        ok, msg = _valid_review_checklist(checklist, is_code_task)
        if not ok:
            print(json.dumps({"error": f"Invalid review-checklist: {msg}"}))
            return 1

        target["reviewChecklist"] = checklist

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
    informed_targets = _normalize_informed_targets(target.get("informed"))
    informed_delivery = _notify_informed_targets(
        args.task_id,
        target.get("title", ""),
        old_status,
        canonical,
        args.evidence,
        informed_targets,
    )

    result = {
        "taskId": args.task_id,
        "title": target.get("title", ""),
        "oldStatus": old_status,
        "newStatus": canonical,
        "updatedAt": now,
        "informedTargets": informed_targets,
        "informedDelivery": informed_delivery,
    }
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
