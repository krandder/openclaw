#!/usr/bin/env bash
# crontab-drift-check.sh — Detect manual crontab edits that diverge from the repo.
#
# Compares `crontab -l` against infra/host/crontab. If they differ, logs a
# warning and reports an incident. Runs daily via crontab itself.

set -euo pipefail

WORKSPACE="${HOME}/.openclaw/workspace"
REPO_CRONTAB="${WORKSPACE}/infra/host/crontab"
LOG="${HOME}/.openclaw/logs/crontab-drift.log"

mkdir -p "$(dirname "$LOG")"

if [[ ! -f "$REPO_CRONTAB" ]]; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') SKIP: repo crontab not found at $REPO_CRONTAB" >> "$LOG"
    exit 0
fi

# Compare live crontab against repo (ignore comment lines for the diff)
live=$(crontab -l 2>/dev/null | grep -v '^#' | grep -v '^$' | sort)
repo=$(grep -v '^#' "$REPO_CRONTAB" | grep -v '^$' | sort)

if [[ "$live" == "$repo" ]]; then
    exit 0
fi

# Drift detected
msg="Crontab drift detected — live crontab differs from infra/host/crontab"
echo "$(date '+%Y-%m-%d %H:%M:%S') DRIFT: $msg" >> "$LOG"
echo "--- live ---" >> "$LOG"
crontab -l 2>/dev/null >> "$LOG"
echo "--- repo ---" >> "$LOG"
cat "$REPO_CRONTAB" >> "$LOG"
echo "---" >> "$LOG"

# Report incident if the script exists
if [[ -f "${WORKSPACE}/scripts/incident.py" ]]; then
    python3 "${WORKSPACE}/scripts/incident.py" \
        --severity warning \
        --category unexpected-behavior \
        --summary "$msg" \
        --source crontab-drift-check \
        2>/dev/null || true
fi
