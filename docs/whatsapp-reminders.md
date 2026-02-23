# WhatsApp followups reminders (T17)

This system uses the WhatsApp pipeline (T11–T16) to detect pending followups (needs-reply) and then produces a Telegram digest.

## Generate digest locally

```bash
cd /home/ubuntu/.openclaw/workspace
python3 scripts/whatsapp_digest.py --max 10
```

## Scheduled digest via OpenClaw cron

A cron job can run an isolated agent turn which executes the digest script and posts the result back to Kas in Telegram.

Notes:
- Keep digests inside "quiet hours" (avoid overnight spam).
- If there are no open followups, the digest should say so.

### Current defaults
- Daily digest at **09:00 UTC**.

To change the cadence, update the cron job schedule.
