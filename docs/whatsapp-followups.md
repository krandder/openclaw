# WhatsApp follow-up detection (T15)

Script: `scripts/whatsapp_followups.py`

Goal: maintain a `followups` table that tracks which threads currently **need a reply**.

## Heuristic (v1)

1) Find the last outgoing message per thread (`messages.direction='outgoing'`).

2) If there is any incoming message after that timestamp, the thread is a **candidate**.

3) Create **at most one open followup** per thread (states: `needs_reply` or `snoozed`).

4) Resolve followups automatically when Kas sends an outgoing message **after** the followup’s anchored message.

### DM vs group behavior

- **DMs** (non-group threads): default to `needs_reply` when there is new incoming after last outgoing.

- **Groups**: conservative by default.
  - Create followup if the thread is opted-in via tags (`followup|watch|vip|important`) **or** has `priority > 0`.
  - OR if the most recent incoming message appears to mention Kas (tokens: `kas`, `kelvin`, `@kas`, `@kelvin`).

### Exclusions

- `status@broadcast` is ignored (system/broadcast pseudo-thread).

## Usage

Apply detector:
```bash
./scripts/whatsapp_followups.py apply
```

List open followups:
```bash
./scripts/whatsapp_followups.py list --state needs_reply --limit 50
```

Resolve a followup manually:
```bash
./scripts/whatsapp_followups.py resolve --followup-id 123
```

## Tuning

You can add extra mention tokens / keywords:
```bash
./scripts/whatsapp_followups.py apply \
  --mention "@kelvinbot" \
  --keyword "urgente"
```

## Notes / next steps

- This is intentionally heuristic. We can later:
  - add per-thread config flags (always/never follow up)
  - add snoozing with `due_at`
  - add suggested-reply generation (T16/T17)
