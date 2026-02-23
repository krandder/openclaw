#!/usr/bin/env python3
"""LLM usage snapshotter.

Reads per-session token counters from `openclaw sessions --json` and appends a
compact snapshot row to data/llm-usage/snapshots.jsonl.

Design goals:
- deterministic, fast (<1s typical)
- append-only JSONL for easy diffs/grep
- safe if some sessions omit token fields

Output:
- prints a one-line summary (for logs)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

WORKSPACE = Path("/home/ubuntu/.openclaw/workspace")
OUT_DIR = WORKSPACE / "data" / "llm-usage"
OUT_PATH = OUT_DIR / "snapshots.jsonl"
TAGS_PATH = WORKSPACE / "data" / "sessions" / "tags.json"


def _run_openclaw_sessions() -> Dict[str, Any]:
    # Keep command stable and shell-free.
    proc = subprocess.run(
        ["openclaw", "sessions", "--json"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"openclaw sessions failed rc={proc.returncode}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _infer_source(session_key: str) -> str:
    # Common key patterns:
    # - agent:main:cron:<jobid>
    # - agent:main:telegram:direct:<chatid>
    # - agent:isolated:...
    if ":cron:" in session_key:
        return "cron"
    if ":telegram:" in session_key:
        return "telegram"
    if ":whatsapp:" in session_key:
        return "whatsapp"
    if ":discord:" in session_key:
        return "discord"
    if ":signal:" in session_key:
        return "signal"
    return "other"


def _load_session_tags() -> Dict[str, Any]:
    if not TAGS_PATH.exists():
        return {}
    try:
        obj = json.loads(TAGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return obj if isinstance(obj, dict) else {}


def _normalize_tags(v: Any) -> List[str]:
    if isinstance(v, str):
        s = v.strip()
        return [s] if s else []
    if isinstance(v, list):
        out: List[str] = []
        for x in v:
            if not isinstance(x, str):
                continue
            s = x.strip()
            if s:
                out.append(s)
        # stable de-dup preserving order
        seen = set()
        uniq: List[str] = []
        for t in out:
            if t in seen:
                continue
            seen.add(t)
            uniq.append(t)
        return uniq
    return []


def _compact_sessions(sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    tags_map = _load_session_tags()
    for s in sessions:
        key = s.get("key")
        if not key:
            continue
        tags = _normalize_tags(tags_map.get(key))
        out.append(
            {
                "key": key,
                "kind": s.get("kind"),
                "model": s.get("model"),
                "source": _infer_source(key),
                "tag": (tags[0] if tags else None),
                "tags": tags,
                "updatedAt": s.get("updatedAt"),
                "inputTokens": s.get("inputTokens"),
                "outputTokens": s.get("outputTokens"),
                "totalTokens": s.get("totalTokens"),
                "totalTokensFresh": s.get("totalTokensFresh"),
            }
        )
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    now_ms = int(time.time() * 1000)
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ms / 1000))

    payload = _run_openclaw_sessions()
    sessions = payload.get("sessions") or []

    row = {
        "ts": now_iso,
        "tsMs": now_ms,
        "sessionsPath": payload.get("path"),
        "count": payload.get("count"),
        "sessions": _compact_sessions(sessions),
    }

    # Atomic-ish append.
    with OUT_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Summarize token coverage for quick debugging.
    with_tokens = sum(1 for s in row["sessions"] if s.get("inputTokens") is not None or s.get("outputTokens") is not None)
    print(f"OK snapshot ts={now_iso} sessions={len(row['sessions'])} sessions_with_tokens={with_tokens} out={OUT_PATH}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise
    except Exception as e:
        print(f"ERROR {e}", file=sys.stderr)
        raise SystemExit(2)
