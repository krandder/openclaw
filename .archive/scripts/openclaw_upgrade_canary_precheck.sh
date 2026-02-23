#!/usr/bin/env bash
set -euo pipefail

TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="/home/ubuntu/.openclaw/workspace/backups/openclaw-upgrade/${TS}"
mkdir -p "$OUT"

echo "[1/4] Snapshot config + cron jobs"
cp /home/ubuntu/.openclaw/openclaw.json "$OUT/openclaw.json"
cp /home/ubuntu/.openclaw/cron/jobs.json "$OUT/cron_jobs.json" || true


echo "[2/4] Capture service states"
systemctl --user list-units --type=service --no-pager > "$OUT/systemd_user_services.txt" || true
systemctl --user list-timers --no-pager > "$OUT/systemd_user_timers.txt" || true

echo "[3/4] Capture openclaw status"
openclaw status > "$OUT/openclaw_status.txt" || true


echo "[4/4] Write manifest"
cat > "$OUT/manifest.txt" <<EOF
snapshot_ts=$TS
host=$(hostname)
note=pre-upgrade canary snapshot
EOF

echo "OK snapshot at $OUT"