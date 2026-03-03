#!/usr/bin/env bash
# bootstrap.sh — Idempotent colony provisioning
#
# QUICK START (new machine):
#
#   1. Install AWS CLI and configure:
#        sudo apt-get update && sudo apt-get install -y awscli
#        aws configure   # paste Access Key ID + Secret from KelvinAdmin
#
#   2. Clone the repo:
#        GH_TOKEN=$(aws ssm get-parameter --region us-east-1 \
#          --name /colony/github-token --with-decryption \
#          --query Parameter.Value --output text)
#        git clone https://${GH_TOKEN}@github.com/krandder/colony.git \
#          ~/.openclaw/workspace
#        cd ~/.openclaw/workspace
#        git remote set-url origin https://github.com/krandder/colony.git
#
#   3. Run bootstrap with SSM (pulls git-crypt key + tunnel token):
#        sudo bash infra/host/bootstrap.sh --ssm
#
#   4. Manual steps (printed at end):
#        - sudo tailscale up --auth-key=tskey-...
#        - Syncthing pairing
#        - SSH authorized_keys
#        - DNS records (if migrating)
#        - Start services
#
#   5. Validate:
#        bash infra/host/validate-colony.sh
#
# SSM parameters (us-east-1, AWS account 613543813123):
#   /colony/git-crypt-key           — repo secret decryption key (base64)
#   /colony/cloudflare-tunnel-token — Cloudflare tunnel for ops.futarchy.ai
#   /colony/github-token            — GitHub PAT for cloning private repo
#   /colony/ssh-deploy-key          — SSH deploy key for GitHub
#
# Flags:
#   --ssm                Pull secrets from AWS SSM Parameter Store
#   --ssm-region REGION  SSM region (default: us-east-1)
#   --git-crypt-key PATH Use a local key file instead of SSM
#
# Each phase is idempotent — safe to re-run after partial failures.

set -euo pipefail

# ---------------------------------------------------------------------------
# Colors / helpers
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'
BOLD='\033[1m'

ok()    { echo -e "  ${GREEN}[OK]${NC}   $1"; }
warn()  { echo -e "  ${YELLOW}[WARN]${NC} $1"; }
fail()  { echo -e "  ${RED}[FAIL]${NC} $1"; }
phase() { echo -e "\n${CYAN}${BOLD}=== Phase $1: $2 ===${NC}"; }

# ---------------------------------------------------------------------------
# Parse args
# ---------------------------------------------------------------------------
GIT_CRYPT_KEY=""
SSM_REGION="us-east-1"
USE_SSM=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --git-crypt-key)
            GIT_CRYPT_KEY="$2"
            shift 2
            ;;
        --ssm)
            USE_SSM=true
            shift
            ;;
        --ssm-region)
            SSM_REGION="$2"
            shift 2
            ;;
        *)
            echo "Usage: sudo bash bootstrap.sh [--git-crypt-key /path/to/key] [--ssm] [--ssm-region us-east-1]"
            exit 1
            ;;
    esac
done

# ---------------------------------------------------------------------------
# SSM helper — pulls a SecureString parameter
# ---------------------------------------------------------------------------
ssm_get() {
    local name="$1"
    aws ssm get-parameter \
        --region "${SSM_REGION}" \
        --name "${name}" \
        --with-decryption \
        --query 'Parameter.Value' \
        --output text 2>/dev/null
}

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
WORKSPACE="/home/ubuntu/.openclaw/workspace"
OPENCLAW_HOME="/home/ubuntu/.openclaw"
RUN_USER="ubuntu"
RUN_HOME="/home/ubuntu"

if [ "$(id -u)" -ne 0 ]; then
    fail "This script must be run as root (sudo)"
    exit 1
fi

if [ ! -d "${WORKSPACE}/.git" ]; then
    fail "Repo not found at ${WORKSPACE}"
    exit 1
fi

echo -e "${BOLD}Colony Bootstrap${NC}"
echo "Workspace: ${WORKSPACE}"
echo "User:      ${RUN_USER}"
echo ""

# ---------------------------------------------------------------------------
# Phase 1: APT repositories
# ---------------------------------------------------------------------------
phase 1 "APT repositories"

