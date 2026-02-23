#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"

if [[ -f "$ROOT/.env" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.env"
fi

if [[ -f "$ROOT/.env.claude" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.env.claude"
fi

if [[ -z "${ANTHROPIC_API_KEY:-}" ]]; then
  echo "AUTH_MISSING: set ANTHROPIC_API_KEY (from shell env, $ROOT/.env, or $ROOT/.env.claude)" >&2
  exit 2
fi

if [[ $# -eq 0 ]]; then
  echo "Usage: $0 '<prompt>'" >&2
  exit 1
fi

PROMPT="$*"
CLAUDE_BIN="/home/ubuntu/.npm-global/bin/claude"
exec "$CLAUDE_BIN" --print --no-session-persistence --permission-mode bypassPermissions "$PROMPT"
