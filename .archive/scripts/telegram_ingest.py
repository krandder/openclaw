#!/usr/bin/env python3
"""Incrementally ingest Telegram updates into SQLite DB.

This is a v1 ingestion path intended to mirror the WhatsApp pipeline:
- contacts
- threads (chats)
- messages

Source of updates:
- Live polling via Telegram Bot API getUpdates (requires TG_BOT_TOKEN / TELEGRAM_BOT_TOKEN)
- Offline mode via --updates-file JSON (list of update objects)

State:
- data/telegram/ingest_state.json stores last_update_id to ensure idempotency.

Notes:
- Bot API only sees chats the bot is in and only receives messages per bot privacy settings.
- We store raw JSON for later reprocessing.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

try:
    from urllib.request import urlopen, Request
except ImportError:  # pragma: no cover
    urlopen = None  # type: ignore
    Request = None  # type: ignore


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class IngestConfig:
    token: Optional[str]
    db_path: Path
    state_path: Path
    api_base: str
    limit: int
    timeout: int
    allow_updates: Optional[str]


@dataclass
class IngestGuards:
    allow_chat_ids: Optional[Set[int]]
    allow_sender_ids: Optional[Set[int]]
    deny_bots: bool


def _parse_int_set(raw: Optional[str]) -> Optional[Set[int]]:
    if raw is None:
        return None
    raw = raw.strip()
    if raw == "":
        return None
    out: Set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        out.add(int(part))
    return out if out else None


def load_state(state_path: Path) -> Dict[str, Any]:
    if not state_path.exists():
        return {"last_update_id": None, "updated_at": None}
    return json.loads(state_path.read_text(encoding="utf-8"))


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = utc_now_iso()
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tg_api_get_updates(cfg: IngestConfig, offset: Optional[int]) -> List[Dict[str, Any]]:
    if not cfg.token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN (or TG_BOT_TOKEN) is required for live mode")

    params = {
        "timeout": str(cfg.timeout),
        "limit": str(cfg.limit),
    }
    if offset is not None:
        params["offset"] = str(offset)
    if cfg.allow_updates:
        params["allowed_updates"] = cfg.allow_updates

    # Build query string without extra deps.
    qs = "&".join([f"{k}={_urlencode(v)}" for k, v in params.items()])
    url = f"{cfg.api_base}/bot{cfg.token}/getUpdates?{qs}"

    req = Request(url, headers={"User-Agent": "openclaw-telegram-ingest/1"})
    with urlopen(req, timeout=cfg.timeout + 5) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    if not payload.get("ok"):
        raise RuntimeError(f"Telegram getUpdates not ok: {payload}")
    return payload.get("result") or []


def _urlencode(s: str) -> str:
    # minimal urlencode for query values
    out = []
    for ch in s:
        o = ord(ch)
        if (
            48 <= o <= 57
            or 65 <= o <= 90
            or 97 <= o <= 122
            or ch in "-_.~"
        ):
            out.append(ch)
        elif ch == " ":
            out.append("%20")
        else:
            out.append(f"%{o:02X}")
    return "".join(out)


def parse_message(update: Dict[str, Any]) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]]:
    """Return (chat, user, message) dicts (normalized) or None."""
    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return None

    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return None

    from_user = msg.get("from") or {}

    ts = msg.get("date")
    ts_iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat() if ts else utc_now_iso()

    text = msg.get("text")
    if text is None and msg.get("caption"):
        text = msg.get("caption")

    normalized_chat = {
        "tg_chat_id": int(chat_id),
        "chat_type": chat.get("type"),
        "title": chat.get("title"),
    }

    normalized_user = {
        "tg_user_id": from_user.get("id"),
        "username": from_user.get("username"),
        "first_name": from_user.get("first_name"),
        "last_name": from_user.get("last_name"),
        "display_name": _display_name(from_user),
        "is_bot": 1 if from_user.get("is_bot") else 0,
    }

    message_id = msg.get("message_id")
    if message_id is None:
        return None

    normalized_msg = {
        "tg_chat_id": int(chat_id),
        "tg_message_id": int(message_id),
        "sender_user_id": from_user.get("id"),
        "from_me": 0,  # for bot ingestion, 'from_me' would mean sent by the bot; we can set in a later pass
        "ts": ts_iso,
        "text": text,
        "raw_json": json.dumps(msg, ensure_ascii=False),
        "reply_to_message_id": (msg.get("reply_to_message") or {}).get("message_id"),
    }

    return normalized_chat, normalized_user, normalized_msg


def _display_name(u: Dict[str, Any]) -> Optional[str]:
    if not u:
        return None
    fn = u.get("first_name") or ""
    ln = u.get("last_name") or ""
    name = (fn + " " + ln).strip()
    if name:
        return name
    if u.get("username"):
        return u["username"]
    return None


def upsert_chat(con: sqlite3.Connection, chat: Dict[str, Any]) -> None:
    con.execute(
        """
        INSERT INTO threads(platform, tg_chat_id, chat_type, title, updated_at)
        VALUES('telegram', ?, ?, ?, datetime('now'))
        ON CONFLICT(platform, tg_chat_id) DO UPDATE SET
          chat_type=excluded.chat_type,
          title=excluded.title,
          updated_at=datetime('now');
        """,
        (chat["tg_chat_id"], chat.get("chat_type"), chat.get("title")),
    )


def upsert_user(con: sqlite3.Connection, user: Dict[str, Any]) -> None:
    if user.get("tg_user_id") is None:
        return
    con.execute(
        """
        INSERT INTO contacts(platform, tg_user_id, username, first_name, last_name, display_name, is_bot, updated_at)
        VALUES('telegram', ?, ?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(platform, tg_user_id) DO UPDATE SET
          username=excluded.username,
          first_name=excluded.first_name,
          last_name=excluded.last_name,
          display_name=excluded.display_name,
          is_bot=excluded.is_bot,
          updated_at=datetime('now');
        """,
        (
            user.get("tg_user_id"),
            user.get("username"),
            user.get("first_name"),
            user.get("last_name"),
            user.get("display_name"),
            int(user.get("is_bot") or 0),
        ),
    )


def insert_message(con: sqlite3.Connection, msg: Dict[str, Any]) -> bool:
    try:
        con.execute(
            """
            INSERT INTO messages(platform, tg_chat_id, tg_message_id, sender_user_id, from_me, ts, text, raw_json, reply_to_message_id)
            VALUES('telegram', ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                msg["tg_chat_id"],
                msg["tg_message_id"],
                msg.get("sender_user_id"),
                int(msg.get("from_me") or 0),
                msg["ts"],
                msg.get("text"),
                msg.get("raw_json"),
                msg.get("reply_to_message_id"),
            ),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def _accept_message(chat: Dict[str, Any], user: Dict[str, Any], guards: IngestGuards) -> Tuple[bool, Optional[str]]:
    chat_id = chat.get("tg_chat_id")
    sender_id = user.get("tg_user_id")

    if guards.allow_chat_ids is not None and int(chat_id) not in guards.allow_chat_ids:
        return False, "chat_not_allowlisted"

    if guards.allow_sender_ids is not None:
        if sender_id is None or int(sender_id) not in guards.allow_sender_ids:
            return False, "sender_not_allowlisted"

    if guards.deny_bots and int(user.get("is_bot") or 0) == 1:
        return False, "bot_sender_denied"

    return True, None


def ingest_updates(con: sqlite3.Connection, updates: Iterable[Dict[str, Any]], guards: IngestGuards) -> Dict[str, int]:
    counts = {
        "updates": 0,
        "messages_inserted": 0,
        "messages_seen": 0,
        "messages_duplicate": 0,
        "messages_dropped": 0,
        "drop_chat_not_allowlisted": 0,
        "drop_sender_not_allowlisted": 0,
        "drop_bot_sender_denied": 0,
    }
    for u in updates:
        counts["updates"] += 1
        parsed = parse_message(u)
        if not parsed:
            continue
        chat, user, msg = parsed
        counts["messages_seen"] += 1

        accepted, reason = _accept_message(chat, user, guards)
        if not accepted:
            counts["messages_dropped"] += 1
            if reason == "chat_not_allowlisted":
                counts["drop_chat_not_allowlisted"] += 1
            elif reason == "sender_not_allowlisted":
                counts["drop_sender_not_allowlisted"] += 1
            elif reason == "bot_sender_denied":
                counts["drop_bot_sender_denied"] += 1
            continue

        upsert_chat(con, chat)
        upsert_user(con, user)
        if insert_message(con, msg):
            counts["messages_inserted"] += 1
        else:
            counts["messages_duplicate"] += 1
    return counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("TELEGRAM_DB_PATH", "data/telegram/telegram.db"))
    ap.add_argument(
        "--state",
        default=os.environ.get("TELEGRAM_INGEST_STATE", "data/telegram/ingest_state.json"),
        help="Checkpoint state (last_update_id)",
    )
    ap.add_argument("--updates-file", help="Offline mode: JSON file with Telegram updates list")
    ap.add_argument("--once", action="store_true", help="Fetch one batch and exit (live mode)")
    ap.add_argument("--poll", action="store_true", help="Poll forever (live mode)")
    ap.add_argument("--limit", type=int, default=int(os.environ.get("TELEGRAM_UPDATES_LIMIT", "100")))
    ap.add_argument("--timeout", type=int, default=int(os.environ.get("TELEGRAM_UPDATES_TIMEOUT", "20")))
    ap.add_argument(
        "--api-base",
        default=os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org"),
    )
    ap.add_argument(
        "--allowed-updates",
        default=os.environ.get("TELEGRAM_ALLOWED_UPDATES", None),
        help="JSON array string, e.g. ['message','edited_message'] (optional)",
    )
    ap.add_argument(
        "--allow-chat-ids",
        default=os.environ.get("TELEGRAM_ALLOW_CHAT_IDS", ""),
        help="Comma-separated Telegram chat IDs to ingest (optional allowlist guard)",
    )
    ap.add_argument(
        "--allow-sender-ids",
        default=os.environ.get("TELEGRAM_ALLOW_SENDER_IDS", ""),
        help="Comma-separated Telegram sender user IDs to ingest (optional allowlist guard)",
    )
    ap.add_argument(
        "--deny-bots",
        action="store_true",
        default=(os.environ.get("TELEGRAM_DENY_BOT_SENDERS", "false").lower() in {"1", "true", "yes"}),
        help="Drop bot-authored messages at ingestion time",
    )
    args = ap.parse_args()

    token = os.environ.get("TG_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")

    cfg = IngestConfig(
        token=token,
        db_path=Path(args.db),
        state_path=Path(args.state),
        api_base=args.api_base.rstrip("/"),
        limit=args.limit,
        timeout=args.timeout,
        allow_updates=args.allowed_updates,
    )
    guards = IngestGuards(
        allow_chat_ids=_parse_int_set(args.allow_chat_ids),
        allow_sender_ids=_parse_int_set(args.allow_sender_ids),
        deny_bots=bool(args.deny_bots),
    )

    cfg.db_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.state_path.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(str(cfg.db_path))
    try:
        # Ensure schema exists (safe no-op if already initialized)
        con.execute("PRAGMA foreign_keys=ON")

        if args.updates_file:
            payload = json.loads(Path(args.updates_file).read_text(encoding="utf-8"))
            # Accept either:
            # - a raw JSON list of update objects
            # - a getUpdates-style wrapper object: {"ok": true, "result": [ ...updates... ]}
            if isinstance(payload, list):
                updates = payload
            elif isinstance(payload, dict) and isinstance(payload.get("result"), list):
                updates = payload.get("result") or []
            else:
                raise SystemExit("--updates-file must contain a JSON list or a {ok,result:[...]} wrapper")
            counts = ingest_updates(con, updates, guards)
            con.commit()
            print(json.dumps({"mode": "offline", "updates": len(updates), **counts}, indent=2))
            return 0

        if not (args.once or args.poll):
            raise SystemExit("Choose one: --once or --poll (or use --updates-file)")

        state = load_state(cfg.state_path)
        last_update_id = state.get("last_update_id")

        def do_one() -> Dict[str, Any]:
            nonlocal last_update_id
            offset = int(last_update_id) + 1 if last_update_id is not None else None
            updates = tg_api_get_updates(cfg, offset=offset)
            counts = ingest_updates(con, updates, guards)
            con.commit()
            if updates:
                last_update_id = max(int(u.get("update_id")) for u in updates if u.get("update_id") is not None)
                state["last_update_id"] = last_update_id
                save_state(cfg.state_path, state)
            return {"mode": "live", "last_update_id": last_update_id, **counts}

        if args.once:
            print(json.dumps(do_one(), indent=2))
            return 0

        while True:
            out = do_one()
            print(json.dumps(out))
            sys.stdout.flush()
            time.sleep(0.5)

    finally:
        con.close()


if __name__ == "__main__":
    raise SystemExit(main())
