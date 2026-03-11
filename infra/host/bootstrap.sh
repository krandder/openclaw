#!/usr/bin/env bash
# bootstrap.sh — Idempotent fleet provisioning
#
# QUICK START (new machine):
#
#   1. Install AWS CLI and configure:
#        sudo apt-get update && sudo apt-get install -y awscli
#        aws configure   # paste Access Key ID + Secret from KelvinAdmin
#
#   2. Clone the repo:
#        # Prefer /fleet/github-token and the fleet repo URL. If the external
#        # rename is not complete yet, use the current legacy token path/URL.
#        GH_TOKEN=$(aws ssm get-parameter --region us-east-1 \
#          --name /fleet/github-token --with-decryption \
#          --query Parameter.Value --output text)
#        git clone https://${GH_TOKEN}@github.com/futarchy-fi/fleet.git \
#          ~/.openclaw/workspace
#        cd ~/.openclaw/workspace
#        git remote set-url origin https://github.com/futarchy-fi/fleet.git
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
#        bash infra/host/validate-fleet.sh
#
# SSM parameters (us-east-1, AWS account 613543813123):
#   /fleet/git-crypt-key           — repo secret decryption key (base64)
#   /fleet/cloudflare-tunnel-token — Cloudflare tunnel for ops.futarchy.ai
#   /fleet/github-token            — GitHub PAT for cloning private repo
#   /fleet/ssh-deploy-key          — SSH deploy key for GitHub
# Legacy compatibility:
#   bootstrap currently falls back to /colony/* parameter names during rollout
#
# Flags:
#   --ssm                Pull secrets from AWS SSM Parameter Store
#   --ssm-region REGION  SSM region (default: us-east-1)
#   --git-crypt-key PATH Use a local key file instead of SSM
#   --start              Start all services after provisioning
#   --dns                Update DNS records to point to this machine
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
DO_START=false
DO_DNS=false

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
        --start)
            DO_START=true
            shift
            ;;
        --dns)
            DO_DNS=true
            shift
            ;;
        *)
            echo "Usage: sudo bash bootstrap.sh [--ssm] [--start] [--dns] [--git-crypt-key /path] [--ssm-region region]"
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

