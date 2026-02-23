#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"

if [[ $# -lt 1 ]]; then
  echo "USAGE: telegram_ops_ingress.sh '/ops <engine> <prompt>'" >&2
  exit 1
fi

RAW="$*"
RAW="${RAW#"${RAW%%[![:space:]]*}"}" # ltrim

if [[ ! "$RAW" =~ ^/ops([[:space:]]+|$) ]]; then
  echo "COMMAND_UNSUPPORTED: expected '/ops <engine> <prompt>'" >&2
  exit 1
fi

PAYLOAD="${RAW#/ops}"
PAYLOAD="${PAYLOAD#"${PAYLOAD%%[![:space:]]*}"}"

if [[ -z "$PAYLOAD" ]]; then
  echo "ENGINE_MISSING: usage '/ops <engine> <prompt>'" >&2
  exit 1
fi

ENGINE="${PAYLOAD%%[[:space:]]*}"
REST="${PAYLOAD#"$ENGINE"}"
REST="${REST#"${REST%%[![:space:]]*}"}"

if [[ "$ENGINE" != "health" && "$ENGINE" != "restart" && -z "$REST" ]]; then
  echo "PROMPT_MISSING: usage '/ops <engine> <prompt>'" >&2
  exit 1
fi

if [[ -n "$REST" ]]; then
  exec "$ROOT/scripts/telegram_ops_router.sh" "$ENGINE" "$REST"
else
  exec "$ROOT/scripts/telegram_ops_router.sh" "$ENGINE"
fi
