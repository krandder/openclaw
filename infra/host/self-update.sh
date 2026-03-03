#!/usr/bin/env bash
# self-update.sh — Pull latest from origin/main and apply changes safely.
#
# Safe restart strategy:
#   1. git pull is safe (fast-forward only) and uses temporary autostash for local changes.
#   2. systemd unit installs + daemon-reload are always safe (no restart)
#   3. Non-critical services (watchdogs, timers, dashboard) restart immediately
#   4. Critical services (gateway, chromium) get a restart QUEUED — a flag file
#      is written and the restart happens only during a safe window:
#      - No active agent sessions (no openclaw agent processes running)
#      - Or manual trigger via: self-update.sh --restart-now
#
# Usage:
#   bash infra/host/self-update.sh           # normal: pull, install, safe restarts
#   bash infra/host/self-update.sh --restart-now   # force pending restarts immediately
#   bash infra/host/self-update.sh --check         # just check, don't pull
#
# Designed to run as a cron job (e.g., every 5 minutes).

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
SYSTEMD_DIR="${HOME}/.config/systemd/user"
UNIT_SRC="${WORKSPACE}/infra/host/systemd"
STATE_DIR="${WORKSPACE}/data/self-update"
RESTART_QUEUE="${STATE_DIR}/restart-queue.json"
LAST_RUN="${STATE_DIR}/last-run.json"

# Services that can be restarted without user impact
SAFE_TO_RESTART=(
    dashboard-watchdog.timer
    gateway-degradation-watchdog.timer
    housekeeping-instance.timer
    snapshot-link-signer-dashboard.service
    task-dashboard.service
    cloudflared-tunnel.service
)

# Services where restart = downtime. Queue these.
CRITICAL_SERVICES=(
    openclaw-gateway.service
    openclaw-chromium.service
    codex-telegram-bot.service
    claude-telegram-bot.service
    whatsapp-personal-listener.service
)

# System-level services (managed via sudo, separate from user-level)
SYSTEM_SERVICES=(
    taskcore-daemon.service
)

mkdir -p "${STATE_DIR}"

# Source incident emitter
INCIDENT_SH="${WORKSPACE}/scripts/incident.sh"
if [ -f "$INCIDENT_SH" ]; then
    # shellcheck source=../../scripts/incident.sh
    source "$INCIDENT_SH"
    export INCIDENT_SOURCE="self-update"
fi

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

# --- Check for pending restarts ---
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

    if [ "$agents_running" -gt 0 ] && [ "${1:-}" != "--restart-now" ]; then
        log "SKIP: ${agents_running} agent session(s) active. Restart queued."
        return 0
    fi

    log "Processing restart queue..."
    # Parse JSON array of service names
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

# --- Handle --restart-now ---
if [ "${1:-}" = "--restart-now" ]; then
    process_restart_queue --restart-now
    exit 0
fi

# --- Handle --check ---
if [ "${1:-}" = "--check" ]; then
    cd "$WORKSPACE"
    git fetch origin main --quiet
    if git diff --quiet HEAD origin/main; then
        log "Up to date."
    else
        log "Updates available:"
        git log --oneline HEAD..origin/main
    fi
    if [ -f "$RESTART_QUEUE" ]; then
        log "Pending restarts: $(cat "$RESTART_QUEUE")"
    fi
    exit 0
fi

# --- Main update flow ---
cd "$WORKSPACE"

# 1. Fetch and check for updates
git fetch origin main --quiet 2>/dev/null
if git diff --quiet HEAD origin/main 2>/dev/null; then
    # No changes, but still check restart queue
    process_restart_queue
    exit 0
fi

log "Updates found. Pulling..."
BEFORE=$(git rev-parse HEAD)

# 2. Pull.
#    If local changes exist, stash them first (tracked + untracked), then pop after pull.
WORKTREE_STASHED=false
if [ -n "$(git status --porcelain)" ]; then
    STASH_NAME="self-update-$(date -u +%Y%m%dT%H%M%SZ)"
    if git stash push -u -m "$STASH_NAME" >/tmp/self-update-stash.log 2>&1; then
        WORKTREE_STASHED=true
        log "Local changes stashed as '$STASH_NAME' before pull."
    else
        log "WARN: git stash failed before pull; continuing may fail if working tree is dirty."
        type report_incident &>/dev/null && report_incident warning deploy-failure \
            "git stash failed before self-update pull"
    fi
fi

if ! git pull --ff-only origin main 2>/dev/null; then
    log "FAIL: git pull --ff-only failed. Manual intervention needed."
    type report_incident &>/dev/null && report_incident error deploy-failure \
        "git pull --ff-only failed — manual intervention needed"
    exit 1
fi

if [ "$WORKTREE_STASHED" = true ]; then
    if ! git stash pop >/tmp/self-update-stash-pop.log 2>&1; then
        log "WARN: git stash pop failed after successful pull. Local changes remain stashed."
        type report_incident &>/dev/null && report_incident warning deploy-failure \
            "Self-update pulled successfully, but stash pop failed and changes were not re-applied"
    fi
fi

AFTER=$(git rev-parse HEAD)
log "Updated: ${BEFORE:0:7} -> ${AFTER:0:7}"

# 3. Find changed files
CHANGED=$(git diff --name-only "$BEFORE" "$AFTER")

# 4. If systemd units changed, install them
if echo "$CHANGED" | grep -q "^infra/host/systemd/"; then
    log "Systemd units changed. Installing..."
    for unit in "${UNIT_SRC}"/*.service "${UNIT_SRC}"/*.timer; do
        [ -f "$unit" ] || continue
        unit_name=$(basename "$unit")
        # Skip system-level services (handled in step 4b)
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
        # Skip system-level services (handled in step 4b)
        is_system=false
        for sys_svc in "${SYSTEM_SERVICES[@]}"; do
            if [ "$unit_name" = "$sys_svc" ]; then is_system=true; break; fi
        done
        $is_system && continue
        # Check if it's a critical service
        is_critical=false
        for crit in "${CRITICAL_SERVICES[@]}"; do
            if [ "$unit_name" = "$crit" ]; then
                is_critical=true
                break
            fi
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
        # Merge with existing queue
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
        log "Will restart when no agent sessions are active."
        type report_incident &>/dev/null && report_incident info deploy-failure \
            "Critical service restarts queued: ${NEEDS_CRITICAL_RESTART[*]}" \
            "Waiting for agent sessions to finish before restarting"
    fi
fi

# 4b. If system-level unit files changed, update them via sudo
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

# 5. Try to process any queued restarts
process_restart_queue

# 6. Record update
python3 -c "
import json, datetime
print(json.dumps({
    'timestamp': datetime.datetime.utcnow().isoformat() + 'Z',
    'before': '${BEFORE}',
    'after': '${AFTER}',
    'changed_files': $(echo "$CHANGED" | python3 -c "import sys,json; print(json.dumps(sys.stdin.read().strip().split('\n')))")
}, indent=2))
" > "$LAST_RUN"

log "Self-update complete."
