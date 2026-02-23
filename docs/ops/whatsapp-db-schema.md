# WhatsApp DB schema (T12)

Decision: **SQLite** stored locally under `data/whatsapp/whatsapp.db`.

Rationale:
- Local-first (no external service dependency) and fast enough for the expected volume.
- Easy backup/restore, simple to inspect.
- Uses Python stdlib `sqlite3` so we avoid adding Node native deps (npm is currently in a broken state on this host).

Initializer:
- `scripts/whatsapp_db_init.py`

Run:
```bash
./scripts/whatsapp_db_init.py
# or override location
WHATSAPP_DB_PATH=/path/to/whatsapp.db ./scripts/whatsapp_db_init.py
```

## Tables (v1)

- `schema_migrations`: minimal migration tracking
- `contacts`: participants / identities (jid-based)
- `threads`: chats (remoteJid)
- `messages`: normalized messages (dedupe by `message_id`)
- `followups`: needs-reply state + suggested replies
- `thread_summaries`: rolling per-thread summaries

## Indexes

- `messages(thread_id, ts)` and `messages(ts)`
- `followups(state, due_at)`
- `threads(last_message_at)`

## Next (T13)

Implement ingester:
- tail `data/whatsapp/inbox.jsonl`
- upsert threads/contacts
- insert messages (dedupe by `message_id`)
- update `threads.last_message_at`