# NodeSource v22
if [ ! -f /etc/apt/sources.list.d/nodesource.list ] && [ ! -f /etc/apt/keyrings/nodesource.gpg ]; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null 2>&1
    ok "NodeSource v22 repo added"
else
    ok "NodeSource repo already present"
fi

# Caddy
if [ ! -f /etc/apt/sources.list.d/caddy-fury.list ] && [ ! -f /usr/share/keyrings/caddy-stable-archive-keyring.gpg ]; then
    apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl >/dev/null 2>&1
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg 2>/dev/null
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-fury.list >/dev/null
    ok "Caddy repo added"
else
    ok "Caddy repo already present"
fi

# Tailscale
if [ ! -f /etc/apt/sources.list.d/tailscale.list ]; then
    curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/noble.noarmor.gpg | tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null
    curl -fsSL https://pkgs.tailscale.com/stable/ubuntu/noble.tailscale-keyring.list | tee /etc/apt/sources.list.d/tailscale.list >/dev/null
    ok "Tailscale repo added"
else
    ok "Tailscale repo already present"
fi

apt-get update -qq >/dev/null 2>&1
ok "APT cache updated"

# ---------------------------------------------------------------------------
# Phase 2: System packages
# ---------------------------------------------------------------------------
phase 2 "System packages"

PACKAGES=(
    nodejs
    python3 python3-venv python3-pip python3-dev
    git git-crypt
    caddy
    tailscale
    acl
    jq curl sqlite3 build-essential tmux
)

for pkg in "${PACKAGES[@]}"; do
    if dpkg -s "$pkg" &>/dev/null; then
        ok "$pkg already installed"
    else
        apt-get install -y "$pkg" >/dev/null 2>&1
        ok "$pkg installed"
    fi
done

# Cloudflared (standalone binary, not in APT)
if ! command -v cloudflared &>/dev/null; then
    curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb -o /tmp/cloudflared.deb
    dpkg -i /tmp/cloudflared.deb >/dev/null 2>&1
    rm -f /tmp/cloudflared.deb
    ok "cloudflared installed"
else
    ok "cloudflared already present"
fi

# ---------------------------------------------------------------------------
# Phase 3: npm globals
# ---------------------------------------------------------------------------
phase 3 "npm global packages"

NPM_GLOBAL="${RUN_HOME}/.npm-global"
mkdir -p "${NPM_GLOBAL}"
chown "${RUN_USER}:${RUN_USER}" "${NPM_GLOBAL}"

# Set prefix for ubuntu
su - "${RUN_USER}" -c "npm config set prefix '${NPM_GLOBAL}'" 2>/dev/null

NPM_GLOBALS=(openclaw @anthropic-ai/claude-code pnpm yarn clawhub)

for pkg in "${NPM_GLOBALS[@]}"; do
    # Extract base name for checking
    base=$(basename "$pkg")
    if [ -f "${NPM_GLOBAL}/bin/${base}" ] || [ -L "${NPM_GLOBAL}/bin/${base}" ]; then
        ok "${pkg} already installed"
    else
        su - "${RUN_USER}" -c "npm install -g ${pkg}" >/dev/null 2>&1
        ok "${pkg} installed"
    fi
done

# Symlink claude and openclaw to /usr/local/bin for system-wide access
for bin in claude openclaw; do
    src="${NPM_GLOBAL}/bin/${bin}"
    dst="/usr/local/bin/${bin}"
    if [ -f "${src}" ] || [ -L "${src}" ]; then
        ln -sf "${src}" "${dst}"
        ok "symlink ${dst} -> ${src}"
    fi
done

# ---------------------------------------------------------------------------
# Phase 4: Python venv
# ---------------------------------------------------------------------------
phase 4 "Python virtual environment"

VENV_DIR="${WORKSPACE}/.venv"

if [ ! -d "${VENV_DIR}" ]; then
    su - "${RUN_USER}" -c "python3 -m venv '${VENV_DIR}'"
    ok "venv created"
else
    ok "venv already exists"
fi

if [ -f "${WORKSPACE}/requirements.txt" ]; then
    su - "${RUN_USER}" -c "'${VENV_DIR}/bin/pip' install -q -r '${WORKSPACE}/requirements.txt'"
    ok "pip requirements installed"
fi

# ---------------------------------------------------------------------------
# Phase 5: Directories
# ---------------------------------------------------------------------------
phase 5 "Directory structure"