ssm_get_compat() {
    local primary="$1"
    local legacy="$2"
    local value

    value=$(ssm_get "${primary}")
    if [ -n "${value}" ]; then
        echo "${value}"
        return 0
    fi

    value=$(ssm_get "${legacy}")
    if [ -n "${value}" ]; then
        echo "Using legacy SSM parameter ${legacy}; migrate to ${primary}" >&2
        echo "${value}"
        return 0
    fi

    return 1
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

echo -e "${BOLD}Fleet Bootstrap${NC}"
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
    earlyoom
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

# Configure earlyoom thresholds (safe defaults for spike-prone LLM workloads)
cat >/etc/default/earlyoom <<'EOF'
# Managed by infra/host/bootstrap.sh
# SIGTERM when both mem+swap <=10%; SIGKILL at <=5%
EARLYOOM_ARGS="-m 10,5 -s 10,5 -r 3600"
EOF
systemctl enable --now earlyoom >/dev/null 2>&1 || true
ok "earlyoom configured (/etc/default/earlyoom) and enabled"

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
    if [ -f "${OPENCLAW_HOME}/fleet-git-crypt-key" ]; then
        GIT_CRYPT_KEY="${OPENCLAW_HOME}/fleet-git-crypt-key"
    elif [ -f "${OPENCLAW_HOME}/colony-git-crypt-key" ]; then
        GIT_CRYPT_KEY="${OPENCLAW_HOME}/colony-git-crypt-key"
    else
        GIT_CRYPT_KEY="${OPENCLAW_HOME}/fleet-git-crypt-key"
    fi
fi

if [ ! -f "${GIT_CRYPT_KEY}" ] && [ "${USE_SSM}" = true ]; then
    KEY_B64=$(ssm_get_compat "/fleet/git-crypt-key" "/colony/git-crypt-key" || true)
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
# Phase 8: Taskcore data + event log protection
# ---------------------------------------------------------------------------
phase 8 "Taskcore data"

# Ensure data directories exist with correct ownership
TASKCORE_DATA="${WORKSPACE}/data/taskcore"
mkdir -p "${TASKCORE_DATA}/snapshots"
chown -R "${RUN_USER}:openclaw" "${TASKCORE_DATA}/"

# Protect event log with append-only flag (kernel-enforced)
EVENTS_LOG="${TASKCORE_DATA}/events.jsonl"
touch "${EVENTS_LOG}"
chattr -a "${EVENTS_LOG}" 2>/dev/null || true
chown "${RUN_USER}:openclaw" "${EVENTS_LOG}"
chmod 600 "${EVENTS_LOG}"
chattr +a "${EVENTS_LOG}"
ok "Event log: ubuntu:openclaw, mode 600, append-only"

# Install system-level taskcore-daemon.service
UNIT_SRC="${WORKSPACE}/infra/host/systemd/taskcore-daemon.service"
UNIT_DST="/etc/systemd/system/taskcore-daemon.service"
if [ -f "${UNIT_SRC}" ]; then
    cp "${UNIT_SRC}" "${UNIT_DST}"
    systemctl daemon-reload
    systemctl enable taskcore-daemon.service
    ok "taskcore-daemon.service installed and enabled (runs as ubuntu)"
else
    warn "taskcore-daemon.service unit not found"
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

    # Caddy serves static apps from ${WORKSPACE}, but ~/.openclaw is intentionally
    # not world-traversable. Grant execute-only traversal so authenticated routes
    # do not fail with 403 after login.
    if command -v setfacl >/dev/null 2>&1 && id caddy >/dev/null 2>&1; then
        if setfacl -m u:caddy:--x "${RUN_HOME}" "${RUN_HOME}/.openclaw"; then
            ok "Granted caddy traverse access to ${RUN_HOME}/.openclaw"
        else
            warn "Could not grant caddy traverse access to ${RUN_HOME}/.openclaw"
        fi
    else
        warn "setfacl or caddy user missing — static dashboard files may 403"
    fi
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
    "*/5 * * * * /usr/bin/python3 ${WORKSPACE}/scripts/usage_ingest.py 2>/dev/null"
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
    TUNNEL_TOKEN=$(ssm_get_compat "/fleet/cloudflare-tunnel-token" "/colony/cloudflare-tunnel-token" || true)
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
# Phase 16: Tailscale
# ---------------------------------------------------------------------------
phase 16 "Tailscale"

if tailscale status &>/dev/null; then
    TS_IP=$(tailscale ip -4 2>/dev/null || echo "unknown")
    ok "Tailscale already connected (${TS_IP})"
elif [ "${USE_SSM}" = true ]; then
    TS_AUTH_KEY=$(ssm_get_compat "/fleet/tailscale-auth-key" "/colony/tailscale-auth-key" || true)
    if [ -n "${TS_AUTH_KEY}" ]; then
        tailscale up --auth-key="${TS_AUTH_KEY}" --hostname="fleet-$(hostname -s)"
        TS_IP=$(tailscale ip -4 2>/dev/null || echo "unknown")
        ok "Tailscale connected (${TS_IP})"
    else
        warn "Tailscale auth key not found in SSM"
    fi
else
    warn "Tailscale not connected — provide auth key via SSM (--ssm) or run manually"
fi

# ---------------------------------------------------------------------------
# Phase 17: SSH authorized_keys
# ---------------------------------------------------------------------------
phase 17 "SSH authorized_keys"

AUTH_KEYS="${RUN_HOME}/.ssh/authorized_keys"
GITHUB_USER="krandder"

mkdir -p "${RUN_HOME}/.ssh"
chmod 700 "${RUN_HOME}/.ssh"

# Pull public keys from GitHub
GH_KEYS=$(curl -sfL "https://github.com/${GITHUB_USER}.keys" 2>/dev/null || true)

if [ -n "${GH_KEYS}" ]; then
    # Add any keys not already present
    ADDED=0
    while IFS= read -r key; do
        if [ -n "$key" ] && ! grep -qF "$key" "${AUTH_KEYS}" 2>/dev/null; then
            echo "$key" >> "${AUTH_KEYS}"
            ((ADDED++))
        fi
    done <<< "${GH_KEYS}"

    chmod 600 "${AUTH_KEYS}"
    chown "${RUN_USER}:${RUN_USER}" "${AUTH_KEYS}"

    if [ "${ADDED}" -gt 0 ]; then
        ok "${ADDED} key(s) added from github.com/${GITHUB_USER}"
    else
        ok "All keys from github.com/${GITHUB_USER} already present"
    fi
else
    warn "Could not fetch keys from github.com/${GITHUB_USER}"
fi

# ---------------------------------------------------------------------------
# Phase 18: Syncthing
# ---------------------------------------------------------------------------
phase 18 "Syncthing"

MAC_DEVICE_ID="T7UO5SA-YTR7JI4-ANADPGI-NLNLPGP-KSKE5VD-IBSFWTZ-LCF5FB2-5TTDOQM"
SHARED_DIR="${RUN_HOME}/shared"

# Install Syncthing if not present
if ! command -v syncthing &>/dev/null; then
    curl -fsSL https://syncthing.net/release-key.gpg | gpg --dearmor -o /usr/share/keyrings/syncthing-archive-keyring.gpg 2>/dev/null
    echo "deb [signed-by=/usr/share/keyrings/syncthing-archive-keyring.gpg] https://apt.syncthing.net/ syncthing stable" \
        > /etc/apt/sources.list.d/syncthing.list
    apt-get update -qq >/dev/null 2>&1
    apt-get install -y syncthing >/dev/null 2>&1
    ok "Syncthing installed"
else
    ok "Syncthing already installed"
fi

mkdir -p "${SHARED_DIR}"
chown "${RUN_USER}:${RUN_USER}" "${SHARED_DIR}"

# Enable the systemd user service
RUN_UID=$(id -u "${RUN_USER}")
su - "${RUN_USER}" -c "export XDG_RUNTIME_DIR=/run/user/${RUN_UID} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${RUN_UID}/bus && systemctl --user enable syncthing.service" 2>/dev/null
ok "syncthing.service enabled"

# Start it briefly to generate config, then configure
su - "${RUN_USER}" -c "export XDG_RUNTIME_DIR=/run/user/${RUN_UID} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${RUN_UID}/bus && systemctl --user start syncthing.service" 2>/dev/null
sleep 3

# Add Mac device if not already configured
SYNCTHING_CONFIG="${RUN_HOME}/.local/state/syncthing/config.xml"
if [ -f "${SYNCTHING_CONFIG}" ] && ! grep -q "${MAC_DEVICE_ID}" "${SYNCTHING_CONFIG}"; then
    # Use Syncthing REST API to add the Mac device and shared folder
    ST_API_KEY=$(grep -oP '(?<=<apikey>)[^<]+' "${SYNCTHING_CONFIG}" 2>/dev/null || true)
    if [ -n "${ST_API_KEY}" ]; then
        # Add Mac device
        curl -sf -X POST -H "X-API-Key: ${ST_API_KEY}" \
            -H "Content-Type: application/json" \
            -d "{\"deviceID\":\"${MAC_DEVICE_ID}\",\"name\":\"Mac\",\"addresses\":[\"dynamic\"],\"compression\":\"metadata\",\"autoAcceptFolders\":true}" \
            "http://127.0.0.1:8384/rest/config/devices" 2>/dev/null
        ok "Mac device added to Syncthing"

        # Add shared folder with Mac device
        curl -sf -X POST -H "X-API-Key: ${ST_API_KEY}" \
            -H "Content-Type: application/json" \
            -d "{\"id\":\"shared\",\"label\":\"shared\",\"path\":\"${SHARED_DIR}\",\"type\":\"sendreceive\",\"devices\":[{\"deviceID\":\"${MAC_DEVICE_ID}\"}],\"rescanIntervalS\":60,\"fsWatcherEnabled\":true}" \
            "http://127.0.0.1:8384/rest/config/folders" 2>/dev/null
        ok "Shared folder configured (${SHARED_DIR})"
    else
        warn "Could not read Syncthing API key — configure Mac device manually"
    fi
else
    ok "Mac device already configured in Syncthing"
fi

# ---------------------------------------------------------------------------
# Phase 19: DNS records
# ---------------------------------------------------------------------------
phase 19 "DNS records"

if [ "${DO_DNS}" = true ]; then
    # Get this machine's public IP
    PUBLIC_IP=$(curl -sf https://checkip.amazonaws.com 2>/dev/null || curl -sf https://ifconfig.me 2>/dev/null)

    if [ -z "${PUBLIC_IP}" ]; then
        fail "Could not determine public IP"
    else
        ok "Public IP: ${PUBLIC_IP}"

        # Route53: update fleet subdomains (futarchy.ai zone)
        HOSTED_ZONE_ID="Z06245071W0416XAM4JIS"
        FLEET_SUBDOMAINS=(ops auth bond signer townhall sale metadata)

        CHANGES="["
        for sub in "${FLEET_SUBDOMAINS[@]}"; do
            [ "${CHANGES}" != "[" ] && CHANGES+=","
            CHANGES+="{\"Action\":\"UPSERT\",\"ResourceRecordSet\":{\"Name\":\"${sub}.futarchy.ai\",\"Type\":\"A\",\"TTL\":300,\"ResourceRecords\":[{\"Value\":\"${PUBLIC_IP}\"}]}}"
        done
        CHANGES+="]"

        aws route53 change-resource-record-sets \
            --hosted-zone-id "${HOSTED_ZONE_ID}" \
            --change-batch "{\"Changes\":${CHANGES}}" \
            --output text >/dev/null 2>&1 && \
            ok "Route53: updated ${#FLEET_SUBDOMAINS[@]} A records to ${PUBLIC_IP}" || \
            fail "Route53 update failed"
    fi
else
    warn "DNS update skipped (use --dns to update records)"
fi

# ---------------------------------------------------------------------------
# Phase 20: loginctl linger
# ---------------------------------------------------------------------------
phase 20 "loginctl linger"

if loginctl show-user "${RUN_USER}" 2>/dev/null | grep -q "Linger=yes"; then
    ok "Linger already enabled for ${RUN_USER}"
else
    loginctl enable-linger "${RUN_USER}"
    ok "Linger enabled for ${RUN_USER}"
fi

# ---------------------------------------------------------------------------
# Phase 21: Start services
# ---------------------------------------------------------------------------
phase 21 "Start services"

if [ "${DO_START}" = true ]; then
    # System services
    systemctl start taskcore-daemon 2>/dev/null && ok "taskcore-daemon started" || warn "taskcore-daemon failed to start"
    systemctl restart caddy 2>/dev/null && ok "caddy restarted" || warn "caddy failed to restart"

    # User services
    RUN_UID=$(id -u "${RUN_USER}")
    USER_SERVICES=(openclaw-gateway task-dashboard auth-gate dashboard-api claude-proxy pnk-arb-bot)

    for svc in "${USER_SERVICES[@]}"; do
        su - "${RUN_USER}" -c "export XDG_RUNTIME_DIR=/run/user/${RUN_UID} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${RUN_UID}/bus && systemctl --user start ${svc}.service" 2>/dev/null && \
            ok "${svc} started" || warn "${svc} failed to start"
    done

    # User timers (workspace-* replace older self-update flows and agent-branch-watcher)
    USER_TIMERS=(fleet-watchdog workspace-autocommit workspace-merge-main infra-drift-reconciler)
    for tmr in "${USER_TIMERS[@]}"; do
        su - "${RUN_USER}" -c "export XDG_RUNTIME_DIR=/run/user/${RUN_UID} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${RUN_UID}/bus && systemctl --user start ${tmr}.timer" 2>/dev/null && \
            ok "${tmr}.timer started" || warn "${tmr}.timer failed to start"
    done
else
    warn "Service start skipped (use --start to start all services)"
fi

# ---------------------------------------------------------------------------
# Phase 22: Summary
# ---------------------------------------------------------------------------
phase 22 "Summary"

echo ""
echo -e "${GREEN}${BOLD}Bootstrap complete.${NC}"
echo ""

# Count remaining manual steps
MANUAL_STEPS=0
MANUAL_MSG=""

if ! tailscale status &>/dev/null; then
    ((MANUAL_STEPS++))
    MANUAL_MSG+="  ${MANUAL_STEPS}. Tailscale: sudo tailscale up --auth-key=tskey-...\n"
fi

if [ ! -f "${CLOUDFLARED_TOKEN_FILE}" ]; then
    ((MANUAL_STEPS++))
    MANUAL_MSG+="  ${MANUAL_STEPS}. Cloudflare tunnel: place token in /etc/cloudflared/hermes-token\n"
fi

# Syncthing always needs Mac-side acceptance
((MANUAL_STEPS++))
MANUAL_MSG+="  ${MANUAL_STEPS}. Accept Syncthing pairing on your Mac\n"

if [ "${DO_DNS}" != true ]; then
    ((MANUAL_STEPS++))
    MANUAL_MSG+="  ${MANUAL_STEPS}. DNS: run again with --dns or update records manually\n"
fi

if [ "${DO_START}" != true ]; then
    ((MANUAL_STEPS++))
    MANUAL_MSG+="  ${MANUAL_STEPS}. Start services: run again with --start\n"
fi

if [ "${MANUAL_STEPS}" -gt 0 ]; then
    echo -e "${YELLOW}Manual steps remaining (${MANUAL_STEPS}):${NC}"
    echo ""
    echo -e "${MANUAL_MSG}"
else
    echo -e "${GREEN}No manual steps remaining except Syncthing pairing on Mac.${NC}"
    echo ""
fi

echo "Validate: bash infra/host/validate-fleet.sh"
echo ""
