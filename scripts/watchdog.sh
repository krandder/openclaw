#!/usr/bin/env bash
# watchdog.sh — Unified health-check watchdog with incident reporting.
#
# Runs every 2 minutes via systemd timer. Checks gateway, executor,
# stuck tasks, and scope drift. Reports incidents via incident.sh.
#
# Usage:
#   bash scripts/watchdog.sh

set -euo pipefail

WORKSPACE="${OPENCLAW_STATE_DIR:-${HOME}/.openclaw/workspace}"
SCRIPTS="${WORKSPACE}/scripts"

# Source incident emitter
# shellcheck source=incident.sh
source "${SCRIPTS}/incident.sh"
export INCIDENT_SOURCE="watchdog"

TASKS_FILE="${WORKSPACE}/.taskmaster/tasks/tasks.json"
GATEWAY_URL="${GATEWAY_URL:-http://127.0.0.1:3000}"
STUCK_THRESHOLD_SEC=$((15 * 60))  # 15 minutes

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

# --- 1. Gateway health check ---
check_gateway() {
    local http_code
    http_code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 "${GATEWAY_URL}/health" 2>/dev/null || echo "000")

    if [ "$http_code" = "200" ]; then
        log "Gateway OK (HTTP ${http_code})"
        return 0
    fi

    log "Gateway FAIL (HTTP ${http_code})"
    report_incident error health-check-fail \
        "Gateway health check failed (HTTP ${http_code})" \
        "URL: ${GATEWAY_URL}/health returned ${http_code}"

    # Auto-fix: try restart
    if systemctl --user is-active openclaw-gateway.service >/dev/null 2>&1; then
        log "Gateway is active but unhealthy — restarting"
        systemctl --user restart openclaw-gateway.service 2>/dev/null || true
    else
        log "Gateway is not active — starting"
        systemctl --user start openclaw-gateway.service 2>/dev/null || true
    fi
}

# --- 2. Task executor check ---
check_executor() {
    if pgrep -f "task-executor" >/dev/null 2>&1; then
        log "Executor OK (running)"
        return 0
    fi

    log "Executor MISSING"
    report_incident error health-check-fail \
        "Task executor not running" \
        "No process matching task-executor found"

    # Auto-fix: try restart
    systemctl --user restart openclaw-task-executor.service 2>/dev/null || true
}

# --- 3. Stuck task detection ---
check_stuck_tasks() {
    if [ ! -f "$TASKS_FILE" ]; then return 0; fi

    local now_sec
    now_sec=$(date +%s)

    # Use python3 to parse tasks.json and find stuck in-progress tasks
    python3 -c "
import json, sys
from datetime import datetime

tasks_file = '${TASKS_FILE}'
threshold = ${STUCK_THRESHOLD_SEC}
now = ${now_sec}

try:
    with open(tasks_file) as f:
        data = json.load(f)
    tasks = data if isinstance(data, list) else data.get('master', {}).get('tasks', [])
except Exception:
    sys.exit(0)

stuck = []
for t in tasks:
    if t.get('status') != 'in-progress':
        continue
    dispatched = t.get('metadata', {}).get('lastDispatchedAt')
    if not dispatched:
        continue
    try:
        dt = datetime.fromisoformat(dispatched.replace('Z', '+00:00'))
        age = now - dt.timestamp()
        if age > threshold:
            stuck.append({'id': t['id'], 'age_min': int(age / 60)})
    except Exception:
        pass

for s in stuck:
    print(json.dumps(s))
" 2>/dev/null | while read -r line; do
        local tid age_min
        tid=$(echo "$line" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
        age_min=$(echo "$line" | python3 -c "import sys,json; print(json.load(sys.stdin)['age_min'])")
        log "Stuck task: T${tid} (${age_min}min)"
        report_incident warning agent-timeout \
            "Task T${tid} stuck in-progress for ${age_min}min"
    done
}

# --- 4. Run incident ingestion ---
run_ingestion() {
    if [ -f "${SCRIPTS}/incident_ingest.py" ]; then
        python3 "${SCRIPTS}/incident_ingest.py" 2>/dev/null || true
    fi
}

# --- Main ---
log "Watchdog starting"
check_gateway
check_executor
check_stuck_tasks
run_ingestion
log "Watchdog complete"