DIRS=(
    "${OPENCLAW_HOME}/agents"
    "${OPENCLAW_HOME}/completions"
    "${OPENCLAW_HOME}/credentials"
    "${OPENCLAW_HOME}/logs"
    "${OPENCLAW_HOME}/media"
    "${OPENCLAW_HOME}/memory"
    "${OPENCLAW_HOME}/delivery-queue"
    "${OPENCLAW_HOME}/cron"
    "${RUN_HOME}/.config/systemd/user"
    "${RUN_HOME}/.config/openclaw"
    "${WORKSPACE}/data/taskcore"
    "${WORKSPACE}/data/task-dashboard"
    "${WORKSPACE}/data/incidents"
    "${WORKSPACE}/data/sessions"
    "${WORKSPACE}/data/recovery"
    "${WORKSPACE}/data/host-health"
    "${WORKSPACE}/data/host-safety"
    "${WORKSPACE}/data/monitoring"
    "${WORKSPACE}/logs"
    "${WORKSPACE}/credentials"
)

for dir in "${DIRS[@]}"; do
    mkdir -p "${dir}"
    chown "${RUN_USER}:${RUN_USER}" "${dir}"
done
ok "All directories created"

# ---------------------------------------------------------------------------
# Phase 6: git-crypt unlock
# ---------------------------------------------------------------------------
phase 6 "git-crypt"

# Determine key path — try SSM first if enabled
if [ -z "${GIT_CRYPT_KEY}" ]; then
    GIT_CRYPT_KEY="${OPENCLAW_HOME}/colony-git-crypt-key"
fi

if [ ! -f "${GIT_CRYPT_KEY}" ] && [ "${USE_SSM}" = true ]; then
    KEY_B64=$(ssm_get "/colony/git-crypt-key")
    if [ -n "${KEY_B64}" ]; then
        echo "${KEY_B64}" | base64 -d > "${GIT_CRYPT_KEY}"
        chown "${RUN_USER}:${RUN_USER}" "${GIT_CRYPT_KEY}"
        chmod 600 "${GIT_CRYPT_KEY}"
        ok "git-crypt key pulled from SSM"
    fi
fi

if [ -f "${GIT_CRYPT_KEY}" ]; then
    # Check if already unlocked by testing a known encrypted file
    if su - "${RUN_USER}" -c "cd '${WORKSPACE}' && file infra/secrets/env/secrets.env" 2>/dev/null | grep -q "ASCII\|UTF-8\|text"; then
        ok "git-crypt already unlocked"
    else
        su - "${RUN_USER}" -c "cd '${WORKSPACE}' && git-crypt unlock '${GIT_CRYPT_KEY}'"
        ok "git-crypt unlocked"
    fi
else
    warn "git-crypt key not found at ${GIT_CRYPT_KEY} — skipping (provide via --git-crypt-key)"
fi

# ---------------------------------------------------------------------------
# Phase 7: Gateway config
# ---------------------------------------------------------------------------
phase 7 "Gateway config"

GW_SRC="${WORKSPACE}/openclaw-config/openclaw.json5"
GW_DST="${OPENCLAW_HOME}/openclaw.json"

if [ -f "${GW_SRC}" ]; then
    # Only copy if source is newer or dest doesn't exist
    if [ ! -f "${GW_DST}" ] || [ "${GW_SRC}" -nt "${GW_DST}" ]; then
        cp "${GW_SRC}" "${GW_DST}"
        chown "${RUN_USER}:${RUN_USER}" "${GW_DST}"
        ok "Gateway config copied to ${GW_DST}"
    else
        ok "Gateway config already up to date"
    fi
else
    warn "Gateway config source not found (${GW_SRC}) — may need git-crypt unlock"
fi

# ---------------------------------------------------------------------------
# Phase 8: Taskcore user
# ---------------------------------------------------------------------------
phase 8 "Taskcore user"

TASKCORE_SETUP="${WORKSPACE}/infra/host/setup-taskcore-user.sh"

if [ -f "${TASKCORE_SETUP}" ]; then
    bash "${TASKCORE_SETUP}"
    ok "Taskcore user setup complete"
else
    fail "setup-taskcore-user.sh not found"
fi

