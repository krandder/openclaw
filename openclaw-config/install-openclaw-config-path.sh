#!/usr/bin/env bash
set -euo pipefail

CONFIG_PATH="${1:-/home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5}"
ENV_FILE="${2:-/etc/openclaw/env}"
DROPIN_DIR="$HOME/.config/systemd/user/openclaw-gateway.service.d"
DROPIN_FILE="$DROPIN_DIR/10-config-path.conf"

if [[ ! -f "$CONFIG_PATH" ]]; then
  echo "ERROR: config path not found: $CONFIG_PATH" >&2
  exit 1
fi

mkdir -p "$DROPIN_DIR"
tee "$DROPIN_FILE" >/dev/null <<EOF
[Service]
Environment=OPENCLAW_CONFIG_PATH=$CONFIG_PATH
EnvironmentFile=$ENV_FILE
EOF

systemctl --user daemon-reload

echo "Installed: $DROPIN_FILE"
echo "EnvironmentFile: $ENV_FILE"
echo "Next: source $ENV_FILE && ./validate_required_env.sh && systemctl --user restart openclaw-gateway.service && openclaw status"
