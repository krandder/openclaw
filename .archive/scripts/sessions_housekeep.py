#!/usr/bin/env python3
"""Auto-compaction for large session stores (deterministic, LLM-free).

OpenClaw keeps a session store JSON that can grow large over time, especially for
cron runs (agent:main:cron:...:run:<uuid>). This script performs *safe*
housekeeping by pruning old, low-value sessions according to rules.

Default behavior is DRY-RUN (no writes) unless --apply is provided.

What it does (v2):
- Reads the session store JSON (defaults to OpenClaw main agent store).
- Prunes cron-run sessions via two safe rules:
  1) age-based: sessions older than --max-age-days
  2) count-based: keep only the most recent --keep-per-cron sessions per cron id
     (with an optional --min-age-hours floor to avoid racing active runs)

What it intentionally does NOT do:
- It does not attempt to rewrite/compact message history inside a session.
- It does not touch non-matching sessions (e.g., user chats) unless explicitly
  enabled in future versions.

Exit codes:
  0 success
  2 invalid args / missing store
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Dict, Any, List, Tuple


DEFAULT_STORE = "/home/ubuntu/.openclaw/agents/main/sessions/sessions.json"


CRON_RUN_KEY_RE = re.compile(r"^agent:main:cron:([^:]+):run:[0-9a-f-]{36}$")


@dataclass
class PruneCandidate:
    key: str
    updatedAt: int
    ageDays: float
    reason: str


def _utc_now_ms() -> int:
    return int(time.time() * 1000)


def _load(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _atomic_write(path: str, data: Dict[str, Any]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def _cron_id(key: str) -> str | None:
    m = CRON_RUN_KEY_RE.match(key)
    if not m:
        return None
    return m.group(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=DEFAULT_STORE)
    ap.add_argument("--max-age-days", type=float, default=7.0)
    ap.add_argument("--keep-per-cron", type=int, default=75, help="Keep N most-recent cron-run sessions per cron id")
    ap.add_argument("--min-age-hours", type=float, default=1.0, help="Do not prune sessions newer than this")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="Print NO_REPLY unless pruning would occur")
    args = ap.parse_args()

    try:
        store = _load(args.store)
    except FileNotFoundError:
        print(f"ERROR store_not_found path={args.store}", file=sys.stderr)
        return 2

    now = _utc_now_ms()
    max_age_ms = int(args.max_age_days * 24 * 3600 * 1000)
    min_age_ms = int(args.min_age_hours * 3600 * 1000)

    candidates: List[PruneCandidate] = []

    # Index cron-run sessions by cron id for count-based pruning.
    cron_index: Dict[str, List[Tuple[str, int]]] = {}
    for key, sess in store.items():
        if not isinstance(sess, dict):
            continue
        updated_at = sess.get("updatedAt")
        if not isinstance(updated_at, int):
            continue
        cid = _cron_id(key)
        if cid:
            cron_index.setdefault(cid, []).append((key, updated_at))

    # Count-based: keep most recent N per cron id.
    if args.keep_per_cron >= 0:
        for cid, items in cron_index.items():
            items_sorted = sorted(items, key=lambda kv: kv[1], reverse=True)
            for key, updated_at in items_sorted[args.keep_per_cron :]:
                age_ms = now - updated_at
                if age_ms < min_age_ms:
                    continue
                candidates.append(
                    PruneCandidate(
                        key=key,
                        updatedAt=updated_at,
                        ageDays=age_ms / (24 * 3600 * 1000),
                        reason=f"cron_run_keep_per_cron_exceeded:{cid}",
                    )
                )

    # Age-based: prune old cron-run sessions.
    for cid, items in cron_index.items():
        for key, updated_at in items:
            age_ms = now - updated_at
            if age_ms < max_age_ms:
                continue
            if age_ms < min_age_ms:
                continue
            candidates.append(
                PruneCandidate(
                    key=key,
                    updatedAt=updated_at,
                    ageDays=age_ms / (24 * 3600 * 1000),
                    reason=f"cron_run_max_age_exceeded:{cid}",
                )
            )

    # De-dupe candidates by key (a key may hit both rules).
    uniq: Dict[str, PruneCandidate] = {}
    for c in candidates:
        prev = uniq.get(c.key)
        if prev is None or c.updatedAt < prev.updatedAt:
            uniq[c.key] = c
    candidates = list(uniq.values())

    if not candidates:
        print("NO_REPLY")
        return 0

    if args.quiet and not args.apply:
        print(f"PRUNE candidates={len(candidates)} store={args.store} maxAgeDays={args.max_age_days}")
        return 0

    if not args.quiet:
        print(f"FOUND candidates={len(candidates)} store={args.store} maxAgeDays={args.max_age_days}")
        for c in sorted(candidates, key=lambda x: x.updatedAt)[:20]:
            print(f"- {c.reason} ageDays={c.ageDays:.1f} key={c.key}")
        if len(candidates) > 20:
            print(f"... ({len(candidates)-20} more)")

    if not args.apply:
        if not args.quiet:
            print("DRY_RUN (use --apply to prune)")
        return 0

    for c in candidates:
        store.pop(c.key, None)

    _atomic_write(args.store, store)
    if args.quiet:
        print(f"PRUNED pruned={len(candidates)} store={args.store}")
    else:
        print(f"APPLIED pruned={len(candidates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
