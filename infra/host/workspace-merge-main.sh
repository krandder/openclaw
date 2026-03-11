#!/usr/bin/env bash
# workspace-merge-main.sh — Merge origin/main into the workspace branch.
#
# Runs every 5 min via systemd timer. Replaces the old self-update.sh that did
# destructive `git reset --hard`. This script merges cleanly and handles
# systemd unit installs + safe service restarts.
#
# On merge conflict: aborts merge, creates a taskcore task, files an incident.

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
UNIT_SRC="${WORKSPACE}/infra/host/systemd"
STATE_DIR="${WORKSPACE}/data/self-update"
LOCKFILE="${STATE_DIR}/workspace.lock"
RESTART_QUEUE="${STATE_DIR}/restart-queue.json"
LAST_RUN="${STATE_DIR}/last-run.json"

# Services that can be restarted without user impact
SAFE_TO_RESTART=(
    fleet-watchdog.timer
    housekeeping-instance.timer
    task-dashboard.service
    dashboard-api.service
    workspace-autocommit.timer
    workspace-merge-main.timer
)

# Services where restart = downtime. Queue these.
CRITICAL_SERVICES=(
    openclaw-gateway.service
)

# System-level services (managed via sudo)
SYSTEM_SERVICES=(
    taskcore-daemon.service
)

mkdir -p "${STATE_DIR}"

# Source incident emitter
INCIDENT_SH="${WORKSPACE}/scripts/incident.sh"
if [ -f "$INCIDENT_SH" ]; then
    # shellcheck source=../../scripts/incident.sh
    source "$INCIDENT_SH"
    export INCIDENT_SOURCE="workspace-merge-main"
fi

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] [merge-main] $*"; }

# --- Process restart queue ---
process_restart_queue() {
    if [ ! -f "$RESTART_QUEUE" ]; then return 0; fi

    local queue
    queue=$(cat "$RESTART_QUEUE")
    if [ "$queue" = "[]" ] || [ -z "$queue" ]; then
        rm -f "$RESTART_QUEUE"
        return 0
    fi

    # Check if it's safe to restart critical services
    local agents_running
    agents_running=$(pgrep -fc "openclaw.*agent" 2>/dev/null || echo 0)

    if [ "$agents_running" -gt 0 ]; then
        log "SKIP: ${agents_running} agent session(s) active. Restart queued."
        return 0
    fi

    log "Processing restart queue..."
    for svc in $(echo "$queue" | python3 -c "import sys,json; [print(s) for s in json.load(sys.stdin)]" 2>/dev/null); do
        log "Restarting: ${svc}"
        if systemctl --user restart "${svc}" 2>/dev/null; then
            log "OK: ${svc}"
        else
            log "FAIL: ${svc}"
            type report_incident &>/dev/null && report_incident warning deploy-failure \
                "Failed to restart queued service: ${svc}"
        fi
    done

    rm -f "$RESTART_QUEUE"
    log "Restart queue cleared."
}


# Use flock to prevent concurrent git operations with workspace-autocommit.sh
exec 200>"${LOCKFILE}"
if ! flock -n 200; then
    log "SKIP: another workspace operation holds the lock"
    exit 0
fi

cd "$WORKSPACE"

# Verify we're on the workspace branch
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
if [ "$CURRENT_BRANCH" != "workspace" ]; then
    log "SKIP: not on workspace branch (on: ${CURRENT_BRANCH})"
    exit 0
fi

# --- Run autocommit first to ensure clean working tree ---
bash "${WORKSPACE}/infra/host/workspace-autocommit.sh" 2>/dev/null || true

# --- Fetch and check for updates ---
git fetch origin main --quiet 2>/dev/null || {
    log "WARN: git fetch failed"
    exit 0
}

# Check if origin/main has new commits not in workspace
MERGE_BASE=$(git merge-base HEAD origin/main 2>/dev/null || echo "")
ORIGIN_MAIN=$(git rev-parse origin/main 2>/dev/null || echo "")

if [ "$MERGE_BASE" = "$ORIGIN_MAIN" ]; then
    # origin/main is already an ancestor — nothing to merge
    process_restart_queue
    exit 0
fi

log "New commits on origin/main. Merging..."
BEFORE=$(git rev-parse HEAD)

# --- Merge origin/main ---
if ! git merge origin/main --no-edit 2>/tmp/workspace-merge.log; then
    MERGE_ERR=$(cat /tmp/workspace-merge.log 2>/dev/null || echo "(no output)")
    log "ERROR: merge conflict — aborting"
    git merge --abort 2>/dev/null || true

    # File incident
    type report_incident &>/dev/null && report_incident error deploy-failure \
        "Workspace merge conflict with origin/main" \
        "Merge output: ${MERGE_ERR}"

    # Create taskcore task for manual resolution
    curl -s -X POST http://127.0.0.1:18800/tasks \
        -H 'Content-Type: application/json' \
        -d "{
            \"title\": \"Resolve workspace merge conflict with origin/main\",
            \"description\": \"The workspace branch has a merge conflict with origin/main that needs manual resolution.\\n\\nMerge output:\\n${MERGE_ERR}\",
            \"metadata\": {\"priority\": \"high\", \"assignee\": \"coder\"}
        }" 2>/dev/null || true

    exit 1
fi

AFTER=$(git rev-parse HEAD)
log "Merged: ${BEFORE:0:7} -> ${AFTER:0:7}"

