#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def validate_result(obj: dict[str, Any]) -> tuple[bool, str]:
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
    for key in required:
        if key not in obj:
            return False, f"missing:{key}"

    if not isinstance(obj["runId"], str) or not obj["runId"].strip():
        return False, "runId"
    if not isinstance(obj["taskId"], str) or not obj["taskId"].startswith("T"):
        return False, "taskId"
    if not isinstance(obj["agentLabel"], str) or not obj["agentLabel"].strip():
        return False, "agentLabel"
    if obj["status"] not in ("ok", "timeout", "error"):
        return False, "status"

    if not isinstance(obj["summary"], list) or not (1 <= len(obj["summary"]) <= 10):
        return False, "summary"
    if any(not isinstance(line, str) or not line.strip() for line in obj["summary"]):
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

    timings = obj["timingsMs"]
    if not isinstance(timings, dict):
        return False, "timingsMs"
    for key in ("startedAtMs", "endedAtMs", "durationMs"):
        if not isinstance(timings.get(key), int) or timings.get(key) < 0:
            return False, f"timingsMs.{key}"

    usage = obj["tokenUsage"]
    if not isinstance(usage, dict):
        return False, "tokenUsage"
    for key in ("input", "output", "total"):
        if not isinstance(usage.get(key), int) or usage.get(key) < 0:
            return False, f"tokenUsage.{key}"

    if not isinstance(obj["errors"], list) or any(not isinstance(e, str) for e in obj["errors"]):
        return False, "errors"

    return True, "ok"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Collect sub-agent result artifacts into data/subagent-bench/<runId>/ and build manifest.json"
        )
    )
    p.add_argument("--run-id", help="Expected runId. If omitted, inferred from first result.")
    p.add_argument(
        "--expected",
        action="append",
        default=[],
        help="Expected agent label (repeatable).",
    )
    p.add_argument(
        "--result",
        action="append",
        default=[],
        required=True,
        help="Path to result JSON (repeatable).",
    )
    p.add_argument(
        "--out-root",
        default="data/subagent-bench",
        help="Collector output root (default: data/subagent-bench).",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    result_paths = sorted(Path(p).resolve() for p in args.result)
    loaded: list[dict[str, Any]] = []

    for p in result_paths:
        if not p.exists():
            print(f"ERROR: result file not found: {p}")
            return 2
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"ERROR: invalid json in {p}: {type(exc).__name__}")
            return 2
        if not isinstance(data, dict):
            print(f"ERROR: result root is not object: {p}")
            return 2
        ok, reason = validate_result(data)
        if not ok:
            print(f"ERROR: invalid result {p}: {reason}")
            return 2
        data["_sourcePath"] = str(p)
        loaded.append(data)

    run_id = args.run_id or loaded[0]["runId"]
    if any(r["runId"] != run_id for r in loaded):
        print("ERROR: mixed runId values in results")
        return 2

    labels = [r["agentLabel"] for r in loaded]
    if len(set(labels)) != len(labels):
        print("ERROR: duplicate agentLabel in results")
        return 2

    out_dir = Path(args.out_root).resolve() / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    entries = []
    for r in sorted(loaded, key=lambda x: x["agentLabel"]):
        label = r["agentLabel"]
        artifact_path = out_dir / f"{label}.json"
        copy = dict(r)
        copy.pop("_sourcePath", None)
        artifact_path.write_text(json.dumps(copy, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        entries.append(
            {
                "agentLabel": label,
                "status": r["status"],
                "source": r["_sourcePath"],
                "artifact": str(artifact_path),
            }
        )

    expected = sorted(set(args.expected))
    received = sorted(labels)
    missing = sorted(set(expected) - set(received))
    unexpected = sorted(set(received) - set(expected)) if expected else []

    manifest = {
        "runId": run_id,
        "generatedAtUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expected": expected,
        "received": received,
        "missing": missing,
        "unexpected": unexpected,
        "entries": entries,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"OK runId={run_id} received={len(received)} missing={len(missing)} out={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
