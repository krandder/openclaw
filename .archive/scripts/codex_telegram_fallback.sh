#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"

# Optional local secrets file for Codex auth only (API key fallback).
if [[ -f "$ROOT/.env.codex" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.env.codex"
fi

if [[ $# -eq 0 ]]; then
  echo "Usage: $0 '<prompt>'" >&2
  exit 1
fi

PROMPT="$*"
ERR_LOG="/tmp/codex_fallback_err.log"

# Preferred auth path: existing Codex OAuth session.
# Secondary auth path: OPENAI_API_KEY (from env or .env.codex).
CODEX_BIN="/home/ubuntu/.npm-global/bin/codex"

if "$CODEX_BIN" exec --dangerously-bypass-approvals-and-sandbox "$PROMPT" 2>"$ERR_LOG"; then
  exit 0
fi

if grep -qiE '401|unauthorized|missing bearer|authentication' "$ERR_LOG"; then
  echo "AUTH_MISSING: Codex not authenticated. Use one of:" >&2
  echo "  1) OAuth (preferred): /home/ubuntu/.npm-global/bin/codex login" >&2
  echo "  2) API key fallback: set OPENAI_API_KEY in $ROOT/.env.codex" >&2
else
  tail -n 5 "$ERR_LOG" >&2 || true
fi

exit 2
