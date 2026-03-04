#!/usr/bin/env bash
# workspace-init.sh — One-time migration to workspace branch model.
#
# Creates a 'workspace' branch from current HEAD, switches to it, pushes with
# upstream tracking, and disables the old self-update + agent-branch-watcher
# infrastructure.
#
# Idempotent: safe to run multiple times (skips steps that are already done).

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
SYSTEMD_DIR="${HOME}/.config/systemd/user"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] [workspace-init] $*"; }

cd "$WORKSPACE"

# --- 1. Create workspace branch ---
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")

if [ "$CURRENT_BRANCH" = "workspace" ]; then
    log "Already on workspace branch. Skipping branch creation."
else
    log "Creating workspace branch from HEAD (${CURRENT_BRANCH})..."

    # Create and switch to workspace branch
    if git show-ref --verify --quiet "refs/heads/workspace" 2>/dev/null; then
        log "Branch 'workspace' already exists locally. Switching..."
        git checkout workspace
    else
        git checkout -b workspace
    fi
fi

# --- 2. Push with upstream tracking ---
log "Pushing workspace branch to origin..."
git push -u origin workspace 2>/dev/null || {
    log "Push failed or branch already exists on remote. Setting upstream..."
    git branch --set-upstream-to=origin/workspace workspace 2>/dev/null || true
    git push origin workspace 2>/dev/null || log "WARN: push failed"
}

# --- 3. Stop old services ---
log "Stopping old services..."

# Stop agent-branch-watcher
if systemctl --user is-active agent-branch-watcher.service &>/dev/null; then
    systemctl --user stop agent-branch-watcher.service
    log "Stopped agent-branch-watcher.service"
fi
if systemctl --user is-enabled agent-branch-watcher.service &>/dev/null; then
    systemctl --user disable agent-branch-watcher.service
    log "Disabled agent-branch-watcher.service"
fi

# Stop colony-self-update
if systemctl --user is-active colony-self-update.timer &>/dev/null; then
    systemctl --user stop colony-self-update.timer
    log "Stopped colony-self-update.timer"
fi
if systemctl --user is-enabled colony-self-update.timer &>/dev/null; then
    systemctl --user disable colony-self-update.timer
    log "Disabled colony-self-update.timer"
fi
if systemctl --user is-active colony-self-update.service &>/dev/null; then
    systemctl --user stop colony-self-update.service 2>/dev/null || true
    log "Stopped colony-self-update.service"
fi

# --- 4. Install new workspace timers ---
log "Installing workspace timers..."
mkdir -p "${SYSTEMD_DIR}"

for unit in \
    workspace-autocommit.service \
    workspace-autocommit.timer \
    workspace-merge-main.service \
    workspace-merge-main.timer; do
    src="${WORKSPACE}/infra/host/systemd/${unit}"
    if [ -f "$src" ]; then
        cp "$src" "${SYSTEMD_DIR}/${unit}"
        log "Installed ${unit}"
    else
        log "WARN: ${src} not found"
    fi
done

systemctl --user daemon-reload

# Enable and start the timers
systemctl --user enable --now workspace-autocommit.timer
log "Enabled workspace-autocommit.timer"

systemctl --user enable --now workspace-merge-main.timer
log "Enabled workspace-merge-main.timer"

# --- 5. Clean up old agent worktree ---
AGENT_WORKTREE="${HOME}/.openclaw/agent-worktrees/hermes"
if [ -d "$AGENT_WORKTREE" ]; then
    log "Cleaning up old agent worktree at ${AGENT_WORKTREE}..."
    git worktree remove --force "$AGENT_WORKTREE" 2>/dev/null || {
        rm -rf "$AGENT_WORKTREE"
        git worktree prune 2>/dev/null || true
    }
    log "Removed agent worktree"
fi

# --- 6. Summary ---
log ""
log "=== Workspace branch model initialized ==="
log "  Branch: workspace"
log "  Autocommit: every 60s"
log "  Merge main: every 5 min"
log ""
log "Old services disabled:"
log "  - colony-self-update.timer"
log "  - agent-branch-watcher.service"
log ""
log "Next steps (manual):"
log "  1. Stop taskcore daemon"
log "  2. Chown data/taskcore/ to ubuntu:openclaw"
log "  3. Update taskcore-daemon.service (User=ubuntu)"
log "  4. Remove /etc/sudoers.d/taskcore-agent-spawn"
log "  5. chattr +a data/taskcore/events.jsonl"
log "  6. Start taskcore daemon"
log ""
