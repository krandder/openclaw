#!/usr/bin/env bash
set -euo pipefail

JOB_ID="ef5d92b1-031c-40de-b95e-697915c92c9e"
TARGET="1129753305"

# 1) Sync Taskmaster state (throttled to reduce per-run latency)
SYNC_STAMP="/tmp/openclaw-progress-ping-sync.ts"
NOW_TS="$(date +%s)"
LAST_TS="0"
if [[ -f "${SYNC_STAMP}" ]]; then
  LAST_TS="$(cat "${SYNC_STAMP}" 2>/dev/null || echo 0)"
fi
# Re-sync at most once every 10 minutes; delta script reads tasks.json directly.
if (( NOW_TS - LAST_TS >= 600 )); then
  python3 /home/ubuntu/.openclaw/workspace/scripts/taskmaster_sync.py >/dev/null
  echo "${NOW_TS}" > "${SYNC_STAMP}"
fi

# 2) Safe-mode gate + delta computation (single in-memory message)
# safe_mode_guard prints NO_REPLY and exits 0 when safe-mode is enabled.
MSG="$(python3 /home/ubuntu/.openclaw/workspace/scripts/safe_mode_guard.py -- \
  python3 /home/ubuntu/.openclaw/workspace/scripts/progress_ping_delta.py)"

if [[ "${MSG}" == "NO_REPLY" ]]; then
  echo "NO_REPLY"
  exit 0
fi

# 3) Dedup window
DEDUP_OUT="$(python3 /home/ubuntu/.openclaw/workspace/scripts/outbound_dedup.py \
  --job "${JOB_ID}" --window-seconds 300 --text "${MSG}")"
if [[ "${DEDUP_OUT}" == "NO_SEND" ]]; then
  echo "NO_REPLY"
  exit 0
fi

# 4) Rate limit
RL_OUT="$(python3 /home/ubuntu/.openclaw/workspace/scripts/rate_limit.py \
  --key progress_ping --max 6 --per-seconds 3600 || true)"
if [[ "${RL_OUT}" != "ALLOW" ]]; then
  echo "NO_REPLY"
  exit 0
fi

# 5) Send via OpenClaw CLI (avoid message tool turn)
# Telegram delivery disabled: keep deterministic output locally only.
printf "%s\n" "${MSG}" > /tmp/openclaw-progress-ping.last

echo "NO_REPLY"
