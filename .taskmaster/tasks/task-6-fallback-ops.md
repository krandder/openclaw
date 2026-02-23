# T6 Fallback Ops Flow (OpenClaw outage -> Telegram CLI recovery)

## Goal
If OpenClaw is degraded, Kas can still issue Telegram commands that execute local CLIs (Codex/Claude) to diagnose and recover service.

## Proposed flow
1. **Inbound**: Telegram bot receives `/ops <engine> <prompt>`.
2. **Ingress parser** (`scripts/telegram_ops_ingress.sh`): validates `/ops` shape, extracts engine/prompt, forwards to router.
3. **Bridge router** (`scripts/telegram_ops_router.sh`):
   - parse `<engine>` in `{codex,claude,gemini}`
   - dispatch to wrapper:
     - `scripts/codex_telegram_fallback.sh`
     - `scripts/claude_telegram_fallback.sh`
     - `gemini` direct wrapper (to add)
3. **Execution**:
   - run with broad local permissions already configured in wrappers
   - enforce command timeout (e.g., 120s)
4. **Outbound**:
   - post stdout/stderr summary back to same Telegram thread
5. **Recovery command set**:
   - `openclaw status`
   - `openclaw gateway status`
   - `openclaw gateway restart`

## Acceptance mapping for T6
- One Telegram command can trigger each fallback engine path.
- At least one command successfully reports OpenClaw health back to Telegram.
- Runbook documents failure handling (auth missing, timeout, non-zero exit).

## Current blockers inherited from T4/T5
- Codex: `OPENAI_API_KEY` not provisioned in `.env.codex`
- Claude: non-interactive `claude --print` hangs in current host invocation path (requires stable bridge invocation evidence)
