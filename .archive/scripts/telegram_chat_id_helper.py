#!/usr/bin/env python3
"""telegram_chat_id_helper.py

Goal: help capture Telegram chat_id(s) for new groups without changing OpenClaw allowlist.

How it works:
- Calls Telegram Bot API getUpdates using the botToken from ~/.openclaw/openclaw.json
- Prints any chat ids discovered in the update stream (groups/supergroups/channels/DMs)
- Persists last update_id offset in data/telegram_chat_id_helper_state.json

Usage:
  python3 scripts/telegram_chat_id_helper.py --once
  python3 scripts/telegram_chat_id_helper.py --poll 30

Notes:
- Requires outbound HTTPS to api.telegram.org.
- This does NOT alter OpenClaw config; it is a discovery helper.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from typing import Any, Dict, Optional, Set, Tuple

OPENCLAW_CONFIG = os.path.expanduser("~/.openclaw/openclaw.json")
STATE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "telegram_chat_id_helper_state.json")


def _load_bot_token() -> str:
    with open(OPENCLAW_CONFIG, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    token = cfg.get("channels", {}).get("telegram", {}).get("botToken")
    if not token or not isinstance(token, str):
        raise SystemExit("ERROR: telegram botToken not found in ~/.openclaw/openclaw.json")
    return token


def _load_state() -> Dict[str, Any]:
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _save_state(state: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, STATE_PATH)


def _api_get_updates(token: str, offset: Optional[int], timeout: int = 0, limit: int = 100) -> Dict[str, Any]:
    params = []
    if offset is not None:
        params.append(f"offset={offset}")
    params.append(f"timeout={int(timeout)}")
    params.append(f"limit={int(limit)}")
    url = f"https://api.telegram.org/bot{token}/getUpdates?" + "&".join(params)
    req = urllib.request.Request(url, headers={"User-Agent": "openclaw-telegram-chatid-helper/1.0"})
    with urllib.request.urlopen(req, timeout=max(5, timeout + 5)) as resp:
        body = resp.read().decode("utf-8")
    data = json.loads(body)
    return data


def _extract_chat_ids(update: Dict[str, Any]) -> Set[Tuple[int, str]]:
    """Return set of (chat_id, title_or_username) discovered in an update."""
    out: Set[Tuple[int, str]] = set()

    def consider(chat: Dict[str, Any]):
        if not isinstance(chat, dict):
            return
        cid = chat.get("id")
        if not isinstance(cid, int):
            return
        label = chat.get("title") or chat.get("username") or chat.get("type") or "chat"
        out.add((cid, str(label)))

    # Common update shapes
    msg = update.get("message") or update.get("edited_message")
    if isinstance(msg, dict):
        consider(msg.get("chat", {}))

    channel_post = update.get("channel_post") or update.get("edited_channel_post")
    if isinstance(channel_post, dict):
        consider(channel_post.get("chat", {}))

    callback = update.get("callback_query")
    if isinstance(callback, dict):
        msg2 = callback.get("message")
        if isinstance(msg2, dict):
            consider(msg2.get("chat", {}))

    my_chat_member = update.get("my_chat_member")
    if isinstance(my_chat_member, dict):
        consider(my_chat_member.get("chat", {}))

    chat_member = update.get("chat_member")
    if isinstance(chat_member, dict):
        consider(chat_member.get("chat", {}))

    return out


def run_once(token: str, state: Dict[str, Any], longpoll_seconds: int = 0) -> int:
    offset = state.get("offset")
    if offset is not None and not isinstance(offset, int):
        offset = None

    data = _api_get_updates(token, offset=offset, timeout=longpoll_seconds)
    if not data.get("ok"):
        raise SystemExit(f"ERROR: Telegram API getUpdates failed: {data}")

    results = data.get("result", [])
    if not isinstance(results, list):
        raise SystemExit(f"ERROR: Unexpected Telegram API response shape: {data}")

    seen: Set[Tuple[int, str]] = set()
    max_update_id: Optional[int] = None

    for upd in results:
        if not isinstance(upd, dict):
            continue
        uid = upd.get("update_id")
        if isinstance(uid, int):
            max_update_id = uid if max_update_id is None else max(max_update_id, uid)
        seen |= _extract_chat_ids(upd)

    if seen:
        # Stable output (sorted)
        for cid, label in sorted(seen, key=lambda x: x[0]):
            print(f"chat_id={cid} label={label}")
    else:
        print("NO_CHATS_FOUND")

    if max_update_id is not None:
        state["offset"] = int(max_update_id) + 1
        state["updatedAt"] = int(time.time())
        _save_state(state)

    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="Run one fetch (no long-poll).")
    ap.add_argument("--poll", type=int, default=0, help="Poll for N seconds (long-poll in loop).")
    args = ap.parse_args()

    token = _load_bot_token()
    state = _load_state()

    if args.once or args.poll <= 0:
        return run_once(token, state, longpoll_seconds=0)

    end = time.time() + args.poll
    while time.time() < end:
        # use long-poll up to 20s chunks
        remaining = int(end - time.time())
        lp = 20 if remaining > 20 else max(1, remaining)
        run_once(token, state, longpoll_seconds=lp)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
