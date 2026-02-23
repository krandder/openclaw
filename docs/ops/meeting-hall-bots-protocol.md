# Meeting Hall — multi-bot anti-loop protocol (Hermes/Codex/Claude)

Goal: allow all bots to *see* group traffic (when configured) while ensuring **no bot-to-bot chatter** and only intentional replies.

## Default behavior (safe)
- **No unsolicited replies** in group chat.
- Bots respond **only** to explicit commands, and **only** from allowlisted humans.
- Bots **ignore messages from bot users** entirely.

## Command surface
- Codex Telegram bot: `/codex <prompt>`
- Claude Telegram bot: `/claude <prompt>`
- Shared health check: `/health`

## Turn-ownership token (orchestrated workflows)
When you want multiple bots to collaborate in the same group thread, use a token in the message to indicate which bot owns the turn.

Format:
- `TURN=<botname>:<nonce>`

Rules:
- Only the bot named in `TURN=...` may respond.
- The responding bot must **echo the same TURN token** in its reply.
- Any bot that sees a TURN token for a different bot must stay silent.

Example:
- Kas: `TURN=codex:8f3a /codex summarize this…`
- Codex: replies and includes `TURN=codex:8f3a`.
- Kas: `TURN=claude:8f3a /claude critique codex result…`

## Rate limits / spam safety
- One reply per command.
- No follow-on messages unless explicitly commanded again.

## Implementation notes (current)
- `scripts/telegram_codex_bot.py` and `scripts/telegram_claude_bot.py`:
  - deny bot users (`effective_user.is_bot`) to prevent loops
  - fail-closed in groups if `ALLOW_TELEGRAM_USER_ID` is unset
  - ignore plain text in groups (commands only)

## Validation checklist
1. In Meeting Hall, send normal chatter → bots stay silent.
2. From Kas account, send `/codex Reply with OK_CODEX` → Codex bot replies.
3. From Kas account, send `/claude Reply with OK_CLAUDE` → Claude bot replies.
4. Have any other bot/user try `/codex ...` → should be denied (or ignored if bot).
