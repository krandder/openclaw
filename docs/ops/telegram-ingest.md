# Telegram ingest (v1)

Goal: ingest Telegram updates into a local SQLite DB so we can build CRM/followups/summaries/reminders similar to WhatsApp.

## Initialize DB

```bash
python3 scripts/telegram_db_init.py
# default DB: data/telegram/telegram.db
```

## Live ingest (Bot API polling)

Set a bot token (Bot Father):

```bash
export TELEGRAM_BOT_TOKEN="..."   # or TG_BOT_TOKEN
python3 scripts/telegram_ingest.py --once
```

By default, live runs perform a bot-auth check (`getMe`) and enforce simple
routing guards before write:

- `TELEGRAM_ALLOW_CHAT_TYPES` (default `group,supergroup`)
- `--allow-chat-ids` / `TELEGRAM_ALLOW_CHAT_IDS`
- `--allow-sender-ids` / `TELEGRAM_ALLOW_SENDER_IDS`
- `--deny-bots` / `TELEGRAM_DENY_BOT_SENDERS`.

Notes:
- Bot API only receives messages the bot can see (group privacy settings apply).
- `data/telegram/ingest_state.json` stores `last_update_id` so repeated runs are idempotent.

## Offline ingest (fixtures)

If you have a JSON file with either:
- a **JSON list** of update objects, or
- a **getUpdates-style wrapper** `{ "ok": true, "result": [ ... ] }`

```bash
python3 scripts/telegram_ingest.py --updates-file path/to/updates.json
```

### Deterministic evidence capture (offline and live)

Enable via either:

- `--evidence-path <path>`
- `TELEGRAM_INGEST_EVIDENCE_PATH=<path>`

If no explicit path is provided and evidence is enabled, the script writes to a
derived deterministic path based on a fingerprint of the update input.

## Environment variables

- `TELEGRAM_DB_PATH` (default `data/telegram/telegram.db`)
- `TELEGRAM_INGEST_STATE` (default `data/telegram/ingest_state.json`)
- `TELEGRAM_BOT_TOKEN` or `TG_BOT_TOKEN`
- `TELEGRAM_API_BASE` (default `https://api.telegram.org`)
- `TELEGRAM_UPDATES_LIMIT` (default 100)
- `TELEGRAM_UPDATES_TIMEOUT` (default 20)
- `TELEGRAM_ALLOWED_UPDATES` (optional; JSON string, e.g. `['message','edited_message']`)
- `TELEGRAM_ALLOW_CHAT_IDS`
- `TELEGRAM_ALLOW_SENDER_IDS`
- `TELEGRAM_ALLOW_CHAT_TYPES`
- `TELEGRAM_DENY_BOT_SENDERS`
- `TELEGRAM_EVIDENCE_MAX_ITEMS` (default 500)
- `TELEGRAM_INGEST_EVIDENCE_PATH`
