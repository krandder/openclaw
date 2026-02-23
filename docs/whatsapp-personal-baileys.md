# WhatsApp Personal Inbox (Baileys) Runbook

This is an unofficial WhatsApp integration that can read inbound messages from a personal account.

## Security / risk

- Unofficial tooling (WhatsApp Web reverse-engineering). Account risk and security risk exist.
- Auth state under `data/whatsapp/auth` is sensitive. Treat as a secret.

## Setup

From `/home/ubuntu/.openclaw/workspace`:

1) Pair the account (preferred: pairing code)

```bash
node scripts/wa_personal.mjs pair --phone <E164>
```

The script prints a pairing code. On your phone:
- WhatsApp -> Settings -> Linked devices -> Link with phone number
- Enter the code

If pairing-code is not supported, the script falls back to QR displayed in terminal.

2) Start listener

```bash
node scripts/wa_personal.mjs listen
```

Inbound messages are appended to:
- `data/whatsapp/inbox.jsonl`

3) Inspect recent messages

```bash
node scripts/wa_personal.mjs tail --n 20
```

## Acceptance proof

- Listener is connected.
- Send a test message to the WhatsApp account from another phone.
- Confirm it appears in stdout and in `data/whatsapp/inbox.jsonl`.
