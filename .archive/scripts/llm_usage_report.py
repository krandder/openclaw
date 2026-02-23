#!/usr/bin/env python3
"""LLM usage report.

Reads data/llm-usage/snapshots.jsonl and computes token deltas for a given day.

Approach:
- pick the first and last snapshot for the day (UTC)
- aggregate (inputTokens/outputTokens/totalTokens) per (model, source)
- delta = last - first (treat missing as 0)

Usage:
  scripts/llm_usage_report.py --day 2026-02-16
  scripts/llm_usage_report.py --today

Outputs a human-readable table to stdout.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

WORKSPACE = Path("/home/ubuntu/.openclaw/workspace")
IN_PATH = WORKSPACE / "data" / "llm-usage" / "snapshots.jsonl"


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--day", help="UTC day YYYY-MM-DD")
    g.add_argument("--today", action="store_true", help="Use current UTC day")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    return ap.parse_args()


def _utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _iter_rows(path: Path) -> Iterable[Dict[str, Any]]:
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                # Skip corrupted lines rather than failing.
                continue


def _day_of_row(row: Dict[str, Any]) -> str | None:
    ts = row.get("ts")
    if not ts or not isinstance(ts, str) or len(ts) < 10:
        return None
    return ts[:10]


def _agg(row: Dict[str, Any]) -> Dict[Tuple[str, str], Dict[str, int]]:
    """Aggregate per (model, source_or_tag)."""
    out: Dict[Tuple[str, str], Dict[str, int]] = defaultdict(lambda: {"input": 0, "output": 0, "total": 0})
    for s in (row.get("sessions") or []):
        model = s.get("model") or "unknown"
        source = s.get("source") or "unknown"
        tag = s.get("tag")
        bucket = (str(tag).strip() if isinstance(tag, str) and str(tag).strip() else source)
        key = (model, bucket)
        # Some sessions report only totalTokens, some report input/output.
        inp = s.get("inputTokens")
        outp = s.get("outputTokens")
        tot = s.get("totalTokens")
        if isinstance(inp, int):
            out[key]["input"] += inp
        if isinstance(outp, int):
            out[key]["output"] += outp
        if isinstance(tot, int):
            out[key]["total"] += tot
    return out


def _diff(a: Dict[Tuple[str, str], Dict[str, int]], b: Dict[Tuple[str, str], Dict[str, int]]):
    keys = set(a.keys()) | set(b.keys())
    out: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for k in keys:
        aa = a.get(k, {"input": 0, "output": 0, "total": 0})
        bb = b.get(k, {"input": 0, "output": 0, "total": 0})

        raw_input = bb["input"] - aa["input"]
        raw_output = bb["output"] - aa["output"]
        raw_total = bb["total"] - aa["total"]

        # Session counters can reset (service restart/rotation). Keep report
        # monotonic by clamping negatives and surfacing reset metadata.
        reset_fields = []
        if raw_input < 0:
            reset_fields.append("input")
        if raw_output < 0:
            reset_fields.append("output")
        if raw_total < 0:
            reset_fields.append("total")

        out[k] = {
            "input": max(0, raw_input),
            "output": max(0, raw_output),
            "total": max(0, raw_total),
            "counterResetDetected": bool(reset_fields),
            "counterResetFields": reset_fields,
            "raw": {"input": raw_input, "output": raw_output, "total": raw_total},
        }
    return out


def main() -> int:
    args = _parse_args()
    day = args.day or _utc_today()

    rows = [r for r in _iter_rows(IN_PATH) if _day_of_row(r) == day]
    if not rows:
        print("NO_DATA")
        return 1

    first = min(rows, key=lambda r: r.get("tsMs") or 0)
    last = max(rows, key=lambda r: r.get("tsMs") or 0)

    a = _agg(first)
    b = _agg(last)
    d = _diff(a, b)

    if args.json:
        out = {
            "day": day,
            "firstTs": first.get("ts"),
            "lastTs": last.get("ts"),
            "counterResetDetected": any(v.get("counterResetDetected") for v in d.values()),
            "deltas": {
                f"{model}::{source_or_tag}": vals for (model, source_or_tag), vals in sorted(d.items())
            },
        }
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0

    print(f"LLM usage deltas (UTC day {day})")
    print(f"window: {first.get('ts')} -> {last.get('ts')}")
    print("")

    # Sorted by total, then input, then output.
    items = sorted(
        d.items(),
        key=lambda kv: (kv[1].get("total", 0), kv[1].get("input", 0), kv[1].get("output", 0)),
        reverse=True,
    )
    print(f"{'model':<28} {'source/tag':<18} {'input':>10} {'output':>10} {'total':>10} {'reset':>6}")
    print("-" * 96)
    for (model, source_or_tag), vals in items:
        reset_flag = "yes" if vals.get("counterResetDetected") else "no"
        print(
            f"{model:<28} {source_or_tag:<18} {vals['input']:>10} {vals['output']:>10} {vals['total']:>10} {reset_flag:>6}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise
    except Exception as e:
        print(f"ERROR {e}", file=sys.stderr)
        raise SystemExit(2)
