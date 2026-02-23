#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"
PREFLIGHT="$ROOT/scripts/ops_contract_preflight.py"

if [[ ! -x "$PREFLIGHT" ]]; then
  echo "ERROR missing preflight script: $PREFLIGHT" >&2
  exit 2
fi

preflight_out="$(python3 "$PREFLIGHT" --quiet 2>&1 || true)"
if [[ "$preflight_out" != "NO_REPLY" ]]; then
  echo "PRECHECK_FAIL"
  printf '%s\n' "$preflight_out"
  exit 2
fi

echo "PRECHECK_OK"
openclaw gateway restart
openclaw status
echo "-----"
openclaw gateway status
