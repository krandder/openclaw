# T753 — Standalone Telegram fallback bots (Claude + Codex)

## Scope
Design a reliable fallback path using:
- `@kasclaudebot` (Claude)
- `@kascodexbot` (Codex)

Constraints:
- Must work **without** OpenClaw gateway routing.
- Must let Kas recover/debug host from phone.
- Must run direct Claude/Codex CLI tasks when needed.

---

## Current state (observed)
- Repo already has user units:
  - `infra/host/systemd/claude-telegram-bot.service`
  - `infra/host/systemd/codex-telegram-bot.service`
- Units point to:
  - `scripts/telegram_claude_bot.py`
  - `scripts/telegram_codex_bot.py`
- Those scripts are currently not present in this repo snapshot (likely local/untracked previously).
- Reliability docs show these fallback bot services were stopped before due Telegram polling conflicts (`409`) when multiple consumers touched the same bot token.

---

## Decision 1) Framework

**Decision: Python long-polling bots (`python-telegram-bot`), one process per bot, systemd user services.**

Why:
- Works even when gateway is down (no dependency on OpenClaw runtime).
- Long polling is simplest operationally on one host.
- Existing systemd units already match this model.
- Easy subprocess integration for host commands and CLI bridges.

Implementation pattern:
- Keep two entrypoints:
  - `scripts/telegram_claude_bot.py`
  - `scripts/telegram_codex_bot.py`
- Shared module for auth/guardrails:
  - `scripts/telegram_fallback_common.py`
- No webhooks (avoid ingress and cert complexity for fallback use-case).

---

## Decision 2) Commands/capabilities

### Common (both bots)
- `/start` → capabilities + security notice
- `/help` → command list
- `/health` → bot alive, host uptime, load avg, disk
- `/gateway_status` → `openclaw status` + `systemctl --user is-active openclaw-gateway`
- `/gateway_restart` → `openclaw gateway restart` (or `systemctl --user restart openclaw-gateway.service` fallback)
- `/service_status <unit>` → status of allowlisted units
- `/logs <unit> [lines]` → `journalctl --user -u <unit> -n <lines> --no-pager`
- `/tail_gateway [lines]` → tail gateway logs quickly
- `/cancel` → cancel running job for current chat/session

### Claude bot specific
- `/claude <prompt>` → run Claude fallback command wrapper
- `/claude_code <task>` → run `claude` CLI task mode (timeout + output truncation)

### Codex bot specific
- `/codex <prompt>` → run Codex fallback command wrapper
- `/codex_code <task>` → run `codex` CLI task mode (timeout + output truncation)

### Explicitly excluded by default
- Arbitrary shell execution (`/sh`) disabled by default.
- If ever enabled, allow only private chat + explicit env flag + command allowlist.

---

## Decision 3) Security model

**Decision: fail-closed, Kelvin-only allowlist, private-chat-first.**

Controls:
1. **Allowlist by Telegram user ID** (`ALLOWED_USER_IDS=1129753305` etc).
2. **Chat policy**:
   - Full command set in private DM only.
   - Group `-5270769777`: read-only status commands by default (`/health`, `/gateway_status`), mutating commands ignored.
3. **No bot-to-bot responses** (`effective_user.is_bot` ignored).
4. **Command allowlist** for system operations (no free-form shell by default).
5. **Rate limiting + single-flight lock** per bot instance.
6. **Timeouts** on all subprocess calls (e.g., 10s status, 120s model commands).
7. **Output redaction/truncation**:
   - Never echo env vars/tokens.
   - Cap output length (e.g., 3–6 KB) with "truncated" marker.
8. **Audit logging** to local file (`logs/fallback-bot-*.jsonl`) with actor, command, exit code.
9. **Token hygiene**:
   - Keep tokens in `~/.config/openclaw/*-telegram.env` (chmod 600).
   - Rotate tokens if exposed in logs/terminal history.

---

## Decision 4) Shared service vs independent

**Decision: independent services, shared helper library.**

- Keep two systemd units and two bot tokens.
- Each bot process runs separately for fault isolation.
- Share common auth + subprocess guard code to avoid drift.

Why not one combined multi-token process?
- Higher blast radius on crash.
- Harder operational isolation when one model path fails.
- Separate identities are intentional and useful for fallback drills.

---

## Proposed service/env contract

### `~/.config/openclaw/claude-telegram.env`
- `TELEGRAM_BOT_TOKEN=...`
- `ALLOWED_USER_IDS=1129753305`
- `ALLOWED_GROUP_IDS=-5270769777`
- `BOT_MODE=claude`
- `CLAUDE_BIN=claude`
- `DEFAULT_TIMEOUT_SEC=120`

### `~/.config/openclaw/codex-telegram.env`
- `TELEGRAM_BOT_TOKEN=...`
- `ALLOWED_USER_IDS=1129753305`
- `ALLOWED_GROUP_IDS=-5270769777`
- `BOT_MODE=codex`
- `CODEX_BIN=codex`
- `DEFAULT_TIMEOUT_SEC=120`

---

## Operational safeguards

- Start fallback bots only when needed, or keep running if token ownership is exclusive.
- Never run two pollers for the same bot token.
- Add startup check: `getMe` + lockfile to prevent accidental duplicate instance.
- Prefer explicit restart command path:
  1. `/gateway_status`
  2. `/gateway_restart`
  3. `/tail_gateway 120`

---

## Rollout plan (implementation-ready)

1. Recreate tracked scripts:
   - `telegram_fallback_common.py`
   - `telegram_claude_bot.py`
   - `telegram_codex_bot.py`
2. Add minimal command handlers from command set above.
3. Add JSONL audit log writing.
4. Update docs with exact commands + examples.
5. Dry run locally with fake token env (unit tests for parser/auth).
6. Live validation:
   - DM `/health`
   - DM `/gateway_status`
   - DM `/gateway_restart`
   - DM `/codex` and `/claude` smoke prompts
   - Group command policy checks in `-5270769777`

---

## Acceptance criteria

- From Kas phone (DM), both bots execute status/restart/debug commands successfully.
- At least one direct Claude CLI and one direct Codex CLI command succeeds via Telegram.
- Group policy enforced (mutating commands blocked in group).
- No bot loops and no duplicate polling conflicts.
- Secrets remain out of responses/logs; token files are mode 600.

---

## Notes / risks

- Previous 409 polling conflicts indicate strict single-consumer discipline is mandatory.
- If these bot tokens were ever printed to logs/terminal, rotate before production enablement.
- Fallback bots should stay intentionally narrow; do not turn into general remote shell without additional hardening (challenge/response, approvals, and strict allowlist).
