#!/usr/bin/env python3
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from telegram_ingest import _accept_message, _derive_evidence_path, _fingerprint_updates, _parse_int_set, _parse_string_set
from telegram_ingest import IngestConfig, IngestGuards


class TelegramIngestParsingTests(unittest.TestCase):
    def test_parse_int_set_with_invalid_entries(self):
        parsed, bad = _parse_int_set("1, -2, abc, 7")
        self.assertEqual(parsed, {1, -2, 7})
        self.assertEqual(bad, ["abc"])

    def test_parse_int_set_empty(self):
        self.assertEqual(_parse_int_set("  "), (None, []))

    def test_parse_string_set(self):
        self.assertEqual(_parse_string_set("group, SuperGroup ,, private"), {"group", "supergroup", "private"})

    def test_accept_message_guards(self):
        guards = IngestGuards(
            allow_chat_ids={-200},
            allow_sender_ids=None,
            deny_bots=True,
            allow_chat_types={"group", "supergroup"},
        )

        chat = {"tg_chat_id": -200, "chat_type": "group"}
        user = {"tg_user_id": 9, "is_bot": 0}
        allowed, reason = _accept_message(chat, user, guards)
        self.assertTrue(allowed)
        self.assertIsNone(reason)

        chat_private = {"tg_chat_id": -200, "chat_type": "private"}
        allowed, reason = _accept_message(chat_private, user, guards)
        self.assertFalse(allowed)
        self.assertEqual(reason, "chat_type_not_allowed")

        bot_user = {"tg_user_id": 9, "is_bot": 1}
        allowed, reason = _accept_message(chat, bot_user, guards)
        self.assertFalse(allowed)
        self.assertEqual(reason, "bot_sender_denied")

    def test_fingerprint_is_deterministic_for_same_input(self):
        updates1 = [
            {"update_id": 1, "message": {"message_id": 11, "chat": {"id": -200}, "from": {"id": 22}, "date": 1700000000}},
            {"update_id": 2, "message": {"message_id": 12, "chat": {"id": -300}, "from": {"id": 23}, "date": 1700000001}},
        ]
        updates2 = [
            {"update_id": 1, "message": {"message_id": 11, "chat": {"id": -200}, "from": {"id": 22}, "date": 1700000000}},
            {"update_id": 2, "message": {"message_id": 12, "chat": {"id": -300}, "from": {"id": 23}, "date": 1700000001}},
        ]
        self.assertEqual(_fingerprint_updates(updates1), _fingerprint_updates(updates2))


class TelegramIngestEvidenceTests(unittest.TestCase):
    def test_derives_deterministic_evidence_path(self):
        cfg = IngestConfig(
            token="123:abcdefghijklmnopqrstuvwx", 
            bot_id=None,
            bot_username=None,
            db_path=Path("/tmp/any.db"),
            state_path=Path(tempfile.gettempdir()) / "state.json",
            api_base="https://api.telegram.org",
            limit=100,
            timeout=20,
            allow_updates=None,
            poll_interval=0.5,
        )
        updates = [
            {"update_id": 11, "message": {"message_id": 1, "chat": {"id": -100}, "from": {"id": 5}, "date": 1700000000}},
        ]
        a = _derive_evidence_path(cfg, None, updates)
        b = _derive_evidence_path(cfg, None, updates)
        self.assertEqual(a, b)
        self.assertIn("telegram-ingest-", a)


if __name__ == "__main__":
    unittest.main()
