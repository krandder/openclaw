# WhatsApp — Ops & Observability (T19)

Goal: quick health checks for the WhatsApp personal listener + ingest/DB pipeline.

## Commands

### 1) High-level status summary

```bash
scripts/whatsapp_ops.py status
# add service excerpt
scripts/whatsapp_ops.py status --verbose
```

What it shows:
- systemd --user service state (`whatsapp-personal-listener.service`)
- freshness of `data/whatsapp/inbox.jsonl`
- last captured message metadata (best-effort)
- ingest checkpoint freshness (`data/whatsapp/ingest_state.json`)
- approximate backlog (bytes) when ingest state tracks byte offset
- DB counts (contacts/threads/messages) and open followups

### 2) Listener status excerpt

```bash
scripts/whatsapp_ops.py listener-status
```

## Common troubleshooting

### Listener not active

```bash
systemctl --user status whatsapp-personal-listener.service --no-pager
journalctl --user -u whatsapp-personal-listener.service -n 200 --no-pager
```

Common causes:
- pairing/auth state missing under `data/whatsapp/auth`
- env file missing/incorrect (see `.env.whatsapp` / `.env.whatsapp.example`)

### Inbox is stale but service is active

- Check logs for disconnect/reconnect loops:

```bash
journalctl --user -u whatsapp-personal-listener.service -n 200 --no-pager
```

- Verify the phone is online and WhatsApp session still linked.

### DB stats aren’t changing

- Verify ingester ran recently (check `data/whatsapp/ingest_state.json` mtime).
- Rerun ingest manually:

```bash
scripts/whatsapp_ingest.py --once
```

## Notes

- `estimated_backlog_bytes` is an approximation based on file size minus ingester byte offset.
- This ops script is intentionally read-only and stdlib-only for reliability.
