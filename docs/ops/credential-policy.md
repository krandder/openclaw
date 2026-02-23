# Credential Policy (T129)

Goal: reduce long-lived raw API key exposure by preferring interactive/OAuth-style auth where available, and by hardening local secret storage + permissions.

## Principles
1. **Prefer OAuth / login sessions** over API keys when possible.
2. **If a key is required**, keep it in a dedicated env file with strict permissions (600) and minimal scope.
3. **Avoid copying secrets into docs, logs, or shell history.**
4. **Rotate on suspicion** (or periodically) and invalidate old credentials.

## Codex (OpenAI)  OAuth-first
- Preferred: **Codex OAuth session** via:
  - `codex login`
  - `codex login status`
- Fallback only: `OPENAI_API_KEY` stored in `/.openclaw/workspace/.env.codex` (chmod 600)

Reference: `docs/codex-telegram-fallback.md`

## Claude (Anthropic)  key-based (current host setup)
- Current fallback script expects `ANTHROPIC_API_KEY` from shell env, `/.openclaw/workspace/.env`, or `/.openclaw/workspace/.env.claude`.
- Recommended: prefer **dedicated file** `/.openclaw/workspace/.env.claude` with chmod 600 over putting keys in generic `/.openclaw/workspace/.env`.

Reference: `docs/claude-telegram-fallback.md`

## Local secret file layout
Keep secrets only in these files (all **chmod 600**):
- `.env` (only if needed for shared local services; otherwise keep minimal)
- `.env.codex`
- `.env.claude`
- `.env.*bot`

Non-secret examples may remain world-readable:
- `.env.example`, `.env.codex.example`, `.env.*.example`

## Permission hardening checklist
Run:
```bash
cd /home/ubuntu/.openclaw/workspace
ls -la .env*
```
Expect any file containing real secrets to be `-rw-------`.

## Rotation playbook (operator)
- **Codex**:
  1. If using OAuth: `codex logout` then `codex login`.
  2. If using API key fallback: create a new key, update `.env.codex`, and revoke the old key.
- **Anthropic**:
  1. Create a new API key.
  2. Update `.env.claude` (or relevant bot env file).
  3. Revoke the old key.

## Audit notes (this host)
- `/.openclaw/workspace/.env` permission hardened to 600.
