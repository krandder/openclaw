# Telegram quick actions menu (T139)

Goal: a single low-friction “menu” message in Telegram with **inline buttons** for common ops.

## What exists today

- Telegram supports inline buttons (see `channels.telegram.capabilities.inlineButtons=all` in `~/.openclaw/openclaw.json`).
- Telegram command list includes `menu`, `health`, `tasks`, `status`, `dashboard`, `restart` under `channels.telegram.customCommands`.

## Recommended `/menu` response

When Kas sends `/menu` (or `menu`) Hermes should respond with:

- A short header
- Inline buttons that send **slash-commands** as `callback_data`
  - OpenClaw routes `callback_data` back as a user message, so the normal slash-command handling flow can process it.

### Button layout (suggested)

Row 1:
- **Health** → `/health`
- **Status** → `/status`

Row 2:
- **Tasks** → `/tasks`
- **Dashboard** → `/dashboard`

Row 3 (danger zone):
- **Restart gateway** → `/restart`

## Safety notes

- Keep restart behind an explicit button press (no auto-restarts).
- If inline buttons ever become unavailable on a surface, fall back to a plain-text list of commands.

## Testing

1. In Telegram DM with Hermes, send `/menu`.
2. Verify Hermes replies with inline buttons.
3. Click each button and confirm the corresponding command is received (should behave the same as typing the slash command).
