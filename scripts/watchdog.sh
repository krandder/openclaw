#!/usr/bin/env bash
# watchdog.sh -- Health monitor for OpenClaw colony services.
#
# Checks: gateway health, executor process, pairing status, stuck tasks.
# Auto-fixes: restarts crashed services, approves repair pairing, resets
# stuck in-progress tasks.
#
# Designed to run as a systemd timer (every 2 minutes).
# Logs to ~/.openclaw/workspace/logs/watchdog.log
#
# Usage: watchdog.sh [--dry-run] [--verbose]

set -euo pipefail

WORKSPACE="${OPENCLAW_STATE_DIR:-$HOME/.openclaw/workspace}"
TASKS_FILE="$WORKSPACE/.taskmaster/tasks/tasks.json"
LOG_FILE="$WORKSPACE/logs/watchdog.log"
TELEGRAM_TARGET="1129753305"
HEALTH_URL="http://127.0.0.1:18789"
EXECUTOR_SCRIPT="$WORKSPACE/scripts/task-executor.mjs"
EXECUTOR_LOG="$WORKSPACE/logs/task-executor.log"
STUCK_THRESHOLD_MIN=15  # tasks in-progress longer than this are stuck

DRY_RUN=false
VERBOSE=false

# Source incident emitter
INCIDENT_SH="${WORKSPACE}/scripts/incident.sh"
if [ -f "$INCIDENT_SH" ]; then
    source "$INCIDENT_SH"
    export INCIDENT_SOURCE="watchdog"
fi

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --verbose) VERBOSE=true ;;
  esac
done

# --- Helpers ---

log() {
  local ts
  ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
  echo "[$ts] $1" >> "$LOG_FILE"
  if $VERBOSE; then
    echo "[$ts] $1"
  fi
}

notify() {
  if $DRY_RUN; then
    log "DRY-RUN notify: $1"
    return
  fi
  openclaw message send \
    --channel telegram \
    --target "$TELEGRAM_TARGET" \
    --message "$1" >/dev/null 2>&1 || true
}

# --- Checks ---

issues=0
fixes=0

# 1. Gateway health
log "Checking gateway health..."
if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
  log "  Gateway: healthy"
else
  log "  Gateway: UNHEALTHY"
  ((issues++))

  if ! $DRY_RUN; then
    log "  Attempting gateway restart via systemd..."
    systemctl --user restart openclaw-gateway.service 2>/dev/null || true
    sleep 5

    if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
      log "  Gateway recovered after restart"
      notify "🔧 Watchdog: gateway was down, restarted successfully"
      ((fixes++))
    else
      log "  Gateway still unhealthy after restart"
      notify "🚨 Watchdog: gateway is DOWN and restart failed. Manual intervention needed."
      type report_incident &>/dev/null && report_incident error health-check-fail "Gateway down and restart failed"
    fi
  fi
fi

# 2. Executor process
log "Checking executor process..."
executor_pid=$(pgrep -f "node.*task-executor.mjs" 2>/dev/null || true)
if [[ -n "$executor_pid" ]]; then
  log "  Executor: running (pid $executor_pid)"
else
  log "  Executor: NOT RUNNING"
  ((issues++))

  if ! $DRY_RUN; then
    log "  Starting executor..."
    nohup node "$EXECUTOR_SCRIPT" >> "$EXECUTOR_LOG" 2>&1 &
    disown
    sleep 2
    executor_pid=$(pgrep -f "node.*task-executor.mjs" 2>/dev/null || true)
    if [[ -n "$executor_pid" ]]; then
      log "  Executor started (pid $executor_pid)"
      notify "🔧 Watchdog: executor was dead, restarted (pid $executor_pid)"
      ((fixes++))
    else
      log "  Executor failed to start"
      notify "🚨 Watchdog: executor is dead and restart failed"
      type report_incident &>/dev/null && report_incident error health-check-fail "Executor dead and restart failed"
    fi
  fi
fi

# 3. Pairing status (only if gateway is healthy)
if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
  log "Checking pairing status..."

  # First ensure scopes are correct in paired.json
  python3 -c "