# --- Find changed files (between old HEAD and new HEAD) ---
CHANGED=$(git diff --name-only "$BEFORE" "$AFTER" 2>/dev/null || echo "")

# --- Install changed systemd units ---
if echo "$CHANGED" | grep -q "^infra/host/systemd/"; then
    log "Systemd units changed. Installing..."
    mkdir -p "${SYSTEMD_DIR}"

    for unit in "${UNIT_SRC}"/*.service "${UNIT_SRC}"/*.timer; do
        [ -f "$unit" ] || continue
        unit_name=$(basename "$unit")
        # Skip system-level services
        is_system=false
        for sys_svc in "${SYSTEM_SERVICES[@]}"; do
            if [ "$unit_name" = "$sys_svc" ]; then is_system=true; break; fi
        done
        $is_system && continue
        cp "$unit" "${SYSTEMD_DIR}/${unit_name}"
    done
    systemctl --user daemon-reload
    log "Daemon reloaded."

    # Determine which services need restart
    NEEDS_SAFE_RESTART=()
    NEEDS_CRITICAL_RESTART=()

    for changed_file in $(echo "$CHANGED" | grep "^infra/host/systemd/"); do
        unit_name=$(basename "$changed_file")
        is_system=false
        for sys_svc in "${SYSTEM_SERVICES[@]}"; do
            if [ "$unit_name" = "$sys_svc" ]; then is_system=true; break; fi
        done
        $is_system && continue

        is_critical=false
        for crit in "${CRITICAL_SERVICES[@]}"; do
            if [ "$unit_name" = "$crit" ]; then is_critical=true; break; fi
        done
        if $is_critical; then
            NEEDS_CRITICAL_RESTART+=("$unit_name")
        else
            NEEDS_SAFE_RESTART+=("$unit_name")
        fi
    done

    # Restart safe services immediately
    for svc in "${NEEDS_SAFE_RESTART[@]:-}"; do
        [ -z "$svc" ] && continue
        log "Restarting (safe): ${svc}"
        systemctl --user restart "${svc}" 2>/dev/null || true
    done

    # Queue critical service restarts
    if [ ${#NEEDS_CRITICAL_RESTART[@]} -gt 0 ]; then
        EXISTING="[]"
        [ -f "$RESTART_QUEUE" ] && EXISTING=$(cat "$RESTART_QUEUE")
        python3 -c "
import json, sys
existing = json.loads('${EXISTING}')
new = $(python3 -c "import json; print(json.dumps([s for s in [$(printf '"%s",' "${NEEDS_CRITICAL_RESTART[@]}")] if s]))")
merged = list(set(existing + new))
print(json.dumps(merged))
" > "$RESTART_QUEUE"
        log "QUEUED critical restarts: ${NEEDS_CRITICAL_RESTART[*]}"
        type report_incident &>/dev/null && report_incident info deploy-failure \
            "Critical service restarts queued: ${NEEDS_CRITICAL_RESTART[*]}" \
            "Waiting for agent sessions to finish before restarting"
    fi
fi

# Handle system-level unit changes
if echo "$CHANGED" | grep -q "^infra/host/systemd/"; then
    for svc in "${SYSTEM_SERVICES[@]}"; do
        unit_file="${UNIT_SRC}/${svc}"
        if echo "$CHANGED" | grep -q "^infra/host/systemd/${svc}$" && [ -f "$unit_file" ]; then
            log "System service changed: ${svc}"
            if sudo cp "$unit_file" "/etc/systemd/system/${svc}" 2>/dev/null; then
                sudo systemctl daemon-reload
                log "Restarting system service: ${svc}"
                sudo systemctl restart "${svc}" 2>/dev/null && log "OK: ${svc}" || {
                    log "FAIL: ${svc}"
                    type report_incident &>/dev/null && report_incident warning deploy-failure \
                        "Failed to restart system service: ${svc}"
                }
            else
                log "FAIL: could not copy ${svc} (sudo required)"
            fi
        fi
    done
fi


# --- Rebuild + restart taskcore if core/ code changed ---
if echo "$CHANGED" | grep -q "^core/"; then
    log "Taskcore code changed. Rebuilding dist..."
    if (cd "${WORKSPACE}/core" && npm run build 2>/dev/null); then
        log "OK: taskcore dist rebuilt"
    else
        log "WARN: taskcore dist rebuild failed (CLI may be stale)"
    fi
    log "Restarting taskcore-daemon..."
    if sudo systemctl restart taskcore-daemon 2>/dev/null; then
        log "OK: taskcore-daemon restarted"
    else
        log "FAIL: taskcore-daemon restart failed"
        type report_incident &>/dev/null && report_incident warning deploy-failure \
            "Failed to restart taskcore-daemon after code change"
    fi
fi

process_restart_queue

# --- Push workspace ---
if ! git push origin workspace 2>/dev/null; then
    log "WARN: push failed (will retry next cycle)"
fi

# --- Record update ---
python3 -c "
import json, datetime
print(json.dumps({
    'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
    'before': '${BEFORE}',
    'after': '${AFTER}',
    'changed_files': $(echo "$CHANGED" | python3 -c "import sys,json; print(json.dumps(sys.stdin.read().strip().split('\n')))" 2>/dev/null || echo '[]')
}, indent=2))
" > "$LAST_RUN"

log "Merge complete."
