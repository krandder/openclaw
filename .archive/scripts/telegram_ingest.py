#!/usr/bin/env python3
"""Incrementally ingest Telegram updates into SQLite DB.

This is a hardened v1 Telegram ingestion path with:
- auth guard + optional bot identity validation
- routing guards (chat allowlist, sender allowlist, chat type allowlist, bot sender guard)
- deterministic evidence capture for reproducible reruns
- low-noise polling diagnostics
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote

try:
    from urllib.request import Request, urlopen
except ImportError:  # pragma: no cover
    Request = None  # type: ignore
    urlopen = None  # type: ignore

TOKEN_PATTERN = re.compile(r"^\d+:[A-Za-z0-9_-]{30,}$")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class IngestConfig:
    token: Optional[str]
    bot_id: Optional[int]
    bot_username: Optional[str]
    db_path: Path
    state_path: Path
    api_base: str
    limit: int
    timeout: int
    allow_updates: Optional[str]
    poll_interval: float


@dataclass
class IngestGuards:
    allow_chat_ids: Optional[Set[int]]
    allow_sender_ids: Optional[Set[int]]
    deny_bots: bool
    allow_chat_types: Optional[Set[str]]
    allow_missing_sender: bool = True


def _to_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_int_set(raw: Optional[str]) -> Tuple[Optional[Set[int]], List[str]]:
    if raw is None:
        return None, []
    raw = raw.strip()
    if raw == "":
        return None, []
    out: Set[int] = set()
    bad: List[str] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        value = _to_int(part)
        if value is None:
            bad.append(part)
            continue
        out.add(value)
    return (out if out else None, bad)


def _parse_string_set(raw: Optional[str]) -> Optional[Set[str]]:
    if raw is None:
        return None
    raw = raw.strip()
    if raw == "":
        return None
    out: Set[str] = set()
    for part in raw.split(","):
        part = part.strip().lower()
        if part:
            out.add(part)
    return out or None


def load_state(state_path: Path) -> Dict[str, Any]:
    if not state_path.exists():
        return {"last_update_id": None, "updated_at": None}
    return json.loads(state_path.read_text(encoding="utf-8"))


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = utc_now_iso()
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tg_api_call(cfg: IngestConfig, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not cfg.token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN (or TG_BOT_TOKEN) is required for live mode")
    params = params or {}
    qs = "&".join(
        [
            f"{quote(str(k), safe='')}={quote(str(v), safe='')}"
            for k, v in params.items()
        ]
    )
    url = f"{cfg.api_base}/bot{cfg.token}/{method}"
    if qs:
        url = f"{url}?{qs}"
    req = Request(url, headers={"User-Agent": "openclaw-telegram-ingest/2"})
    try:
        with urlopen(req, timeout=cfg.timeout + 5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
        raise RuntimeError(f"Telegram API {method} request failed ({e.code}): {body}") from e
    except (URLError, TimeoutError) as e:
        raise RuntimeError(f"Telegram API {method} network failure: {e}") from e
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Telegram API {method} returned invalid JSON: {e}") from e

    if not isinstance(payload, dict) or not payload.get("ok"):
        raise RuntimeError(f"Telegram API {method} error: {payload}")
    return payload


def tg_api_get_bot(cfg: IngestConfig) -> Dict[str, Any]:
    payload = tg_api_call(cfg, "getMe")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise RuntimeError("Telegram getMe returned non-object result")
    if not result.get("is_bot"):
        raise RuntimeError("Telegram token does not identify a bot account")
    bot_id = _to_int(result.get("id"))
    if bot_id is None:
        raise RuntimeError("Telegram getMe missing id")
    return {
        "id": bot_id,
        "username": result.get("username"),
        "first_name": result.get("first_name"),
        "language_code": result.get("language_code"),
    }


def validate_token(raw: Optional[str]) -> None:
    if not raw:
        raise RuntimeError("TELEGRAM_BOT_TOKEN (or TG_BOT_TOKEN) is required for live mode")
    if not TOKEN_PATTERN.match(raw.strip()):
        raise RuntimeError("TELEGRAM_BOT_TOKEN format is invalid")


def tg_api_get_updates(cfg: IngestConfig, offset: Optional[int]) -> List[Dict[str, Any]]:
    params = {
        "timeout": str(cfg.timeout),
        "limit": str(cfg.limit),
    }
    if offset is not None:
        params["offset"] = str(offset)
    if cfg.allow_updates:
        params["allowed_updates"] = cfg.allow_updates
    payload = tg_api_call(cfg, "getUpdates", params)
    result = payload.get("result")
    if not isinstance(result, list):
        raise RuntimeError(f"Telegram getUpdates result malformed: {result}")
    return result


def _normalize_update_for_evidence(update: Dict[str, Any]) -> Dict[str, Any]:
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict):
        msg = {}
    chat = msg.get("chat") if isinstance(msg, dict) else None
    if not isinstance(chat, dict):
        chat = {}
    from_user = msg.get("from") if isinstance(msg, dict) else None
    if not isinstance(from_user, dict):
        from_user = {}
    return {
        "update_id": _to_int(update.get("update_id")),
        "message_id": _to_int(msg.get("message_id")),
        "chat_id": _to_int(chat.get("id")),
        "chat_type": chat.get("type"),
        "sender_id": _to_int(from_user.get("id")),
    }


def _fingerprint_updates(updates: Sequence[Dict[str, Any]]) -> str:
    compact = [_normalize_update_for_evidence(u) for u in updates]
    return hashlib.sha256(json.dumps(compact, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def parse_message(update: Dict[str, Any], bot_id: Optional[int]) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], int]]:
    """Return (chat, user, message, from_me) or None."""
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict):
        return None

    chat = msg.get("chat") or {}
    chat_id = _to_int(chat.get("id"))
    if chat_id is None:
        return None

    from_user = msg.get("from") or {}

    ts = msg.get("date")
    ts_iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat() if ts is not None else utc_now_iso()

    text = msg.get("text")
    if text is None and msg.get("caption"):
        text = msg.get("caption")

    normalized_chat = {
        "tg_chat_id": chat_id,
        "chat_type": chat.get("type"),
        "title": chat.get("title"),
    }

    sender_user_id = _to_int(from_user.get("id"))
    normalized_user = {
        "tg_user_id": sender_user_id,
        "username": from_user.get("username"),
        "first_name": from_user.get("first_name"),
        "last_name": from_user.get("last_name"),
        "display_name": _display_name(from_user),
        "is_bot": 1 if from_user.get("is_bot") else 0,
    }

    message_id = _to_int(msg.get("message_id"))
    if message_id is None:
        return None

    normalized_msg = {
        "tg_chat_id": chat_id,
        "tg_message_id": message_id,
        "sender_user_id": sender_user_id,
        "from_me": 1 if (bot_id is not None and sender_user_id == bot_id) else 0,
        "ts": ts_iso,
        "text": text,
        "raw_json": json.dumps(msg, ensure_ascii=False),
        "reply_to_message_id": _to_int((msg.get("reply_to_message") or {}).get("message_id")),
    }

    return normalized_chat, normalized_user, normalized_msg, normalized_msg["from_me"]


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

    if chat_id is None:
        return False, "missing_chat_id"
    if guards.allow_chat_ids is not None and int(chat_id) not in guards.allow_chat_ids:
        return False, "chat_not_allowlisted"

    chat_type = (chat.get("chat_type") or "").lower()
    if guards.allow_chat_types is not None and chat_type not in guards.allow_chat_types:
        return False, "chat_type_not_allowed"

    if guards.allow_sender_ids is not None:
        if sender_id is None or int(sender_id) not in guards.allow_sender_ids:
            return False, "sender_not_allowlisted"

    if not guards.allow_missing_sender and sender_id is None:
        return False, "missing_sender"

    if guards.deny_bots and int(user.get("is_bot") or 0) == 1:
        return False, "bot_sender_denied"

    return True, None


def ingest_updates(
    con: sqlite3.Connection,
    updates: Iterable[Dict[str, Any]],
    guards: IngestGuards,
    bot_id: Optional[int] = None,
) -> Tuple[Dict[str, int], List[Dict[str, Any]], List[str]]:
    counts = {
        "updates": 0,
        "messages_seen": 0,
        "messages_inserted": 0,
        "messages_duplicate": 0,
        "messages_dropped": 0,
        "messages_parse_failed": 0,
        "drop_chat_not_allowlisted": 0,
        "drop_chat_type_not_allowed": 0,
        "drop_sender_not_allowlisted": 0,
        "drop_missing_chat_id": 0,
        "drop_missing_sender": 0,
        "drop_bot_sender_denied": 0,
        "drop_unsupported": 0,
    }
    evidence: List[Dict[str, Any]] = []
    errors: List[str] = []

    for u in updates:
        counts["updates"] += 1
        update_id = _to_int(u.get("update_id"))
        parsed = parse_message(u, bot_id)
        if not parsed:
            counts["messages_parse_failed"] += 1
            counts["drop_unsupported"] += 1
            evidence.append(
                {
                    "update_id": update_id,
                    "action": "dropped",
                    "reason": "unsupported_update",
                }
            )
            continue

        chat, user, msg, from_me = parsed
        msg["from_me"] = from_me
        counts["messages_seen"] += 1

        accepted, reason = _accept_message(chat, user, guards)
        if not accepted:
            counts["messages_dropped"] += 1
            if reason == "chat_not_allowlisted":
                counts["drop_chat_not_allowlisted"] += 1
            elif reason == "chat_type_not_allowed":
                counts["drop_chat_type_not_allowed"] += 1
            elif reason == "sender_not_allowlisted":
                counts["drop_sender_not_allowlisted"] += 1
            elif reason == "missing_chat_id":
                counts["drop_missing_chat_id"] += 1
            elif reason == "missing_sender":
                counts["drop_missing_sender"] += 1
            elif reason == "bot_sender_denied":
                counts["drop_bot_sender_denied"] += 1

            evidence.append(
                {
                    "update_id": update_id,
                    "chat_id": chat.get("tg_chat_id"),
                    "sender_id": user.get("tg_user_id"),
                    "chat_type": chat.get("chat_type"),
                    "action": "dropped",
                    "reason": reason,
                }
            )
            continue

        upsert_chat(con, chat)
        upsert_user(con, user)
        try:
            if insert_message(con, msg):
                counts["messages_inserted"] += 1
                action = "inserted"
            else:
                counts["messages_duplicate"] += 1
                action = "duplicate"
            evidence.append(
                {
                    "update_id": update_id,
                    "chat_id": chat.get("tg_chat_id"),
                    "sender_id": user.get("tg_user_id"),
                    "message_id": msg.get("tg_message_id"),
                    "action": action,
                    "reason": None,
                }
            )
        except sqlite3.Error as e:
            counts["messages_dropped"] += 1
            errors.append(f"{type(e).__name__}: {e}")
            evidence.append(
                {
                    "update_id": update_id,
                    "chat_id": chat.get("tg_chat_id"),
                    "sender_id": user.get("tg_user_id"),
                    "action": "error",
                    "reason": "db_error",
                }
            )

    return counts, evidence, errors


def write_evidence(path: Path, payload: Dict[str, Any], evidence: Sequence[Dict[str, Any]], max_items: int = 500) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = dict(payload)
    out["evidence"] = list(evidence[:max_items])
    out["evidence_count"] = len(evidence)
    out["evidence_truncated"] = len(evidence) > max_items
    out["evidence_max_items"] = max_items
    path.write_text(json.dumps(out, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return str(path)


def _derive_evidence_path(cfg: IngestConfig, requested: Optional[str], updates: Sequence[Dict[str, Any]]) -> Optional[str]:
    if requested is not None:
        requested = requested.strip()
        if requested:
            return requested

    # Deterministic file naming based on update fingerprint.
    fingerprint = _fingerprint_updates(updates)
    filename = f"telegram-ingest-{fingerprint[:16]}.json"
    return str(cfg.state_path.parent / "evidence" / filename)


def main() -> int:
    try:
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
        ap.add_argument("--poll-interval", type=float, default=0.5, help="sleep seconds between poll cycles")
        ap.add_argument(
            "--poll-empty-log-interval",
            type=float,
            default=60.0,
            help="min seconds between empty-poll diagnostics",
        )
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
            "--allow-chat-types",
            default=os.environ.get("TELEGRAM_ALLOW_CHAT_TYPES", "group,supergroup"),
            help="Comma-separated allowed Telegram chat types (e.g. group,supergroup)",
        )
        ap.add_argument(
            "--allow-missing-sender",
            action="store_true",
            help="Drop messages missing sender metadata (default: keep when allow list is not configured)",
        )
        ap.add_argument(
            "--deny-bots",
            action="store_true",
            default=(os.environ.get("TELEGRAM_DENY_BOT_SENDERS", "false").lower() in {"1", "true", "yes"}),
            help="Drop bot-authored messages at ingestion time",
        )
        ap.add_argument(
            "--evidence-path",
            default=os.environ.get("TELEGRAM_INGEST_EVIDENCE_PATH", ""),
            help="Path to write deterministic evidence JSON (optional)",
        )
        ap.add_argument(
            "--evidence-max-items",
            type=int,
            default=int(os.environ.get("TELEGRAM_EVIDENCE_MAX_ITEMS", "500")),
            help="Max number of evidence rows persisted",
        )
        args = ap.parse_args()

        token = os.environ.get("TG_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN")
        bot_id = None
        bot_username: Optional[str] = None

        allow_chat_ids, invalid_chat_ids = _parse_int_set(args.allow_chat_ids)
        allow_sender_ids, invalid_sender_ids = _parse_int_set(args.allow_sender_ids)
        allow_chat_types = _parse_string_set(args.allow_chat_types)

        cfg = IngestConfig(
            token=token,
            bot_id=bot_id,
            bot_username=bot_username,
            db_path=Path(args.db),
            state_path=Path(args.state),
            api_base=args.api_base.rstrip("/"),
            limit=args.limit,
            timeout=args.timeout,
            allow_updates=args.allowed_updates,
            poll_interval=args.poll_interval,
        )
        guards = IngestGuards(
            allow_chat_ids=allow_chat_ids,
            allow_sender_ids=allow_sender_ids,
            deny_bots=bool(args.deny_bots),
            allow_chat_types=allow_chat_types,
            allow_missing_sender=bool(args.allow_missing_sender),
        )

        if invalid_chat_ids:
            print(f"WARN invalid --allow-chat-ids entries ignored: {','.join(invalid_chat_ids)}", file=sys.stderr)
        if invalid_sender_ids:
            print(f"WARN invalid --allow-sender-ids entries ignored: {','.join(invalid_sender_ids)}", file=sys.stderr)

        cfg.db_path.parent.mkdir(parents=True, exist_ok=True)
        cfg.state_path.parent.mkdir(parents=True, exist_ok=True)

        if cfg.allow_updates is not None:
            try:
                json.loads(cfg.allow_updates)
            except Exception:
                raise RuntimeError("TELEGRAM_ALLOWED_UPDATES must be valid JSON when provided")

        con = sqlite3.connect(str(cfg.db_path))
        try:
            con.execute("PRAGMA foreign_keys=ON")

            if args.updates_file:
                payload = json.loads(Path(args.updates_file).read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    updates = payload
                elif isinstance(payload, dict) and isinstance(payload.get("result"), list):
                    updates = payload.get("result") or []
                else:
                    raise RuntimeError("--updates-file must contain a JSON list or a {ok,result:[...]} wrapper")

                updates_seq = list(updates)
                run_id = _fingerprint_updates(updates_seq)
                counts, evidence, errors = ingest_updates(con, updates_seq, guards, bot_id)
                con.commit()

                out = {"mode": "offline", "run_id": run_id, "updates": len(updates_seq), **counts}
                if errors:
                    out["errors"] = errors[:20]

                evidence_path = args.evidence_path or _derive_evidence_path(cfg, None, updates_seq)
                if evidence_path:
                    out["evidence_path"] = write_evidence(Path(evidence_path), out, evidence, args.evidence_max_items)

                print(json.dumps(out, sort_keys=True, indent=2))
                return 0

            if not (args.once or args.poll):
                raise RuntimeError("Choose one: --once or --poll (or use --updates-file)")

            validate_token(cfg.token)
            bot = tg_api_get_bot(cfg)
            cfg.bot_id = bot["id"]
            cfg.bot_username = bot["username"]

            state = load_state(cfg.state_path)
            last_update_id = state.get("last_update_id")

            consecutive_failures = 0
            last_empty_log = 0.0

            def do_one() -> Dict[str, Any]:
                nonlocal last_update_id
                offset = int(last_update_id) + 1 if last_update_id is not None else None
                updates = tg_api_get_updates(cfg, offset=offset)
                updates_seq = list(updates)
                counts, evidence, errors = ingest_updates(con, updates_seq, guards, cfg.bot_id)
                con.commit()

                if updates_seq:
                    run_id = _fingerprint_updates(updates_seq)
                    update_ids = [_to_int(u.get("update_id")) for u in updates_seq]
                    update_ids = [v for v in update_ids if v is not None]
                    if update_ids:
                        last_update_id = max(update_ids)
                        state["last_update_id"] = last_update_id
                    save_state(cfg.state_path, state)
                else:
                    run_id = "no-updates"

                out = {
                    "mode": "live",
                    "run_id": run_id,
                    "updates": len(updates_seq),
                    "last_update_id": last_update_id,
                    **counts,
                }
                if errors:
                    out["errors"] = errors[:20]
                if cfg.bot_id is not None:
                    out["bot_id"] = cfg.bot_id

                if args.evidence_path:
                    epath = _derive_evidence_path(cfg, args.evidence_path, updates_seq)
                    out["evidence_path"] = write_evidence(Path(epath), out, evidence, args.evidence_max_items)
                return out

            if args.once:
                out = do_one()
                if args.evidence_path:
                    out["evidence_path"] = out.get("evidence_path")
                print(json.dumps(out, sort_keys=True, indent=2))
                return 0

            while True:
                try:
                    out = do_one()
                    consecutive_failures = 0
                    now = time.time()
                    if out["updates"] > 0:
                        print(json.dumps(out))
                        last_empty_log = now
                    elif args.poll_empty_log_interval <= 0:
                        print(json.dumps(out))
                    elif now - last_empty_log >= args.poll_empty_log_interval:
                        heartbeat = {
                            "mode": "live_poll_heartbeat",
                            "run_id": out["run_id"],
                            "updates": 0,
                            "messages_inserted": 0,
                            "messages_seen": 0,
                            "messages_duplicate": 0,
                            "messages_dropped": 0,
                        }
                        heartbeat["last_update_id"] = out.get("last_update_id")
                        heartbeat["consecutive_failures"] = consecutive_failures
                        heartbeat["utc"] = utc_now_iso()
                        print(json.dumps(heartbeat))
                        last_empty_log = now
                    sys.stdout.flush()
                except RuntimeError as exc:
                    consecutive_failures += 1
                    error_out = {
                        "mode": "live_poll_error",
                        "error": str(exc),
                        "consecutive_failures": consecutive_failures,
                        "utc": utc_now_iso(),
                    }
                    print(json.dumps(error_out), file=sys.stderr)
                    if consecutive_failures % 6 == 1:
                        time.sleep(min(args.poll_interval * consecutive_failures, 10.0))
                time.sleep(args.poll_interval)
        finally:
            con.close()
        return 0
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except SystemExit as exc:
        code = getattr(exc, "code", 0)
        if code in (None, 0, True, False):
            return 0
        try:
            return int(code)
        except Exception:
            return 1

if __name__ == "__main__":
    raise SystemExit(main())
