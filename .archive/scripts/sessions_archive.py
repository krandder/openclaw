#!/usr/bin/env python3
"""Archive old cron-run sessions so they don't clutter the dashboard.

Design:
- We do NOT delete sessions.
- We maintain an overlay map file (workspace): data/sessions/archive.json
  {"archived": {"<sessionKey>": {"ts": "...", "reason": "..."}}}
- The dashboard exporter reads this file and filters archived sessions.

By default, this script archives sessions that look like cron-run sessions:
- session label starts with "Cron:"
- OR sessionKey contains ":cron:"

We only archive when the session is older than --min-age-sec (default 600s)
so we don't hide currently-running jobs.

Usage:
  python3 scripts/sessions_archive.py --apply
  python3 scripts/sessions_archive.py --apply --min-age-sec 120
  python3 scripts/sessions_archive.py --dry-run
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/home/ubuntu/.openclaw/workspace")
ARCHIVE = ROOT / "data/sessions/archive.json"

SESSION_STORES = {
    "orchestrator": Path("/home/ubuntu/.openclaw/agents/orchestrator/sessions/sessions.json"),
    "ops": Path("/home/ubuntu/.openclaw/agents/ops/sessions/sessions.json"),
    "coder": Path("/home/ubuntu/.openclaw/agents/coder/sessions/sessions.json"),
    "researcher": Path("/home/ubuntu/.openclaw/agents/researcher/sessions/sessions.json"),
    "main": Path("/home/ubuntu/.openclaw/agents/main/sessions/sessions.json"),
}


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def is_cron_like(session_key: str, meta: dict[str, Any]) -> bool:
    label = str(meta.get("label") or "")
    if label.startswith("Cron:"):
        return True
    if ":cron:" in (session_key or ""):
        return True
    # Some cron runs may not have label but have chatType
    chat_type = str(meta.get("chatType") or "")
    if chat_type == "cron":
        return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min-age-sec", type=int, default=600)
    args = ap.parse_args()

    if args.dry_run:
        args.apply = False

    state = read_json(ARCHIVE)
    if not isinstance(state, dict):
        state = {}
    archived = state.get("archived")
    if not isinstance(archived, dict):
        archived = {}

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    candidates: list[tuple[str, str, int | None]] = []  # (agent, sessionKey, ageSec)

    for agent, store in SESSION_STORES.items():
        idx = read_json(store)
        if not isinstance(idx, dict):
            continue
        for sk, meta in idx.items():
            if not isinstance(meta, dict):
                continue
            if sk in archived:
                continue
            if not is_cron_like(sk, meta):
                continue

            updated_at = meta.get("updatedAt")
            try:
                updated_at_ms = int(updated_at) if updated_at is not None else None
            except Exception:
                updated_at_ms = None
            age_sec = int((now_ms - updated_at_ms) / 1000) if updated_at_ms else None
            if age_sec is not None and age_sec < int(args.min_age_sec):
                continue

            candidates.append((agent, sk, age_sec))

    # Deterministic ordering
    candidates.sort(key=lambda x: (x[0], x[2] if x[2] is not None else 10**9, x[1]))

    for agent, sk, age_sec in candidates:
        archived[sk] = {
            "ts": utcnow_iso(),
            "reason": f"auto-archive cron-like session (agent={agent})",
            "ageSec": age_sec,
        }

    state["archived"] = archived
    state["updatedAt"] = utcnow_iso()

    if args.apply:
        write_json(ARCHIVE, state)

    print(
        json.dumps(
            {
                "apply": bool(args.apply),
                "minAgeSec": args.min_age_sec,
                "newArchived": len(candidates),
                "archivePath": str(ARCHIVE),
            },
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
