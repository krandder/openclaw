#!/usr/bin/env bash
set -euo pipefail

SNAP_DIR="${1:-}"
if [[ -z "$SNAP_DIR" || ! -d "$SNAP_DIR" ]]; then
  echo "Usage: $0 /path/to/backup/openclaw-upgrade/<timestamp>"
  exit 1
fi

[[ -f "$SNAP_DIR/openclaw.json" ]] || { echo "missing $SNAP_DIR/openclaw.json"; exit 1; }

echo "Restoring config from $SNAP_DIR"
cp "$SNAP_DIR/openclaw.json" /home/ubuntu/.openclaw/openclaw.json

echo "Restarting gateway (preflight-gated)"
/home/ubuntu/.openclaw/workspace/scripts/ops_gateway_restart_safe.sh

sleep 3

echo "Running smoke"
/home/ubuntu/.openclaw/workspace/scripts/openclaw_upgrade_canary_smoke.sh

echo "ROLLBACK_OK"