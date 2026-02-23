#!/usr/bin/env python3
"""Minimal reproducible unit for subagent benchmark artifacts.

Validates one subagent result JSON against required fields/types.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

REQUIRED = {
    "runId": str,
    "taskId": int,
    "agentLabel": str,
    "status": str,
    "summary": str,
    "deliverables": list,
    "timingsMs": dict,
    "tokenUsage": dict,
    "errors": list,
}
ALLOWED_STATUS = {"ok", "timeout", "error", "partial"}


def validate(payload: dict) -> list[str]:
    issues: list[str] = []
    for key, typ in REQUIRED.items():
        if key not in payload:
            issues.append(f"missing:{key}")
            continue
        if not isinstance(payload[key], typ):
            issues.append(f"type:{key}:expected_{typ.__name__}")
    if "status" in payload and payload["status"] not in ALLOWED_STATUS:
        issues.append(f"status:invalid:{payload['status']}")
    if isinstance(payload.get("summary"), str):
        line_count = len([ln for ln in payload["summary"].splitlines() if ln.strip()])
        if line_count < 5 or line_count > 10:
            issues.append("summary:must_be_5_to_10_nonempty_lines")
    if isinstance(payload.get("timingsMs"), dict):
        for k in ("started", "ended", "duration"):
            if k not in payload["timingsMs"]:
                issues.append(f"timingsMs:missing:{k}")
            elif not isinstance(payload["timingsMs"][k], int):
                issues.append(f"timingsMs:type:{k}:expected_int")
    return issues


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Path to JSON payload")
    args = ap.parse_args()

    p = Path(args.input)
    payload = json.loads(p.read_text())
    issues = validate(payload)
    if issues:
        print("INVALID")
        for item in issues:
            print(f"- {item}")
        return 1
    print("VALID")
    print(f"runId={payload['runId']} agentLabel={payload['agentLabel']} status={payload['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
