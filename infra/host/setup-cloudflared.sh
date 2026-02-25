#!/usr/bin/env bash
# setup-cloudflared.sh — Install and configure Cloudflare Tunnel for ops.futarchy.ai
#
# Prerequisites:
#   1. cloudflared installed (see below)
#   2. Authenticated with Cloudflare: cloudflared tunnel login
#
# This script:
#   1. Creates the tunnel (if not exists)
#   2. Sets up DNS route (CNAME in Cloudflare — you'll also need Route53 CNAME)
#   3. Installs systemd unit
#   4. Starts the tunnel
#
# Usage:
#   bash infra/host/setup-cloudflared.sh

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
TUNNEL_NAME="colony-ops"
HOSTNAME="ops.futarchy.ai"
CONFIG="${WORKSPACE}/infra/host/cloudflared/config.yml"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
UNIT_SRC="${WORKSPACE}/infra/host/systemd/cloudflared-tunnel.service"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

ok()   { echo -e "${GREEN}[OK]${NC}   $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
fail() { echo -e "${RED}[FAIL]${NC} $1"; exit 1; }

echo "=== Cloudflare Tunnel Setup ==="
echo "Tunnel: ${TUNNEL_NAME}"
echo "Hostname: ${HOSTNAME}"
echo ""

# --- 0. Check cloudflared is installed ---
if ! command -v cloudflared &>/dev/null; then
    echo "cloudflared not found. Installing..."
    if [ -f /etc/debian_version ]; then
        curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo gpg --dearmor -o /usr/share/keyrings/cloudflare-main.gpg 2>/dev/null
        echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/cloudflared.list >/dev/null
        sudo apt-get update -qq
        sudo apt-get install -y cloudflared
    else
        fail "Cannot auto-install cloudflared on this OS. Install manually: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
    fi
fi
ok "cloudflared $(cloudflared --version 2>&1 | head -1)"

# --- 1. Check auth ---
if [ ! -f "${HOME}/.cloudflared/cert.pem" ]; then
    warn "Not authenticated with Cloudflare. Running 'cloudflared tunnel login'..."
    echo "  A browser window will open. Log in and authorize."
    cloudflared tunnel login
fi
ok "Cloudflare auth OK"

# --- 2. Create tunnel (idempotent) ---
if cloudflared tunnel info "${TUNNEL_NAME}" &>/dev/null; then
    ok "Tunnel '${TUNNEL_NAME}' already exists"
else
    echo "Creating tunnel '${TUNNEL_NAME}'..."
    cloudflared tunnel create "${TUNNEL_NAME}"
    ok "Tunnel created"
fi

# Get tunnel UUID
TUNNEL_UUID=$(cloudflared tunnel info "${TUNNEL_NAME}" 2>/dev/null | grep -oP '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}' | head -1)
if [ -z "$TUNNEL_UUID" ]; then
    fail "Could not determine tunnel UUID"
fi
ok "Tunnel UUID: ${TUNNEL_UUID}"

# --- 3. Update config with actual credentials path ---
CREDS_FILE="${HOME}/.cloudflared/${TUNNEL_UUID}.json"
if [ ! -f "$CREDS_FILE" ]; then
    # Try the tunnel name-based path
    CREDS_FILE="${HOME}/.cloudflared/${TUNNEL_NAME}.json"
fi
if [ -f "$CREDS_FILE" ]; then
    ok "Credentials file: ${CREDS_FILE}"
else
    warn "Credentials file not found at expected paths. Tunnel may still work if cert.pem is present."
fi

# --- 4. Create DNS route ---
echo ""
echo "--- DNS Route ---"
echo "The tunnel CNAME target is: ${TUNNEL_UUID}.cfargotunnel.com"
echo ""
echo "You need to create a CNAME record in Route53:"
echo "  Name:  ${HOSTNAME}"
echo "  Type:  CNAME"
echo "  Value: ${TUNNEL_UUID}.cfargotunnel.com"
echo ""
echo "If futarchy.ai is also on Cloudflare, you can auto-create it:"
echo "  cloudflared tunnel route dns ${TUNNEL_NAME} ${HOSTNAME}"
echo ""

# --- 5. Install systemd unit ---
mkdir -p "${SYSTEMD_DIR}"
cp "${UNIT_SRC}" "${SYSTEMD_DIR}/cloudflared-tunnel.service"
systemctl --user daemon-reload
systemctl --user enable cloudflared-tunnel.service
ok "Systemd unit installed and enabled"

# --- 6. Start tunnel ---
echo ""
echo "--- Starting Tunnel ---"
systemctl --user restart cloudflared-tunnel.service
sleep 2
if systemctl --user is-active cloudflared-tunnel.service >/dev/null 2>&1; then
    ok "Tunnel is running"
else
    warn "Tunnel may not have started. Check: journalctl --user -u cloudflared-tunnel.service -f"
fi

echo ""
echo "=== Setup Complete ==="
echo ""
echo "Next steps:"
echo "  1. Add CNAME in Route53: ${HOSTNAME} -> ${TUNNEL_UUID}.cfargotunnel.com"
echo "  2. Configure Cloudflare Access (Zero Trust dashboard):"
echo "     - Add application: ${HOSTNAME}"
echo "     - Policy: Allow specific email addresses"
echo "     - Session duration: 8h"
echo "  3. Test: https://${HOSTNAME}/"
echo ""
echo "Rollback:"
echo "  systemctl --user stop cloudflared-tunnel.service"
echo "  systemctl --user disable cloudflared-tunnel.service"
