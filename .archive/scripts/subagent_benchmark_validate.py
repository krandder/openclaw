#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent / "subagent_benchmark_schema.json"


def fail(msg: str) -> int:
    print(f"INVALID: {msg}")
    return 1


def validate(obj: dict) -> tuple[bool, str]:
    required = [
        "runId",
        "taskId",
        "agentLabel",
        "status",
        "summary",
        "deliverables",
        "timingsMs",
        "tokenUsage",
        "errors",
    ]
    for k in required:
        if k not in obj:
            return False, f"missing:{k}"

    if not isinstance(obj["runId"], str) or len(obj["runId"].strip()) < 3:
        return False, "runId"
    if not isinstance(obj["taskId"], str) or not obj["taskId"].startswith("T"):
        return False, "taskId"
    if obj["status"] not in ("ok", "timeout", "error"):
        return False, "status"

    if not isinstance(obj["summary"], list) or not (1 <= len(obj["summary"]) <= 10):
        return False, "summary"
    if any(not isinstance(x, str) or not x.strip() for x in obj["summary"]):
        return False, "summary.items"

    if not isinstance(obj["deliverables"], list):
        return False, "deliverables"
    for i, d in enumerate(obj["deliverables"]):
        if not isinstance(d, dict):
            return False, f"deliverables[{i}]"
        if d.get("kind") not in ("diff", "path", "note", "url"):
            return False, f"deliverables[{i}].kind"
        if not isinstance(d.get("ref"), str) or not d.get("ref").strip():
            return False, f"deliverables[{i}].ref"

    t = obj["timingsMs"]
    if not isinstance(t, dict):
        return False, "timingsMs"
    for k in ("startedAtMs", "endedAtMs", "durationMs"):
        if not isinstance(t.get(k), int) or t.get(k) < 0:
            return False, f"timingsMs.{k}"

    u = obj["tokenUsage"]
    if not isinstance(u, dict):
        return False, "tokenUsage"
    for k in ("input", "output", "total"):
        if not isinstance(u.get(k), int) or u.get(k) < 0:
            return False, f"tokenUsage.{k}"

    if not isinstance(obj["errors"], list) or any(not isinstance(e, str) for e in obj["errors"]):
        return False, "errors"

    return True, "ok"


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: subagent_benchmark_validate.py <result.json>")
        return 2

    p = Path(sys.argv[1])
    if not p.exists():
        return fail("file_not_found")

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return fail(f"invalid_json:{type(e).__name__}")

    if not isinstance(data, dict):
        return fail("root_not_object")

    ok, reason = validate(data)
    if not ok:
        return fail(reason)

    print("VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
