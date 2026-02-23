# WhatsApp privacy & retention controls (T18)

This WhatsApp pipeline stores message metadata and (optionally) message text in a local SQLite DB: `data/whatsapp/whatsapp.db`.

T18 adds controls to:
- Reduce stored content when desired (redaction)
- Purge old records (retention)
- Explicitly deny storage for certain threads

## Tooling

Script: `scripts/whatsapp_privacy.py`

### Initialize config

```bash
./scripts/whatsapp_privacy.py init-config
# writes: data/whatsapp/privacy.json
```

### Dry-run apply

```bash
./scripts/whatsapp_privacy.py apply --dry-run
```

### Apply (mutating)

```bash
./scripts/whatsapp_privacy.py apply
```

## Config file

Default path: `data/whatsapp/privacy.json`

```json
{
  "retention": {
    "purge_messages_older_than_days": 90,
    "purge_summaries_older_than_days": 365,
    "purge_done_followups_older_than_days": 30
  },
  "deny": {
    "threads": ["<thread_id>"]
  },
  "allow": {
    "threads": []
  },
  "redaction": {
    "threads": ["<thread_id>"],
    "reason": "policy",
    "patterns": ["\\bcpf\\b", "\\bseed phrase\\b"]
  }
}
```

### Semantics

- `deny.threads`: strongest rule. When present, we remove `messages.text` for that thread and mark messages as redacted.
- `redaction.threads`: remove `messages.text` for specific threads (e.g., sensitive groups).
- `redaction.patterns`: best-effort regex patterns; any message whose text matches a pattern is redacted.
- Retention values delete old rows based on timestamp columns.

## DB fields used

`messages` table:
- `text` may be set to `NULL` when redacted
- `redacted` (0/1)
- `redaction_reason` (string)

These columns are added by migration `002_privacy` in `scripts/whatsapp_db_init.py`.

## Next steps

- Add allow/deny for *ingestion-time* (prevent storing text at all, not only redact after the fact).
- Add per-thread retention policies (different windows for DMs vs groups).
- Ensure digests (`scripts/whatsapp_digest.py`) respect redaction and never leak denied content.
