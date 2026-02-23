---
name: menu
description: Reply with a Telegram quick-actions menu (inline buttons) for common ops.
user-invocable: true
---

# /menu — Telegram quick actions

When the user invokes `/menu`:

1) Reply **immediately** with a short header and an inline-button menu.
2) Buttons must send the corresponding slash-commands as `callback_data` so OpenClaw routes the click back as a normal user message.
3) Keep output deterministic and short. No extra commentary.

## Button layout

Row 1:
- **Health** → `/health`
- **Status** → `/status`

Row 2:
- **Tasks** → `/tasks`
- **Dashboard** → `/dashboard`

Row 3 (danger zone):
- **Restart gateway** → `/restart`

## Implementation requirement

Use the `message` tool to send the message **with inline buttons**.

- `action=send`
- `message`: a short header like `"Quick actions:"`
- `buttons`: an array of button rows. Each button sets `text` and `callback_data`.
- Set `replyTo` to the triggering message when available.

If inline buttons are not available on the current surface, fall back to plain text listing the commands.
