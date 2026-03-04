#!/usr/bin/env bash
# setup.sh — Idempotent server provisioning for claw host
# Installs systemd user units, timers, crontab, and validates secrets are in place.
#
# Usage:
#   cd /home/ubuntu/.openclaw/workspace
#   bash infra/host/setup.sh
#
# This script is safe to re-run. It will:
#   1. Copy systemd unit files to ~/.config/systemd/user/
#   2. Reload the systemd user daemon
#   3. Enable all services and timers
#   4. Install crontab from infra/host/crontab
#   5. Validate that required secrets/configs exist
#   6. Print a summary of what's ready and what's missing

set -euo pipefail

SYSTEMD_DIR="${HOME}/.config/systemd/user"
UNIT_SRC="$(cd "$(dirname "$0")" && pwd)/systemd"
CRONTAB_SRC="$(cd "$(dirname "$0")" && pwd)/crontab"
WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

ok()   { echo -e "${GREEN}[OK]${NC}   $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
fail() { echo -e "${RED}[MISS]${NC} $1"; }

echo "=== Colony Host Setup ==="
echo "Workspace: ${WORKSPACE}"
echo "Units from: ${UNIT_SRC}"
echo ""

# 1. Install systemd units
mkdir -p "${SYSTEMD_DIR}"

echo "--- Installing systemd units ---"
for unit in "${UNIT_SRC}"/*.service "${UNIT_SRC}"/*.timer; do
    [ -f "$unit" ] || continue
    name=$(basename "$unit")
    cp "$unit" "${SYSTEMD_DIR}/${name}"
    ok "Installed ${name}"
done

# 2. Reload daemon
systemctl --user daemon-reload
ok "systemd user daemon reloaded"
echo ""

# 3. Enable services
echo "--- Enabling always-on services ---"
SERVICES=(
    openclaw-gateway.service
    openclaw-chromium.service
    task-dashboard.service
    codex-telegram-bot.service
    claude-telegram-bot.service
    whatsapp-personal-listener.service
    snapshot-link-signer-dashboard.service
    cloudflared-tunnel.service
)
for svc in "${SERVICES[@]}"; do
    if [ -f "${SYSTEMD_DIR}/${svc}" ]; then
        systemctl --user enable "${svc}" 2>/dev/null && ok "Enabled ${svc}" || warn "Could not enable ${svc}"
    fi
done
echo ""

echo "--- Enabling timers ---"
TIMERS=(
    gateway-degradation-watchdog.timer
    dashboard-watchdog.timer
    housekeeping-instance.timer
    colony-self-update.timer
)
for tmr in "${TIMERS[@]}"; do
    if [ -f "${SYSTEMD_DIR}/${tmr}" ]; then
        systemctl --user enable "${tmr}" 2>/dev/null && ok "Enabled ${tmr}" || warn "Could not enable ${tmr}"
    fi
done
echo ""

# 4. Install crontab
echo "--- Installing crontab ---"
if [ -f "$CRONTAB_SRC" ]; then
    crontab "$CRONTAB_SRC"
    ok "Installed crontab ($(grep -c '^[^#]' "$CRONTAB_SRC") entries)"
else
    warn "No crontab file at ${CRONTAB_SRC}"
fi
echo ""

# 5. Validate required files
echo "--- Checking required files ---"
MISSING=0

check_file() {
    if [ -e "$1" ]; then
        ok "$2"
    else
        fail "$2  ($1)"
        MISSING=$((MISSING + 1))
    fi
}

check_file "${HOME}/.openclaw/openclaw.json" "OpenClaw gateway config"
check_file "${HOME}/.config/openclaw/task-dashboard.env" "Dashboard auth token (DASH_TOKEN)"
check_file "${WORKSPACE}/infra/secrets/identity" "Identity directory (git-crypt)"
check_file "${WORKSPACE}/infra/secrets/devices" "Devices directory (git-crypt)"
check_file "${WORKSPACE}/.taskmaster/tasks/tasks.json" "Taskmaster state"
check_file "${WORKSPACE}/cron/jobs.json" "Cron job definitions"
check_file "${WORKSPACE}/data/whatsapp/auth" "WhatsApp auth state"
echo ""

# 6. Summary
echo "=== Summary ==="
if [ $MISSING -eq 0 ]; then
    ok "All checks passed. Run 'systemctl --user start openclaw-gateway.service' to start."
else
    warn "${MISSING} item(s) missing. Fix them before starting services."
fi
echo ""
echo "Full-stack start (after fixing missing items):"
echo "  systemctl --user start openclaw-chromium.service"
echo "  systemctl --user start openclaw-gateway.service"
echo "  systemctl --user start task-dashboard.service"
echo "  systemctl --user start codex-telegram-bot.service"
echo "  systemctl --user start claude-telegram-bot.service"
echo ""
echo "Verify with:"
echo "  systemctl --user status openclaw-gateway task-dashboard openclaw-chromium"
