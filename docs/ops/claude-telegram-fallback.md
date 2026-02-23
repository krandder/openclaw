# Claude Telegram Fallback (T5)

## Purpose
Provide a direct Claude execution path from this host with broad local permissions (`--dangerously-skip-permissions`) for emergency Telegram-driven ops when OpenClaw routing is unavailable.

## Entry point
- Script: `scripts/claude_telegram_fallback.sh`
- Auth source: `ANTHROPIC_API_KEY` from shell env, `.env`, or `.env.claude`

## Setup
1. Ensure `ANTHROPIC_API_KEY` is set (already supported via `/home/ubuntu/.openclaw/workspace/.env`).
2. Run a local smoke test:

```bash
/home/ubuntu/.openclaw/workspace/scripts/claude_telegram_fallback.sh 'Reply with exactly: CLAUDE_OK'
```

Expected output: `CLAUDE_OK`

## Telegram path validation target
Run one command triggered from Telegram and verify:
- Telegram inbound command arrives to host bridge
- Bridge calls `claude_telegram_fallback.sh`
- Claude output is posted back to Telegram thread

Acceptance for T5 is met when both local and Telegram-triggered round trips succeed.
