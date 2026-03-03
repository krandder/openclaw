#!/usr/bin/env bash
set -euo pipefail

required=(
  TELEGRAM_BOT_TOKEN
  OPENCLAW_GATEWAY_TOKEN
  VOYAGE_API_KEY
  CEREBRAS_API_KEY
)

missing=()
for key in "${required[@]}"; do
  if [[ -z "${!key:-}" ]]; then
    missing+=("$key")
  fi
done

if (( ${#missing[@]} > 0 )); then
  echo "MISSING_ENV ${missing[*]}"
  exit 1
fi

echo "OK_REQUIRED_ENV"
