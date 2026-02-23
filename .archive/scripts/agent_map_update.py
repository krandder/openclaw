#!/usr/bin/env python3
"""Upsert task->agent session mapping for dashboard visibility.

Supports multiple concurrent assignments per task, while preserving legacy fields
(`sessionKey`, `label`, `agentId`) for backward-compatible readers.

File format: data/task-dashboard/agent_map.json
{
  "<taskId>": {
    "taskId": 274,
    "sessionKey": "agent:coder:subagent:...",     # latest assignment (legacy)
    "label": "T315 coder",                        # latest assignment (legacy)
    "agentId": "coder",                           # latest assignment (legacy)
    "subTaskId": 315,                               # latest assignment
    "updatedAtMs": 123,
    "assignments": [
      {
        "taskId": 274,
        "subTaskId": 315,
        "sessionKey": "agent:coder:subagent:...",
        "label": "T315 coder",
        "agentId": "coder",
        "updatedAtMs": 123
      },
      ...
    ]
  }
}
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

ROOT = Path("/home/ubuntu/.openclaw/workspace")
AGENT_MAP = ROOT / "data/task-dashboard/agent_map.json"


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _normalize_entry(raw: Any, task_id: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}

    entry: dict[str, Any] = {
        "taskId": task_id,
        "sessionKey": str(raw.get("sessionKey") or ""),
        "sessionFile": str(raw.get("sessionFile") or ""),
        "label": str(raw.get("label") or ""),
        "agentId": str(raw.get("agentId") or ""),
        "subTaskId": raw.get("subTaskId"),
        "updatedAtMs": int(raw.get("updatedAtMs") or 0),
        "assignments": [],
    }

    assignments = raw.get("assignments")
    if isinstance(assignments, list):
        for a in assignments:
            if not isinstance(a, dict):
                continue
            item = {
                "taskId": int(a.get("taskId") or task_id),
                "subTaskId": a.get("subTaskId"),
                "sessionKey": str(a.get("sessionKey") or ""),
                "sessionFile": str(a.get("sessionFile") or ""),
                "label": str(a.get("label") or ""),
                "agentId": str(a.get("agentId") or ""),
                "updatedAtMs": int(a.get("updatedAtMs") or 0),
            }
            entry["assignments"].append(item)

    return entry


def _assignment_key(a: dict[str, Any]) -> tuple[Any, ...]:
    return (
        a.get("subTaskId"),
        a.get("agentId"),
        a.get("sessionKey"),
        a.get("label"),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task-id", type=int, required=True)
    ap.add_argument("--sub-task-id", type=int, required=False)
    ap.add_argument("--session-key", type=str, required=True)
    ap.add_argument("--label", type=str, default="")
    ap.add_argument("--agent-id", type=str, default="")
    ap.add_argument("--session-file", type=str, default="")
    args = ap.parse_args()

    now_ms = int(time.time() * 1000)

    m = _read_json(AGENT_MAP)

    key = str(args.task_id)
    entry = _normalize_entry(m.get(key), args.task_id)

    new_assignment = {
        "taskId": args.task_id,
        "subTaskId": args.sub_task_id,
        "sessionKey": args.session_key,
        "sessionFile": args.session_file,
        "label": args.label,
        "agentId": args.agent_id,
        "updatedAtMs": now_ms,
    }

    # Append-only history of task/session associations.
    out_assignments: list[dict[str, Any]] = list(entry.get("assignments", []))
    out_assignments.append(new_assignment)

    # Keep insertion order (append-only semantics). Trim only extreme growth.
    if len(out_assignments) > 500:
        out_assignments = out_assignments[-500:]

    entry["taskId"] = args.task_id
    entry["sessionKey"] = args.session_key
    entry["sessionFile"] = args.session_file
    entry["label"] = args.label
    entry["agentId"] = args.agent_id
    entry["subTaskId"] = args.sub_task_id
    entry["updatedAtMs"] = now_ms
    entry["assignments"] = out_assignments

    m[key] = entry

    AGENT_MAP.parent.mkdir(parents=True, exist_ok=True)
    AGENT_MAP.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
