# Telegram DB schema (SQLite)

DB: `data/telegram/telegram.db`

Goal: support Telegram inbox intelligence (DMs + groups) with the same primitives as the WhatsApp pipeline:
- normalized contacts/threads/messages
- followup state (needs reply)
- thread summaries + key facts

## Tables

### contacts
Represents a Telegram user.

Key columns:
- `tg_user_id` (unique per platform)
- `username`, `first_name`, `last_name`, `display_name`
- `is_bot`

### threads
Represents a Telegram chat (DM, group, channel).

Key columns:
- `tg_chat_id` (unique per platform)
- `chat_type` (private/group/supergroup/channel)
- `title`

### messages
Represents a Telegram message in a chat.

Uniqueness:
- `(platform, tg_chat_id, tg_message_id)`

Key columns:
- `sender_user_id`
- `from_me` (1 if authored by Kas)
- `ts` (ISO8601)
- `text`
- `raw_json` (optional serialized update payload)
- `reply_to_message_id`

### followups
Per-thread followup state.

Key columns:
- `needs_reply` (0/1)
- `reason`
- `last_inbound_ts`, `last_outbound_ts`

### thread_summaries
Per-thread rolling summary and extracted key facts.

Key columns:
- `summary`
- `key_facts_json`

## Init

```bash
python3 scripts/telegram_db_init.py
# or
TELEGRAM_DB_PATH=data/telegram/telegram.db python3 scripts/telegram_db_init.py
```
