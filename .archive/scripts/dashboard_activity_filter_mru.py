#!/usr/bin/env python3
"""Minimal reproducible unit for dashboard activity feed date/kind/task filters.

Replays the same filtering semantics used in scripts/task_dashboard_app.js renderActivity().
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def apply_filters(events, kind="", task="", since="", until=""):
    want_kind = (kind or "").strip()
    want_task = (task or "").strip().upper()
    want_since = (since or "").strip()
    want_until = (until or "").strip()

    out = []
    for e in events or []:
        ek = str(e.get("kind") or "")
        et = str(e.get("task") or "").upper()
        ts = str(e.get("ts") or "")
        day = ts[:10] if ts else ""

        if want_kind and ek != want_kind:
            continue
        if want_task and et != want_task:
            continue
        if want_since and day and day < want_since:
            continue
        if want_until and day and day > want_until:
            continue
        out.append(e)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="/home/ubuntu/.openclaw/workspace/data/task-dashboard/state.json")
    args = ap.parse_args()

    state = json.loads(Path(args.state).read_text(encoding="utf-8"))
    events = state.get("activityTail") or []

    assert isinstance(events, list), "activityTail must be a list"
    assert events, "activityTail is empty; cannot reproduce"

    recent_day = max((str(e.get("ts") or "")[:10] for e in events if e.get("ts")), default="")
    any_task = next((str(e.get("task") or "") for e in events if e.get("task")), "")
    any_kind = next((str(e.get("kind") or "") for e in events if e.get("kind")), "")

    base_n = len(events)
    f_day = len(apply_filters(events, since=recent_day, until=recent_day)) if recent_day else base_n
    f_task = len(apply_filters(events, task=any_task)) if any_task else base_n
    f_kind = len(apply_filters(events, kind=any_kind)) if any_kind else base_n

    assert 0 <= f_day <= base_n
    assert 0 <= f_task <= base_n
    assert 0 <= f_kind <= base_n

    print(f"OK base={base_n} day={recent_day or 'NA'} day_count={f_day} kind={any_kind or 'NA'} kind_count={f_kind} task={any_task or 'NA'} task_count={f_task}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
