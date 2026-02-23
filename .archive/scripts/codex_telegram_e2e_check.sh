#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"
FALLBACK_SCRIPT="$ROOT/scripts/codex_telegram_fallback.sh"

if [[ ! -x "$FALLBACK_SCRIPT" ]]; then
  echo "CHECK_FAIL: fallback_script_missing_or_not_executable"
  exit 1
fi

# Optional API-key fallback credentials file.
if [[ -f "$ROOT/.env.codex" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT/.env.codex"
fi

# First check whether OAuth is already active.
LOGIN_STATUS="$(codex login status 2>&1 || true)"
if ! grep -qi 'logged in\|authenticated\|oauth' <<<"$LOGIN_STATUS"; then
  if [[ -z "${OPENAI_API_KEY:-}" ]]; then
    echo "CHECK_BLOCKED: codex_auth_missing"
    echo "DETAIL: run 'codex login' (preferred) or set OPENAI_API_KEY in .env.codex"
    exit 2
  fi
fi

LOCAL_OUT="$($FALLBACK_SCRIPT 'Reply with exactly: CODEX_OK' 2>/tmp/codex_local_err.log || true)"
if [[ "$LOCAL_OUT" != "CODEX_OK" ]]; then
  echo "CHECK_FAIL: local_roundtrip_failed"
  if [[ -s /tmp/codex_local_err.log ]]; then
    echo "DETAIL: $(tail -n 1 /tmp/codex_local_err.log)"
  fi
  exit 3
fi

echo "CHECK_PASS: local_roundtrip_ok"
echo "NEXT: validate telegram-triggered bridge roundtrip manually and capture evidence"
