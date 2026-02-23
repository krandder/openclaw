#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from collections import deque
from pathlib import Path
from typing import Any

ROOT = Path("/home/ubuntu/.openclaw/workspace")
LEASES = ROOT / "data/lane-runtime/leases.json"
RUNMAP = ROOT / "data/lane-runtime/run_task_map.jsonl"


def now_ms() -> int:
    return int(time.time() * 1000)


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _latest_run_id(lane_path: str, max_lines: int = 2000) -> str | None:
    if not RUNMAP.exists():
        return None
    try:
        tail = deque(maxlen=max_lines)
        with RUNMAP.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    tail.append(line)
        for line in reversed(tail):
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if str(obj.get("lanePath") or "") != lane_path:
                continue
            run_id = obj.get("runId")
            if isinstance(run_id, str) and run_id.strip():
                return run_id.strip()
    except Exception:
        return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Heartbeat lane lease and record audit event")
    ap.add_argument("--task-id", type=int, help="Task id to heartbeat (lanePath=T<id>)")
    ap.add_argument("--lane-path", help="Explicit lane path (overrides task-id)")
    ap.add_argument("--owner-session-key", default="", help="Optional owner session key")
    ap.add_argument("--run-id", default="", help="Optional run id (defaults to latest for lane)")
    ap.add_argument("--ttl-sec", type=int, default=600, help="Lease TTL seconds")
    ap.add_argument("--allow-create", choices=["true", "false"], default="true", help="Create lease if missing")
    args = ap.parse_args()

    lane_path = (args.lane_path or "").strip()
    if not lane_path and args.task_id:
        lane_path = f"T{int(args.task_id)}"
    if not lane_path:
        print(json.dumps({"ok": False, "error": "missing_lane_path"}))
        return 1

    now = now_ms()
    run_id = (args.run_id or "").strip() or _latest_run_id(lane_path) or f"heartbeat-{lane_path}-{now}"
    owner_key = (args.owner_session_key or "").strip() or None

    leases = _load_json(LEASES, {"items": []})
    items = leases.get("items") if isinstance(leases, dict) else []
    if not isinstance(items, list):
        items = []
    found = None
    for it in items:
        if isinstance(it, dict) and str(it.get("lanePath") or "") == lane_path:
            found = it
            break
    if found is None:
        if args.allow_create != "true":
            print(json.dumps({"ok": False, "error": "lease_missing", "lanePath": lane_path}))
            return 1
        found = {"lanePath": lane_path, "createdAtMs": now}
        items.append(found)

    found["status"] = "active"
    found["lastHeartbeatAtMs"] = now
    found["expiresAtMs"] = now + int(args.ttl_sec) * 1000
    if owner_key:
        found["ownerSessionKey"] = owner_key
    if run_id:
        found["runId"] = run_id

    LEASES.parent.mkdir(parents=True, exist_ok=True)
    LEASES.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        RUNMAP.parent.mkdir(parents=True, exist_ok=True)
        with RUNMAP.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "tsMs": now,
                "runId": run_id,
                "lanePath": lane_path,
                "taskId": int(args.task_id) if args.task_id else None,
                "state": "heartbeat",
                "source": "lane_heartbeat",
            }, ensure_ascii=False) + "\n")
    except Exception:
        pass

    print(json.dumps({"ok": True, "lanePath": lane_path, "runId": run_id, "tsMs": now}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
