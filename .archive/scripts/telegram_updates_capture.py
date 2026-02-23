#!/usr/bin/env python3
"""Capture raw Telegram Bot API updates to a JSONL file.

Useful for debugging why specific group/user messages are not being processed.

Usage:
  TELEGRAM_BOT_TOKEN=... python3 scripts/telegram_updates_capture.py \
    --out .taskmaster/tasks/t30-updates.jsonl --duration 180 --chat-id -5270769777

Notes:
- This uses getUpdates polling (not webhooks).
- It persists offset in the JSONL output (last_update_id) so reruns can continue.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import urllib.request


def _env(*names: str) -> Optional[str]:
    for n in names:
        v = os.environ.get(n)
        if v:
            return v
    return None


def _load_last_offset(path: Path) -> Optional[int]:
    if not path.exists():
        return None
    last = None
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict) and "update_id" in obj:
                    try:
                        last = int(obj["update_id"])
                    except Exception:
                        pass
    except Exception:
        return None
    if last is None:
        return None
    return last + 1


def _get_updates(token: str, offset: Optional[int], timeout: int, limit: int) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/getUpdates"
    payload = {"timeout": timeout, "limit": limit}
    if offset is not None:
        payload["offset"] = offset

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout + 10) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def _extract_chat_id(update: dict[str, Any]) -> Optional[int]:
    # handle common update types
    for k in (
        "message",
        "edited_message",
        "channel_post",
        "edited_channel_post",
        "my_chat_member",
        "chat_member",
    ):
        if k in update and isinstance(update[k], dict):
            chat = update[k].get("chat")
            if isinstance(chat, dict) and "id" in chat:
                try:
                    return int(chat["id"])
                except Exception:
                    return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".taskmaster/tasks/telegram-updates-capture.jsonl")
    ap.add_argument("--duration", type=int, default=180, help="seconds")
    ap.add_argument("--chat-id", type=int, default=None, help="filter to a specific chat_id")
    ap.add_argument("--timeout", type=int, default=25, help="getUpdates long-poll timeout")
    ap.add_argument("--limit", type=int, default=100)
    args = ap.parse_args()

    token = _env("TELEGRAM_BOT_TOKEN", "TG_BOT_TOKEN")
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN (or TG_BOT_TOKEN) is required", file=sys.stderr)
        return 2

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    offset = _load_last_offset(out_path)
    start = time.time()
    captured = 0
    total = 0

    while (time.time() - start) < args.duration:
        try:
            resp = _get_updates(token, offset=offset, timeout=args.timeout, limit=args.limit)
        except Exception as e:
            print(f"WARN: getUpdates failed: {e}", file=sys.stderr)
            time.sleep(2)
            continue

        if not isinstance(resp, dict) or not resp.get("ok"):
            print(f"WARN: unexpected response: {resp}", file=sys.stderr)
            time.sleep(2)
            continue

        results = resp.get("result") or []
        if not isinstance(results, list):
            time.sleep(1)
            continue

        if not results:
            continue

        with out_path.open("a", encoding="utf-8") as f:
            for upd in results:
                if not isinstance(upd, dict) or "update_id" not in upd:
                    continue
                total += 1
                cid = _extract_chat_id(upd)
                if args.chat_id is not None and cid is not None and cid != args.chat_id:
                    # still advance offset
                    offset = int(upd["update_id"]) + 1
                    continue

                f.write(json.dumps(upd, ensure_ascii=False) + "\n")
                captured += 1
                offset = int(upd["update_id"]) + 1

    print(json.dumps({"out": str(out_path), "captured": captured, "total_updates": total, "offset": offset}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
