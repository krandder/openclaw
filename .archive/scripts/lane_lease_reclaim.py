#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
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


def _task_id_from_lane(lane_path: str) -> int | None:
    if not lane_path:
        return None
    if lane_path.startswith("T"):
        rest = lane_path[1:]
        if "/" in rest:
            rest = rest.split("/", 1)[0]
        try:
            return int(rest)
        except Exception:
            return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Reclaim expired lane leases")
    ap.add_argument("--grace-sec", type=int, default=0, help="Grace period past expiresAtMs before reclaim")
    ap.add_argument("--max", type=int, default=200, help="Max leases to reclaim in one run")
    args = ap.parse_args()

    now = now_ms()
    grace_ms = max(0, int(args.grace_sec)) * 1000
    max_reclaim = max(1, int(args.max))

    leases = _load_json(LEASES, {"items": []})
    items = leases.get("items") if isinstance(leases, dict) else []
    if not isinstance(items, list):
        items = []

    reclaimed: list[dict[str, Any]] = []
    changed = False
    for it in items:
        if len(reclaimed) >= max_reclaim:
            break
        if not isinstance(it, dict):
            continue
        if str(it.get("status") or "") != "active":
            continue
        exp = it.get("expiresAtMs")
        try:
            exp_i = int(exp) if exp is not None else 0
        except Exception:
            exp_i = 0
        if exp_i and (exp_i + grace_ms) > now:
            continue
        lane_path = str(it.get("lanePath") or "").strip()
        if not lane_path:
            continue
        it["status"] = "stale_reclaimed"
        it["releasedAtMs"] = now
        it["expiresAtMs"] = now
        it["reclaimedAtMs"] = now
        changed = True
        reclaimed.append({
            "lanePath": lane_path,
            "runId": it.get("runId"),
            "ownerSessionKey": it.get("ownerSessionKey"),
            "expiresAtMs": exp_i,
        })

    if changed:
        LEASES.parent.mkdir(parents=True, exist_ok=True)
        LEASES.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        try:
            RUNMAP.parent.mkdir(parents=True, exist_ok=True)
            with RUNMAP.open("a", encoding="utf-8") as f:
                for rec in reclaimed:
                    lane_path = str(rec.get("lanePath") or "")
                    f.write(json.dumps({
                        "tsMs": now,
                        "runId": rec.get("runId") or f"reclaim-{lane_path}-{now}",
                        "lanePath": lane_path,
                        "taskId": _task_id_from_lane(lane_path),
                        "state": "stale_reclaimed",
                        "source": "lane_lease_reclaim",
                        "reason": "expired_lease",
                    }, ensure_ascii=False) + "\n")
        except Exception:
            pass

    print(json.dumps({"ok": True, "reclaimed": reclaimed, "count": len(reclaimed), "tsMs": now}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
