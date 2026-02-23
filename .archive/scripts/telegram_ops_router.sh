#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"
TIMEOUT_SECONDS="${OPS_TIMEOUT_SECONDS:-120}"

usage() {
  cat <<'USAGE' >&2
Usage:
  telegram_ops_router.sh <engine> <prompt...>

Engines:
  codex   -> scripts/codex_telegram_fallback.sh
  claude  -> scripts/claude_telegram_fallback.sh
  gemini  -> gemini -p
  health  -> openclaw status + openclaw gateway status
  restart -> preflight-gated gateway restart + status checks
USAGE
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

ENGINE="$1"
shift || true

run_with_timeout() {
  timeout --signal=TERM --kill-after=5s "${TIMEOUT_SECONDS}s" "$@"
}

case "$ENGINE" in
  codex)
    if [[ $# -eq 0 ]]; then
      echo "PROMPT_MISSING: provide prompt after engine 'codex'" >&2
      exit 1
    fi
    run_with_timeout "$ROOT/scripts/codex_telegram_fallback.sh" "$*"
    ;;
  claude)
    if [[ $# -eq 0 ]]; then
      echo "PROMPT_MISSING: provide prompt after engine 'claude'" >&2
      exit 1
    fi
    run_with_timeout "$ROOT/scripts/claude_telegram_fallback.sh" "$*"
    ;;
  gemini)
    if [[ $# -eq 0 ]]; then
      echo "PROMPT_MISSING: provide prompt after engine 'gemini'" >&2
      exit 1
    fi
    run_with_timeout gemini -p "$*"
    ;;
  health)
    run_with_timeout openclaw status
    echo "-----"
    run_with_timeout openclaw gateway status
    ;;
  restart)
    run_with_timeout "$ROOT/scripts/ops_gateway_restart_safe.sh"
    ;;
  *)
    echo "ENGINE_UNSUPPORTED: '$ENGINE' (expected: codex|claude|gemini|health|restart)" >&2
    usage
    exit 1
    ;;
esac
