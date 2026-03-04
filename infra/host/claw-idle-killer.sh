#!/usr/bin/env bash
# claw-idle-killer.sh — Kill idle claude-claw tmux sessions to free resources.
#
# Only targets sessions named "claw-*". Checks #{session_activity} (last
# keypress timestamp) and kills sessions idle longer than IDLE_THRESHOLD.
#
# Install as a cron job on the claw host:
#   */5 * * * * /home/ubuntu/.openclaw/workspace/infra/host/claw-idle-killer.sh
#
# Session data is already persisted in .jsonl files — killing the tmux
# session only frees memory. Use `claude-claw restore N` to bring it back.

set -euo pipefail

IDLE_THRESHOLD=${CLAW_IDLE_THRESHOLD:-1800}  # seconds (default: 30 minutes)
NOW=$(date +%s)

tmux list-sessions -F '#{session_name} #{session_activity} #{session_attached}' 2>/dev/null \
| grep '^claw-' \
| while read -r name activity attached; do
    # Never kill attached sessions
    if [[ "$attached" -gt 0 ]]; then
        continue
    fi

    idle=$((NOW - activity))
    if [[ "$idle" -gt "$IDLE_THRESHOLD" ]]; then
        idle_min=$((idle / 60))
        echo "$(date '+%Y-%m-%d %H:%M:%S') Killing $name (idle ${idle_min}m)"
        tmux kill-session -t "$name" 2>/dev/null || true
    fi
done