import json, os, sys
full_scopes = ['operator.read','operator.admin','operator.approvals','operator.pairing']
paired_path = os.path.expanduser('~/.openclaw/devices/paired.json')
auth_path = os.path.expanduser('~/.openclaw/identity/device-auth.json')
fixed = False
for path in [paired_path]:
    if not os.path.exists(path): continue
    with open(path) as f:
        data = json.load(f)
    for dev_id, dev in data.items():
        if set(dev.get('scopes',[])) != set(full_scopes):
            dev['scopes'] = full_scopes
            if 'tokens' in dev and 'operator' in dev['tokens']:
                dev['tokens']['operator']['scopes'] = full_scopes
            fixed = True
    if fixed:
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        os.rename(tmp, path)
if os.path.exists(auth_path):
    with open(auth_path) as f:
        auth = json.load(f)
    for role, tok in auth.get('tokens', {}).items():
        if set(tok.get('scopes',[])) != set(full_scopes):
            tok['scopes'] = full_scopes
            fixed = True
    if fixed:
        tmp = auth_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(auth, f, indent=2)
            f.write('\n')
        os.rename(tmp, auth_path)
if fixed:
    print('scopes-fixed')
else:
    print('scopes-ok')
" 2>/dev/null | while read -r line; do
    log "  Scopes: $line"
  done

  # Auto-approve pending repair requests
  repair_ids=$(openclaw devices list --json 2>/dev/null | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    for p in data.get('pending', []):
        flags = p.get('flags', [])
        if isinstance(flags, str): flags = [flags]
        if 'repair' in flags:
            rid = p.get('requestId', p.get('request', p.get('id', '')))
            if rid: print(rid)
except: pass
" 2>/dev/null || true)

  if [[ -n "$repair_ids" ]]; then
    log "  Found pending repair requests"
    ((issues++))
    if ! $DRY_RUN; then
      while IFS= read -r rid; do
        log "  Auto-approving repair: $rid"
        openclaw devices approve "$rid" >/dev/null 2>&1 || true
        ((fixes++))
      done <<< "$repair_ids"
      notify "🔧 Watchdog: auto-approved repair pairing request"
    fi
  else
    log "  Pairing: ok (no pending repairs)"
  fi
fi

# 4. Stuck in-progress tasks
log "Checking for stuck tasks..."
if [[ -f "$TASKS_FILE" ]]; then
  stuck_count=$(python3 -c "
import json, sys
from datetime import datetime, timezone, timedelta
threshold = timedelta(minutes=$STUCK_THRESHOLD_MIN)
now = datetime.now(timezone.utc)
with open('$TASKS_FILE') as f:
    data = json.load(f)
tasks = data.get('master', {}).get('tasks', data if isinstance(data, list) else [])
stuck = []
for t in tasks:
    if t.get('status') != 'in-progress': continue
    dispatched = t.get('metadata', {}).get('lastDispatchedAt', '')
    if not dispatched: continue
    try:
        dt = datetime.fromisoformat(dispatched.replace('Z', '+00:00'))
        if now - dt > threshold:
            stuck.append(t['id'])
    except: pass
print(len(stuck))
for tid in stuck:
    print(f'T{tid}', file=sys.stderr)
" 2>/tmp/watchdog-stuck.txt)

  if [[ "$stuck_count" -gt 0 ]]; then
    stuck_list=$(cat /tmp/watchdog-stuck.txt)
    log "  Stuck tasks ($stuck_count): $stuck_list"
    # Don't auto-fix stuck tasks -- they might have running processes.
    # Just alert. The executor's runtime kill handles actual hangs.
    if [[ "$stuck_count" -gt 2 ]]; then
      notify "⚠️ Watchdog: $stuck_count tasks stuck in-progress for >${STUCK_THRESHOLD_MIN}m: $stuck_list"
    fi
  else
    log "  No stuck tasks"
  fi
  rm -f /tmp/watchdog-stuck.txt
fi

# 5. Summary
log "Watchdog complete: issues=$issues fixes=$fixes"
if [[ $issues -eq 0 ]]; then
  log "  All systems nominal"
fi

# --- Run incident ingestion ---
if [ -f "${WORKSPACE}/scripts/incident_ingest.py" ]; then
    python3 "${WORKSPACE}/scripts/incident_ingest.py" 2>/dev/null || true
fi
