# Codex Telegram Fallback (T4)

## Purpose
Provide a direct Codex execution path from this host with broad local permissions (`--dangerously-bypass-approvals-and-sandbox`) for emergency Telegram-driven ops when OpenClaw routing is unavailable.

## Entry point
- Script: `scripts/codex_telegram_fallback.sh`
- Preferred auth source: Codex OAuth session (`codex login`)
- Secondary auth source: `OPENAI_API_KEY` from shell env or `.env.codex`

## Setup (OAuth-first)
1. Ensure Codex is logged in with OAuth:

```bash
codex login
codex login status
```

2. (Optional) Keep API key fallback available:

```bash
cp /home/ubuntu/.openclaw/workspace/.env.codex.example /home/ubuntu/.openclaw/workspace/.env.codex
chmod 600 /home/ubuntu/.openclaw/workspace/.env.codex
# edit .env.codex and set OPENAI_API_KEY if desired
```

3. Run the automated local preflight:

```bash
/home/ubuntu/.openclaw/workspace/scripts/codex_telegram_e2e_check.sh
```

If auth is configured and local Codex round-trip works, expected output includes:
`CHECK_PASS: local_roundtrip_ok`

4. (Optional direct test) Validate local execution manually:

```bash
/home/ubuntu/.openclaw/workspace/scripts/codex_telegram_fallback.sh 'Reply with exactly: CODEX_OK'
```

Expected output: `CODEX_OK`

## Telegram path validation target
Once auth is configured, run one command triggered from Telegram and verify:
- Telegram inbound command arrives to host bridge
- Bridge calls `codex_telegram_fallback.sh`
- Codex output is posted back to Telegram thread

Acceptance for T4 is met when both local and Telegram-triggered round trips succeed.
