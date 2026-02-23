#!/usr/bin/env bash
set -euo pipefail

# Bootstrap a fresh Ubuntu host for OpenClaw task-worker usage.
# Idempotent-by-default: safe to re-run.

OPENCLAW_USER="${OPENCLAW_USER:-ubuntu}"
OPENCLAW_HOME="${OPENCLAW_HOME:-/home/${OPENCLAW_USER}}"
WORKSPACE_DIR="${WORKSPACE_DIR:-${OPENCLAW_HOME}/.openclaw/workspace}"
NODE_MAJOR="${NODE_MAJOR:-22}"
OPENCLAW_PKG="${OPENCLAW_PKG:-openclaw}"
ENABLE_TAILSCALE="${ENABLE_TAILSCALE:-0}"

log() { printf '[bootstrap] %s\n' "$*"; }

require_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    echo "Run as root (sudo)." >&2
    exit 1
  fi
}

ensure_user() {
  id -u "${OPENCLAW_USER}" >/dev/null 2>&1 || {
    log "Creating user ${OPENCLAW_USER}"
    useradd -m -s /bin/bash "${OPENCLAW_USER}"
  }
}

ensure_base_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y \
    ca-certificates curl wget gnupg lsb-release software-properties-common \
    git jq unzip build-essential python3 python3-pip python3-venv \
    tmux rsync
}

ensure_node() {
  if command -v node >/dev/null 2>&1; then
    local major
    major="$(node -v | sed -E 's/^v([0-9]+).*/\1/')"
    if [[ "${major}" == "${NODE_MAJOR}" ]]; then
      log "Node $(node -v) already present"
      return
    fi
  fi

  log "Installing Node.js ${NODE_MAJOR}.x"
  curl -fsSL "https://deb.nodesource.com/setup_${NODE_MAJOR}.x" | bash -
  apt-get install -y nodejs
}

ensure_openclaw() {
  if command -v openclaw >/dev/null 2>&1; then
    log "openclaw already installed: $(openclaw --version || true)"
  else
    log "Installing openclaw globally via npm"
    npm install -g "${OPENCLAW_PKG}"
  fi
}

ensure_workspace() {
  log "Ensuring workspace layout under ${WORKSPACE_DIR}"
  install -d -m 0755 -o "${OPENCLAW_USER}" -g "${OPENCLAW_USER}" "${WORKSPACE_DIR}"
  install -d -m 0755 -o "${OPENCLAW_USER}" -g "${OPENCLAW_USER}" "${WORKSPACE_DIR}/docs"
  install -d -m 0755 -o "${OPENCLAW_USER}" -g "${OPENCLAW_USER}" "${WORKSPACE_DIR}/scripts"
  install -d -m 0755 -o "${OPENCLAW_USER}" -g "${OPENCLAW_USER}" "${OPENCLAW_HOME}/.openclaw"
}

ensure_tailscale() {
  [[ "${ENABLE_TAILSCALE}" == "1" ]] || return 0
  if command -v tailscale >/dev/null 2>&1; then
    log "tailscale already installed"
    return 0
  fi
  log "Installing tailscale"
  curl -fsSL https://tailscale.com/install.sh | sh
}

ensure_permissions() {
  chown -R "${OPENCLAW_USER}:${OPENCLAW_USER}" "${OPENCLAW_HOME}/.openclaw"
}

print_next_steps() {
  cat <<EOF

Bootstrap complete.

Next manual steps (intentionally not automated):
1) As ${OPENCLAW_USER}, run: openclaw login
2) Configure ~/.openclaw/openclaw.json (tokens, channels, cron jobs)
3) Put secrets into EnvironmentFile(s), not unit files
4) Validate runtime:
   - openclaw status
   - openclaw gateway status
5) Optional tailscale auth: sudo tailscale up

EOF
}

main() {
  require_root
  ensure_user
  ensure_base_packages
  ensure_node
  ensure_openclaw
  ensure_workspace
  ensure_tailscale
  ensure_permissions
  print_next_steps
}

main "$@"
