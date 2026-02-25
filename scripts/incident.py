#!/usr/bin/env python3
"""Shared incident emitter — append structured incidents to daily JSONL files.

Usage as library:
    from incident import append_incident
    inc_id = append_incident("error", "agent-crash", "Coder exited with SIGKILL",
                             detail="...", context={"task_id": 509})

Usage as CLI:
    python3 scripts/incident.py --severity warning --category rate-limit \
        --summary "OpenAI rate limit hit" --source watchdog
"""
from __future__ import annotations

import argparse
import json
import os
import random
import string
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))
INCIDENTS_DIR = WORKSPACE / "data" / "incidents"

VALID_SEVERITIES = {"critical", "error", "warning", "info"}
VALID_CATEGORIES = {
    "agent-crash", "agent-timeout", "agent-error", "tool-failure",
    "task-blocked", "retry-exhausted", "rate-limit", "context-overflow",
    "deploy-failure", "health-check-fail", "connectivity", "pairing-failure",
    "data-inconsistency", "performance", "security", "config-error",
    "resource-exhaustion", "delivery-failure", "unexpected-behavior",
}

DEDUP_WINDOW_SEC = 300  # 5 minutes
DEDUP_TAIL_LINES = 20

TELEGRAM_STATUS_SEVERITIES = {"warning", "error", "critical"}
# Safety default: incident notifications go to DM only.
# Set OPENCLAW_INCIDENT_NOTIFY_GROUP=1 to also send to ops group.
TELEGRAM_OPS_TARGET = os.environ.get("OPENCLAW_TELEGRAM_OPS_TARGET", "-1003747485194")
TELEGRAM_DM_TARGET = os.environ.get("OPENCLAW_TELEGRAM_DM_TARGET", "1129753305")
INCIDENT_NOTIFY_GROUP = os.environ.get("OPENCLAW_INCIDENT_NOTIFY_GROUP", "0") == "1"


def _rand5() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=5))


def _dedup_check(filepath: Path, source: str, category: str, summary: str) -> bool:
    """Return True if a duplicate exists within the dedup window."""
    if not filepath.exists():
        return False
    try:
        with open(filepath, "r") as f:
            lines = f.readlines()
        tail = lines[-DEDUP_TAIL_LINES:]
    except Exception:
        return False

    now = datetime.now(timezone.utc)
    for line in reversed(tail):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("source") == source and rec.get("category") == category and rec.get("summary") == summary:
            try:
                ts = datetime.fromisoformat(rec["ts"])
                if (now - ts).total_seconds() < DEDUP_WINDOW_SEC:
                    return True
            except Exception:
                pass
    return False


def _notify_telegram(target: str, message: str) -> None:
    try:
        subprocess.run(
            [
                "openclaw", "message", "send",
                "--channel", "telegram",
                "--target", target,
                "--message", message,
            ],
            check=False,
            timeout=15,
            capture_output=True,
        )
    except Exception:
        pass


def _format_incident_telegram(record: dict) -> str:
    severity = str(record.get("severity") or "info").upper()
    emoji = {
        "CRITICAL": "🚨",
        "ERROR": "❌",
        "WARNING": "⚠️",
    }.get(severity, "ℹ️")
    source = record.get("source") or "unknown"
    summary = record.get("summary") or "Incident"
    category = record.get("category") or "unexpected-behavior"
    inc_id = record.get("id") or "unknown"
    return f"{emoji} {severity} [{source}] {summary}\nCategory: {category}\nID: {inc_id}"


def append_incident(
    severity: str,
    category: str,
    summary: str,
    *,
    source: str | None = None,
    detection: str = "auto",
    detail: str | None = None,
    context: dict | None = None,
    chain_id: str | None = None,
    parent_id: str | None = None,
    tags: list[str] | None = None,
) -> str | None:
    """Append an incident to today's JSONL file. Returns incident ID or None if deduped."""
    if severity not in VALID_SEVERITIES:
        severity = "info"
    if category not in VALID_CATEGORIES:
        category = "unexpected-behavior"

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H%M%S")
    inc_id = f"inc_{date_str.replace('-', '')}_{time_str}_{_rand5()}"

    src = source or os.environ.get("INCIDENT_SOURCE", "unknown")

    INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)
    filepath = INCIDENTS_DIR / f"{date_str}.jsonl"

    # Dedup check
    if _dedup_check(filepath, src, category, summary):
        return None

    record = {
        "id": inc_id,
        "ts": now.isoformat(timespec="milliseconds"),
        "severity": severity,
        "category": category,
        "source": src,
        "detection": detection,
        "summary": summary,
        "detail": detail,
        "context": context,
        "chain_id": chain_id,
        "parent_id": parent_id,
        "tags": tags or [],
        "resolved": False,
        "resolved_at": None,
        "resolved_by": None,
    }

    line = json.dumps(record, ensure_ascii=False) + "\n"

    # O_APPEND for atomic multi-process writes (< 4KB = PIPE_BUF guarantee)
    fd = os.open(str(filepath), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)

    if os.environ.get("OPENCLAW_DISABLE_INCIDENT_TELEGRAM") != "1" and severity in TELEGRAM_STATUS_SEVERITIES:
        msg = _format_incident_telegram(record)
        # Always DM Kas; never send to groups unless explicitly enabled.
        _notify_telegram(TELEGRAM_DM_TARGET, msg)
        if INCIDENT_NOTIFY_GROUP:
            _notify_telegram(TELEGRAM_OPS_TARGET, msg)

    return inc_id


def main() -> None:
    p = argparse.ArgumentParser(description="Report an incident from CLI")
    p.add_argument("--severity", required=True, choices=sorted(VALID_SEVERITIES))
    p.add_argument("--category", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--source", default=None)
    p.add_argument("--detail", default=None)
    p.add_argument("--detection", default="auto")
    p.add_argument("--chain-id", default=None)
    p.add_argument("--parent-id", default=None)
    p.add_argument("--tags", default=None, help="Comma-separated tags")
    p.add_argument("--context-json", default=None, help="JSON string for context field")

    args = p.parse_args()
    tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
    ctx = json.loads(args.context_json) if args.context_json else None

    inc_id = append_incident(
        args.severity,
        args.category,
        args.summary,
        source=args.source,
        detection=args.detection,
        detail=args.detail,
        chain_id=args.chain_id,
        parent_id=args.parent_id,
        tags=tags,
        context=ctx,
    )

    if inc_id:
        print(inc_id)
    else:
        print("DEDUPED", file=sys.stderr)
        sys.exit(0)


if __name__ == "__main__":
    main()