# ---------------------------------------------------------------------------
# Phase 9: npm install (core)
# ---------------------------------------------------------------------------
phase 9 "Core npm install"

CORE_DIR="${WORKSPACE}/core"

if [ -d "${CORE_DIR}" ] && [ -f "${CORE_DIR}/package.json" ]; then
    su - "${RUN_USER}" -c "cd '${CORE_DIR}' && npm install" >/dev/null 2>&1
    ok "core dependencies installed"
else
    warn "core/ not found — skipping npm install"
fi

# ---------------------------------------------------------------------------
# Phase 10: Systemd units (user-level via infra_provision sync)
# ---------------------------------------------------------------------------
phase 10 "Systemd user units"

# Must run as the actual user with their systemd bus available
RUN_UID=$(id -u "${RUN_USER}")
su - "${RUN_USER}" -c "export XDG_RUNTIME_DIR=/run/user/${RUN_UID} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${RUN_UID}/bus && cd '${WORKSPACE}' && python3 scripts/infra_provision.py sync"
ok "User units synced from manifest"

# ---------------------------------------------------------------------------
# Phase 11: Caddy
# ---------------------------------------------------------------------------
phase 11 "Caddy"

CADDY_SRC="${WORKSPACE}/infra/host/caddy/Caddyfile"
CADDY_DST="/etc/caddy/Caddyfile"

if [ -f "${CADDY_SRC}" ]; then
    cp "${CADDY_SRC}" "${CADDY_DST}"
    ok "Caddyfile copied"

    if caddy validate --config "${CADDY_DST}" --adapter caddyfile >/dev/null 2>&1; then
        ok "Caddyfile validates"
    else
        warn "Caddyfile validation failed — check manually"
    fi

    systemctl enable caddy >/dev/null 2>&1
    ok "caddy.service enabled"
else
    warn "Repo Caddyfile not found — skipping"
fi

# ---------------------------------------------------------------------------
# Phase 12: Crontab
# ---------------------------------------------------------------------------
phase 12 "Crontab"

# Build expected crontab from the entries we know about
CRON_ENTRIES=(
    "0 */2 * * * ${WORKSPACE}/scripts/hourly-diagnostic.sh"
    "*/2 * * * * ${WORKSPACE}/scripts/telegram-sla-monitor.sh"
    "*/2 * * * * ${WORKSPACE}/.venv/bin/python ${WORKSPACE}/scripts/incident_ingest.py 2>/dev/null"
    "*/5 * * * * /usr/bin/python3 ${WORKSPACE}/scripts/session_delivery_guard.py 2>/dev/null"
)

CURRENT_CRON=$(su - "${RUN_USER}" -c "crontab -l 2>/dev/null" || true)

for entry in "${CRON_ENTRIES[@]}"; do
    # Extract a unique identifying fragment (the script name)
    script=$(echo "$entry" | grep -oP '\S+\.(sh|py)\b')
    if echo "${CURRENT_CRON}" | grep -qF "${script}"; then
        ok "cron: ${script} already present"
    else
        # Append to crontab
        (echo "${CURRENT_CRON}"; echo "${entry}") | su - "${RUN_USER}" -c "crontab -"
        CURRENT_CRON=$(su - "${RUN_USER}" -c "crontab -l 2>/dev/null" || true)
        ok "cron: ${script} added"
    fi
done

# ---------------------------------------------------------------------------
# Phase 13: ~/.bashrc PATH
# ---------------------------------------------------------------------------
phase 13 "Bash profile"

BASHRC="${RUN_HOME}/.bashrc"

# npm-global
if ! grep -q 'npm-global/bin' "${BASHRC}" 2>/dev/null; then
    echo 'export PATH="$HOME/.npm-global/bin:$PATH"' >> "${BASHRC}"
    ok "npm-global added to PATH"
else
    ok "npm-global already in PATH"
fi

# foundry
if ! grep -q '.foundry/bin' "${BASHRC}" 2>/dev/null; then
    echo 'export PATH="$PATH:$HOME/.foundry/bin"' >> "${BASHRC}"
    ok "foundry added to PATH"
else
    ok "foundry already in PATH"
fi

