#!/usr/bin/env python3
"""
Telegram inbox monitor for @azsantosk.

Reads Bot API updates and emits a concise JSON report:
- unread_or_unresponded_dms
- candidate_groups_of_interest

Auth:
  export TELEGRAM_BOT_TOKEN=...  (or TG_BOT_TOKEN)

Usage:
  python3 scripts/telegram_inbox_monitor.py --limit 200 --hours 72
"""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from collections import defaultdict


def api_get(token: str, method: str, params: dict) -> dict:
    qs = urllib.parse.urlencode(params)
    url = f"https://api.telegram.org/bot{token}/{method}?{qs}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_msg(update: dict) -> dict | None:
    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return None
    chat = msg.get("chat", {})
    frm = msg.get("from", {})
    return {
        "update_id": update.get("update_id"),
        "date": int(msg.get("date", 0)),
        "chat_id": chat.get("id"),
        "chat_type": chat.get("type"),
        "chat_title": chat.get("title") or chat.get("username") or str(chat.get("id")),
        "from_id": frm.get("id"),
        "from_is_bot": bool(frm.get("is_bot", False)),
        "from_username": frm.get("username"),
        "text": msg.get("text") or msg.get("caption") or "",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--hours", type=int, default=72)
    ap.add_argument("--updates-file", help="Optional path to Bot API getUpdates JSON fixture")
    args = ap.parse_args()

    if args.updates_file:
        with open(args.updates_file, "r", encoding="utf-8") as f:
            upd = json.load(f)
    else:
        token = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TG_BOT_TOKEN")
        if not token:
            print("ERROR: TELEGRAM_BOT_TOKEN (or TG_BOT_TOKEN) is required", flush=True)
            return 2

        upd = api_get(token, "getUpdates", {"limit": args.limit, "timeout": 1, "allowed_updates": json.dumps(["message", "edited_message"])})
        if not upd.get("ok"):
            print(json.dumps({"ok": False, "error": upd}, ensure_ascii=False))
            return 1

    now = int(time.time())
    cutoff = now - args.hours * 3600

    msgs = [m for u in upd.get("result", []) if (m := normalize_msg(u)) and m["date"] >= cutoff]
    msgs.sort(key=lambda x: x["date"])

    by_chat = defaultdict(list)
    for m in msgs:
        by_chat[m["chat_id"]].append(m)

    dms = []
    groups = []

    for chat_id, arr in by_chat.items():
        chat_type = arr[-1]["chat_type"]
        inbound = [m for m in arr if not m["from_is_bot"]]
        outbound = [m for m in arr if m["from_is_bot"]]
        last_inbound = inbound[-1] if inbound else None
        last_outbound = outbound[-1] if outbound else None

        if chat_type == "private" and last_inbound:
            needs_reply = (not last_outbound) or (last_outbound["date"] < last_inbound["date"])
            if needs_reply:
                dms.append({
                    "chat_id": chat_id,
                    "username": last_inbound.get("from_username"),
                    "last_inbound_text": last_inbound.get("text", "")[:180],
                    "last_inbound_ts": last_inbound["date"],
                })

        if chat_type in {"group", "supergroup"} and inbound:
            # Heuristic: groups with >=3 non-bot msgs in window and no bot reply after latest message.
            active = len(inbound) >= 3
            bot_lagging = (not last_outbound) or (last_outbound["date"] < inbound[-1]["date"])
            if active and bot_lagging:
                groups.append({
                    "chat_id": chat_id,
                    "title": arr[-1]["chat_title"],
                    "recent_nonbot_messages": len(inbound),
                    "last_message_preview": inbound[-1].get("text", "")[:180],
                    "last_message_ts": inbound[-1]["date"],
                })

    report = {
        "ok": True,
        "window_hours": args.hours,
        "messages_scanned": len(msgs),
        "unread_or_unresponded_dms": sorted(dms, key=lambda x: x["last_inbound_ts"], reverse=True),
        "candidate_groups_of_interest": sorted(groups, key=lambda x: x["last_message_ts"], reverse=True),
    }

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
