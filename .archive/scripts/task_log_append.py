#!/usr/bin/env python3
"""Append helper for TASK_LOG.md with file locking.

This exists to prevent corrupted/concatenated records when multiple writers
append concurrently.

Modes:
- Raw mode (backwards compatible):
  - --text "<one or more full TASK_LOG lines>"
  - --text-file /path/to/lines.txt
- Structured mode (preferred for agents):
  - --task-id 123 --action do_thing --evidence "..." [--status in-progress]
    [--blocker none] [--next ...] [--ts 2026-02-15T03:00:00Z]

Notes:
- TASK_LOG.md is treated as an append-only event stream.
- Structured mode auto-generates a UTC timestamp unless --ts is provided.
- All appended non-empty lines must begin with an ISO-8601 UTC timestamp.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
DEFAULT_PATH = WORKSPACE / "TASK_LOG.md"
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"

TS_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\b")
TS_EXACT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _lock_fd(fd: int) -> None:
    import fcntl  # type: ignore

    fcntl.flock(fd, fcntl.LOCK_EX)


def _now_ts() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_field(s: str, *, max_len: int) -> str:
    # Keep TASK_LOG single-line and parseable.
    s = (s or "").strip().replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    # Avoid breaking pipe-delimited format.
    s = s.replace("|", "/")
    if max_len > 0 and len(s) > max_len:
        s = s[: max_len - 3] + "..."
    return s


def _load_task_status(task_id: int) -> str | None:
    try:
        data = json.loads(TASKS_JSON.read_text(encoding="utf-8"))
        tasks = data.get("master", {}).get("tasks", [])
        for t in tasks:
            if int(t.get("id")) == task_id:
                st = t.get("status")
                return str(st) if st else None
    except Exception:
        return None
    return None


def _validate_lines(lines: list[str]) -> None:
    for ln in lines:
        if not ln.strip():
            continue
        if not TS_PREFIX_RE.match(ln):
            raise ValueError(f"line missing timestamp prefix: {ln[:80]}")


def _build_structured_line(
    *,
    ts: str | None,
    task_id: int,
    action: str,
    evidence: str,
    status: str | None,
    blocker: str | None,
    next_step: str | None,
    run_id: str | None,
    lane_path: str | None,
    owner_session_key: str | None,
    reason_code: str | None,
    phase: str | None,
) -> str:
    ts = (ts or "").strip() or _now_ts()
    # Enforce strict Z form for structured mode.
    if not TS_EXACT_RE.match(ts):
        raise ValueError("--ts must be UTC ISO like 2026-02-15T03:00:00Z")

    action_s = _sanitize_field(action, max_len=64)
    evidence_s = _sanitize_field(evidence, max_len=900)

    status_s = (status or "").strip() or _load_task_status(task_id) or "?"
    status_s = _sanitize_field(status_s, max_len=32)

    blocker_s = (blocker or "").strip() or "none"
    blocker_s = _sanitize_field(blocker_s, max_len=64)

    next_s = (next_step or "").strip() or "none"
    next_s = _sanitize_field(next_s, max_len=200)

    extras: list[str] = []
    if run_id:
        extras.append(f"runId={_sanitize_field(run_id, max_len=120)}")
    if lane_path:
        extras.append(f"lanePath={_sanitize_field(lane_path, max_len=160)}")
    if owner_session_key:
        extras.append(f"ownerSessionKey={_sanitize_field(owner_session_key, max_len=220)}")
    if reason_code:
        extras.append(f"reasonCode={_sanitize_field(reason_code, max_len=64)}")
    if phase:
        extras.append(f"phase={_sanitize_field(phase, max_len=32)}")

    core = (
        f"{ts} | T{task_id} | {action_s} | {evidence_s} | "
        f"status={status_s} | blocker={blocker_s} | next={next_s}"
    )
    if extras:
        core += " | " + " | ".join(extras)
    return core


def main() -> int:
    ap = argparse.ArgumentParser(description="Append to TASK_LOG.md safely")
    ap.add_argument("--path", default=str(DEFAULT_PATH))

    # Raw mode
    ap.add_argument("--text")
    ap.add_argument("--text-file")

    # Structured mode
    ap.add_argument("--ts", help="UTC ISO timestamp like 2026-02-15T03:00:00Z")
    ap.add_argument("--task-id", type=int)
    ap.add_argument("--action")
    ap.add_argument("--evidence")
    ap.add_argument("--status")
    ap.add_argument("--blocker")
    ap.add_argument("--next", dest="next_step")
    ap.add_argument("--next-step", dest="next_step")
    ap.add_argument("--run-id")
    ap.add_argument("--lane-path")
    ap.add_argument("--owner-session-key")
    ap.add_argument("--reason-code")
    ap.add_argument("--phase")

    args = ap.parse_args()

    structured = any(
        v is not None
        for v in (
            args.task_id,
            args.action,
            args.evidence,
            args.status,
            args.blocker,
            args.next_step,
            args.ts,
            args.run_id,
            args.lane_path,
            args.owner_session_key,
            args.reason_code,
            args.phase,
        )
    )

    if structured and (args.text is not None or args.text_file is not None):
        raise SystemExit("Provide either raw (--text/--text-file) OR structured fields, not both")

    if structured:
        if args.task_id is None or args.action is None or args.evidence is None:
            raise SystemExit("Structured mode requires --task-id, --action, and --evidence")
        raw = _build_structured_line(
            ts=args.ts,
            task_id=int(args.task_id),
            action=str(args.action),
            evidence=str(args.evidence),
            status=(str(args.status) if args.status is not None else None),
            blocker=(str(args.blocker) if args.blocker is not None else None),
            next_step=(str(args.next_step) if args.next_step is not None else None),
            run_id=(str(args.run_id) if args.run_id is not None else None),
            lane_path=(str(args.lane_path) if args.lane_path is not None else None),
            owner_session_key=(str(args.owner_session_key) if args.owner_session_key is not None else None),
            reason_code=(str(args.reason_code) if args.reason_code is not None else None),
            phase=(str(args.phase) if args.phase is not None else None),
        )
    else:
        if args.text is None and args.text_file is None:
            raise SystemExit("Provide --text/--text-file or structured fields")
        if args.text is not None:
            raw = args.text
        else:
            raw = Path(args.text_file).read_text(encoding="utf-8", errors="replace")

    # Normalize to lines and validate.
    lines = raw.splitlines()
    _validate_lines(lines)

    path = Path(args.path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o664)
    try:
        _lock_fd(fd)
        for ln in lines:
            if not ln.strip():
                continue
            os.write(fd, (ln + "\n").encode("utf-8", errors="replace"))
        os.fsync(fd)
    finally:
        os.close(fd)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
