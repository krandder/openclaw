#!/usr/bin/env python3
"""Auto-open a 5WHY incident when a task transitions to status=stuck.

Deterministic helper used by task guards/worker scripts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
FIVEWHY = WORKSPACE / "5WHY.md"
TASK_LOG = WORKSPACE / "TASK_LOG.md"


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_incident_id(today: str, md_text: str) -> str:
    existing = [m.group(1) for m in re.finditer(r"## Incident (" + re.escape(today) + r"-\d{2})\b", md_text)]
    if not existing:
        return f"{today}-01"
    nums = [int(x.split("-")[-1]) for x in existing]
    return f"{today}-{max(nums)+1:02d}"


def last_task_log_lines(task_id: int, limit: int = 3) -> list[str]:
    if not TASK_LOG.exists():
        return ["(TASK_LOG missing)"]
    lines = TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    hits = [ln.strip() for ln in lines if f"| T{task_id} |" in ln]
    return hits[-limit:] if hits else [f"(no TASK_LOG lines found for T{task_id})"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-id", type=int, required=True)
    ap.add_argument("--task-title", default="")
    ap.add_argument("--reason", required=True)
    ap.add_argument("--component", default="task_worker")
    ap.add_argument("--transition-key", required=True, help="Stable dedupe key for this stuck transition")
    ap.add_argument("--evidence", default="")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not FIVEWHY.exists():
        return 0

    md = FIVEWHY.read_text(encoding="utf-8")
    marker = f"stuck_transition_key={args.transition_key}"
    if marker in md:
        if not args.quiet:
            print("NOOP duplicate_transition")
        return 0

    now = utc_now_iso()
    today = now[:10]
    iid = next_incident_id(today, md)
    title = f"Task T{args.task_id} auto-transitioned to stuck ({args.reason})"

    evidence_lines = [
        f"task_id=T{args.task_id}",
        f"reason={args.reason}",
        f"component={args.component}",
        f"{marker}",
    ]
    if args.task_title:
        evidence_lines.append(f"title={args.task_title}")
    if args.evidence:
        evidence_lines.append(args.evidence)

    tail = last_task_log_lines(args.task_id, limit=3)

    block = []
    block.append("\n---\n")
    block.append(f"\n## Incident {iid}: {title}\n")
    block.append("\n## Problem statement\n")
    block.append(
        f"- During automated guard execution, task T{args.task_id} transitioned to status=stuck at {now} due to `{args.reason}`; affected system: Task worker/task guards.\n"
    )
    block.append("\n## Evidence\n")
    for ln in evidence_lines:
        block.append(f"- {ln}\n")
    for ln in tail:
        block.append(f"- TASK_LOG: {ln}\n")
    block.append("\n## 5 Whys\n")
    block.append("1. Why?\n- The task exceeded an operational guard condition and no acceptance-complete transition was verified in time.\n")
    block.append("2. Why?\n- The execution slice was too large or blocked relative to the run time budget.\n")
    block.append("3. Why?\n- Work decomposition/recovery controls were not applied early enough for this task path.\n")
    block.append("4. Why?\n- Guard-triggered stalls were not fully coupled to incident capture in every transition path.\n")
    block.append("5. Why?\n- Process discipline relied on manual incident authoring instead of deterministic automation.\n")
    block.append("\n## Proximate cause\n")
    block.append(f"- Guard condition `{args.reason}` triggered while task remained unresolved.\n")
    block.append("\n## Systemic root cause\n")
    block.append("- Insufficiently enforced automatic incident capture tied to stuck transitions across worker guard paths.\n")
    block.append("\n## Corrective actions\n")
    block.append("### Prevention\n- Keep stuck-transition incident auto-open wired in all status=in-progress -> stuck guard paths.\n")
    block.append("\n### Detection\n- Lint for stuck transitions lacking incident references over recent TASK_LOG window.\n")
    block.append("\n### Recovery\n- Mark task blocked/stuck with explicit dependency and continue to next runnable task in same run.\n")
    block.append("\n## Owner and deadline\n")
    block.append("- Owner: task worker automation\n")
    block.append(f"- Deadline: {today}\n")
    block.append("\n## Verification metrics\n")
    block.append("- Metric A: every new stuck transition has one incident entry with a unique transition key.\n")
    block.append("- Metric B: no duplicate incidents for the same transition key.\n")
    block.append("- Metric C: worker continues with next runnable task after stuck transition.\n")
    block.append("\n## Applied changes\n")
    block.append("- Incident auto-opened by scripts/5why_stuck_incident.py during stuck transition handling.\n")
    block.append("\n## Current status\n")
    block.append("- State: open\n")
    block.append(f"- Last updated: {now}\n")
    block.append("- Verification window: next 10 worker runs\n")

    if args.dry_run:
        if not args.quiet:
            print(f"DRY_RUN incident={iid}")
        return 0

    FIVEWHY.write_text(md + "".join(block), encoding="utf-8")
    if not args.quiet:
        print(f"OK incident={iid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