# openclaw completions
if ! grep -q 'openclaw.bash' "${BASHRC}" 2>/dev/null; then
    echo 'source "$HOME/.openclaw/completions/openclaw.bash" 2>/dev/null' >> "${BASHRC}"
    ok "openclaw completions added"
else
    ok "openclaw completions already present"
fi

# ---------------------------------------------------------------------------
# Phase 14: Foundry
# ---------------------------------------------------------------------------
phase 14 "Foundry"

FOUNDRY_DIR="${RUN_HOME}/.foundry"

if [ -d "${FOUNDRY_DIR}/bin" ] && [ -f "${FOUNDRY_DIR}/bin/forge" ]; then
    ok "Foundry already installed"
else
    su - "${RUN_USER}" -c "curl -L https://foundry.paradigm.xyz | bash" >/dev/null 2>&1
    su - "${RUN_USER}" -c "${FOUNDRY_DIR}/bin/foundryup" >/dev/null 2>&1
    ok "Foundry installed via foundryup"
fi

# Symlink forge and cast to /usr/local/bin
for bin in forge cast anvil chisel; do
    src="${FOUNDRY_DIR}/bin/${bin}"
    dst="/usr/local/bin/${bin}"
    if [ -f "${src}" ]; then
        ln -sf "${src}" "${dst}"
    fi
done
ok "Foundry binaries symlinked to /usr/local/bin"

# ---------------------------------------------------------------------------
# Phase 15: Cloudflare tunnel
# ---------------------------------------------------------------------------
phase 15 "Cloudflare tunnel"

CLOUDFLARED_TOKEN_FILE="/etc/cloudflared/hermes-token"

if [ -f "${CLOUDFLARED_TOKEN_FILE}" ]; then
    ok "Tunnel token already present"
elif [ "${USE_SSM}" = true ]; then
    TUNNEL_TOKEN=$(ssm_get "/colony/cloudflare-tunnel-token")
    if [ -n "${TUNNEL_TOKEN}" ]; then
        mkdir -p /etc/cloudflared
        echo "TOKEN=${TUNNEL_TOKEN}" > "${CLOUDFLARED_TOKEN_FILE}"
        chmod 600 "${CLOUDFLARED_TOKEN_FILE}"
        ok "Tunnel token pulled from SSM"
    else
        warn "Tunnel token not found in SSM"
    fi
else
    warn "Tunnel token not found — provide via SSM (--ssm) or place manually"
fi

# ---------------------------------------------------------------------------
# Phase 16: loginctl linger
# ---------------------------------------------------------------------------
phase 16 "loginctl linger"

if loginctl show-user "${RUN_USER}" 2>/dev/null | grep -q "Linger=yes"; then
    ok "Linger already enabled for ${RUN_USER}"
else
    loginctl enable-linger "${RUN_USER}"
    ok "Linger enabled for ${RUN_USER}"
fi

# ---------------------------------------------------------------------------
# Phase 17: Summary
# ---------------------------------------------------------------------------
phase 17 "Summary"

echo ""
echo -e "${GREEN}${BOLD}Bootstrap complete.${NC}"
echo ""
echo -e "${YELLOW}Manual steps remaining:${NC}"
echo ""
echo "  1. Tailscale authentication:"
echo "     sudo tailscale up --auth-key=tskey-..."
echo ""
echo "  2. Syncthing pairing:"
echo "     systemctl --user start syncthing"
echo "     # Then pair via GUI at https://<tailscale-ip>:8384"
echo ""
echo "  3. SSH authorized_keys:"
echo "     # Add your public keys to ~/.ssh/authorized_keys"
echo ""
if [ ! -f "${CLOUDFLARED_TOKEN_FILE}" ]; then
echo "  4. Cloudflare tunnel token:"
echo "     # Place token in /etc/cloudflared/hermes-token"
echo "     sudo mkdir -p /etc/cloudflared"
echo "     echo 'TOKEN=...' | sudo tee /etc/cloudflared/hermes-token"
echo ""
fi
echo "  5. DNS records:"
echo "     # Ensure *.futarchy.ai points to this server"
echo ""
echo "  6. Start services:"
echo "     sudo systemctl start taskcore-daemon caddy"
echo "     systemctl --user start openclaw-gateway task-dashboard auth-gate dashboard-api"
echo ""
echo "  7. Validate:"
echo "     bash infra/host/validate-colony.sh"
echo ""
