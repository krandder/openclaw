#!/usr/bin/env python3
"""recurrence_guard.py

Goal: auto-trigger 5-Whys incidents when the same *signature* repeats twice consecutively
for the same component/subsystem.

This is intended to be called by cron jobs / wrappers / reporters / relays.

It is intentionally simple and file-based:
- State: data/recurrence/signatures.json
- Incident store: 5WHY.md (append a new incident on trigger)

Trigger rule:
- If the immediately previous recorded event for (component) has the same signature,
  we consider it a consecutive repeat -> open an incident (or update if already linked).

We keep the script side-effectful only when the trigger rule is met.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WORKSPACE = Path(__file__).resolve().parents[1]
STATE_DIR = WORKSPACE / "data" / "recurrence"
STATE_PATH = Path(os.environ.get("OPENCLAW_RECURRENCE_STATE_PATH", str(STATE_DIR / "signatures.json")))
INCIDENTS_PATH = Path(os.environ.get("OPENCLAW_5WHY_PATH", str(WORKSPACE / "5WHY.md")))
TEMPLATE_PATH = WORKSPACE / "references" / "incident-template.md"


@dataclass
class Event:
    ts: str  # ISO8601 UTC
    signature: str
    details: str | None = None
    incident_id: str | None = None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"components": {}}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


INCIDENT_ID_RE = re.compile(r"^## Incident (\d{4}-\d{2}-\d{2}-\d{2}):", re.M)


def next_incident_id(today: str, md_text: str) -> str:
    # today: YYYY-MM-DD
    existing = [m.group(1) for m in re.finditer(r"## Incident (" + re.escape(today) + r"-\d{2})\b", md_text)]
    if not existing:
        return f"{today}-01"
    nums = [int(x.split("-")[-1]) for x in existing]
    return f"{today}-{max(nums)+1:02d}"


def append_incident(*, incident_id: str, title: str, problem: str, evidence_lines: list[str], component: str, signature: str) -> None:
    if not INCIDENTS_PATH.exists():
        raise FileNotFoundError(f"Missing {INCIDENTS_PATH}")

    md = INCIDENTS_PATH.read_text(encoding="utf-8")

    template = TEMPLATE_PATH.read_text(encoding="utf-8") if TEMPLATE_PATH.exists() else ""
    # Create a filled incident using the canonical template headings.
    # Keep it concise; humans can enrich later.
    filled = []
    filled.append("\n---\n")
    filled.append(f"\n## Incident {incident_id}: {title}\n")
    filled.append("\n## Problem statement\n")
    filled.append(f"- {problem}\n")
    filled.append("\n## Evidence\n")
    for ln in evidence_lines:
        filled.append(f"- {ln}\n")
    filled.append("\n## 5 Whys\n")
    filled.append("1. Why?\n- The same failure signature repeated consecutively.\n")
    filled.append("2. Why?\n- The subsystem lacked (or did not execute) an effective prevention/detection control.\n")
    filled.append("3. Why?\n- Recurrence was not automatically escalated to a systemic incident early enough.\n")
    filled.append("4. Why?\n- Ownership/spec/tests for this class of failure were missing or not enforced.\n")
    filled.append("\n## Proximate cause\n")
    filled.append(f"- Repeated signature: `{signature}` in `{component}`\n")
    filled.append("\n## Systemic root cause\n")
    filled.append("- Missing/insufficient cross-subsystem recurrence escalation control.\n")
    filled.append("\n## Corrective actions\n")
    filled.append("### Prevention\n- Add or strengthen a guardrail in the emitting subsystem to avoid repeating the same failure mode.\n")
    filled.append("\n### Detection\n- Ensure recurrence_guard is invoked with a stable signature and that incident ids are surfaced in logs/updates.\n")
    filled.append("\n### Recovery\n- Fail closed (suppress sends / stop retries) until the dependency or environment changes.\n")
    filled.append("\n## Owner and deadline\n")
    filled.append("- Owner: automation (recurrence policy)\n")
    filled.append(f"- Deadline: {incident_id.split('-')[0]}-{incident_id.split('-')[1]}-{incident_id.split('-')[2]}\n")
    filled.append("\n## Verification metrics\n")
    filled.append("- Metric A: no more than 2 consecutive occurrences of this signature without an incident link\n")
    filled.append("- Metric B: once incident exists, next recurrence must reference incident id\n")
    filled.append("\n## Applied changes\n")
    filled.append(f"- Incident auto-opened by scripts/recurrence_guard.py for component={component} signature={signature}\n")

    INCIDENTS_PATH.write_text(md + "".join(filled), encoding="utf-8")


def read_context_snippet(path: str | None, max_chars: int) -> str | None:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return f"(context file missing: {path})"
    txt = p.read_text(encoding="utf-8", errors="replace")
    txt = txt.strip()
    if len(txt) > max_chars:
        txt = txt[:max_chars] + "…"
    return txt


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--component", required=True, help="Emitter identifier, e.g. cron:ef5d92b1 or script:reminder_wrapper_guard")
    ap.add_argument("--signature", required=True, help="Stable failure/recurrence signature")
    ap.add_argument("--details", default="", help="Short detail string for state log")
    ap.add_argument("--context-file", default=None, help="Optional file whose contents will be included as evidence")
    ap.add_argument("--context-max-chars", type=int, default=800)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    ts = utc_now_iso()

    state = load_state()
    comps = state.setdefault("components", {})
    comp = comps.setdefault(args.component, {"last": None, "history": []})
    last = comp.get("last")

    consecutive_repeat = bool(last and last.get("signature") == args.signature)

    incident_id = None
    if consecutive_repeat and INCIDENTS_PATH.exists():
        md = INCIDENTS_PATH.read_text(encoding="utf-8")
        today = ts[:10]
        incident_id = next_incident_id(today, md)

        title = f"Recurring signature: {args.signature}"
        problem = f"Consecutive recurrence detected in {args.component} at {ts} (signature={args.signature})."
        evidence = [f"component={args.component}", f"signature={args.signature}", f"ts={ts}"]

        snippet = read_context_snippet(args.context_file, args.context_max_chars)
        if snippet:
            evidence.append(f"context: {snippet}")

        if not args.dry_run:
            append_incident(
                incident_id=incident_id,
                title=title,
                problem=problem,
                evidence_lines=evidence,
                component=args.component,
                signature=args.signature,
            )

    ev = {
        "ts": ts,
        "signature": args.signature,
        "details": args.details or None,
        "incident_id": incident_id,
    }
    comp["last"] = ev
    comp.setdefault("history", []).append(ev)
    # keep history bounded
    comp["history"] = comp["history"][-50:]

    if not args.dry_run:
        save_state(state)

    if consecutive_repeat:
        print(f"TRIGGER incident={incident_id}")
    else:
        print("NO_TRIGGER")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
