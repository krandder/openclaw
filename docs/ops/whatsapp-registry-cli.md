# WhatsApp registry CLI (T14)

This is the “CRM layer” for WhatsApp contacts and threads: you can tag, prioritize, and annotate people/groups so later tasks (T15–T19) can decide what needs a reply, what can be ignored, and what to remind you about.

DB: `data/whatsapp/whatsapp.db`

Tool: `scripts/whatsapp_registry.py` (Python stdlib only)

## Commands

### List threads (most relevant first)

```bash
./scripts/whatsapp_registry.py threads list --limit 20
```

Filter by tag substring:

```bash
./scripts/whatsapp_registry.py threads list --tag investor
```

Free-text search:

```bash
./scripts/whatsapp_registry.py threads list --q "dao"
```

### Set thread metadata (tags/priority/notes)

```bash
./scripts/whatsapp_registry.py threads set \
  --thread-id "12345-67890@g.us" \
  --title "Futarchy Ops" \
  --tags client,investor \
  --priority 5 \
  --notes "Respond fast; ops-critical" \
  --muted 0
```

To clear tags:

```bash
./scripts/whatsapp_registry.py threads set --thread-id "12345-67890@g.us" --tags ""
```

### List contacts

```bash
./scripts/whatsapp_registry.py contacts list --limit 20
```

Filter/search:

```bash
./scripts/whatsapp_registry.py contacts list --tag friend
./scripts/whatsapp_registry.py contacts list --q "+5511"
```

### Set contact metadata

```bash
./scripts/whatsapp_registry.py contacts set \
  --contact-id "5511999999999@s.whatsapp.net" \
  --display-name "Alice" \
  --phone-e164 +5511999999999 \
  --tags friend \
  --priority 3 \
  --notes "Met at XYZ" \
  --kind person
```

## Notes / design

- `tags` is stored as JSON text (array of strings). For now filtering uses substring match.
- This tool only edits registry fields; ingestion (T13) continues to upsert minimal contacts/threads automatically.
- Next: use tags/priority/muted to drive follow-up detection (T15) and reminders (T17).
