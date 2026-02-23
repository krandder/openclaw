#!/usr/bin/env bash
set -euo pipefail

OPENCLAW_USER="${OPENCLAW_USER:-ubuntu}"
OPENCLAW_HOME="${OPENCLAW_HOME:-/home/${OPENCLAW_USER}}"
WORKSPACE_DIR="${WORKSPACE_DIR:-${OPENCLAW_HOME}/.openclaw/workspace}"

ok() { printf 'OK   %s\n' "$*"; }
warn() { printf 'WARN %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; }

fail_count=0

check_cmd() {
  local cmd="$1"
  if command -v "$cmd" >/dev/null 2>&1; then
    ok "command present: $cmd"
  else
    fail "missing command: $cmd"
    fail_count=$((fail_count + 1))
  fi
}

check_path() {
  local p="$1"
  if [[ -e "$p" ]]; then
    ok "path exists: $p"
  else
    fail "missing path: $p"
    fail_count=$((fail_count + 1))
  fi
}

check_user() {
  if id -u "$OPENCLAW_USER" >/dev/null 2>&1; then
    ok "user exists: $OPENCLAW_USER"
  else
    fail "missing user: $OPENCLAW_USER"
    fail_count=$((fail_count + 1))
  fi
}

check_openclaw_gateway_status() {
  if ! command -v openclaw >/dev/null 2>&1; then
    return 0
  fi
  if sudo -iu "$OPENCLAW_USER" bash -lc 'openclaw gateway status >/dev/null 2>&1'; then
    ok "openclaw gateway status responds for $OPENCLAW_USER"
  else
    warn "openclaw gateway status non-zero (may be expected before login/config)"
  fi
}

main() {
  check_user
  check_cmd git
  check_cmd jq
  check_cmd python3
  check_cmd node
  check_cmd npm
  check_cmd openclaw

  check_path "$OPENCLAW_HOME/.openclaw"
  check_path "$WORKSPACE_DIR"
  check_path "$WORKSPACE_DIR/docs"
  check_path "$WORKSPACE_DIR/scripts"

  check_openclaw_gateway_status

  if [[ $fail_count -gt 0 ]]; then
    echo "\nValidation failed with $fail_count hard error(s)."
    exit 1
  fi

  echo "\nValidation passed (hard checks)."
}

main "$@"
