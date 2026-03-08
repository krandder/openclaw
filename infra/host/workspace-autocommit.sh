#!/usr/bin/env bash
# workspace-autocommit.sh — Auto-commit local changes to the workspace branch.
#
# Runs every 60s via systemd timer. Stages tracked modifications and selective
# untracked files in known directories, then commits with author attribution.
#
# Author attribution: if data/self-update/commit-author.txt exists, uses it:
#   Line 1: git author (e.g., "Hermes <hermes@futarchy.ai>")
#   Line 2: commit message (e.g., "T789: Update gateway config")
# Otherwise, commits as colony-autocommit with a generic message.

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
STATE_DIR="${WORKSPACE}/data/self-update"
LOCKFILE="${STATE_DIR}/workspace.lock"
AUTHOR_FILE="${STATE_DIR}/commit-author.txt"

mkdir -p "${STATE_DIR}"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] [autocommit] $*"; }

# Use flock to prevent concurrent git operations with workspace-merge-main.sh
exec 200>"${LOCKFILE}"
if ! flock -n 200; then
    log "SKIP: another workspace operation holds the lock"
    exit 0
fi

cd "$WORKSPACE"

# Verify we're on the workspace branch — self-heal if not
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
if [ "$CURRENT_BRANCH" != "workspace" ]; then
    log "RECOVERY: not on workspace branch (on: ${CURRENT_BRANCH}), switching back"
    git stash --include-untracked -m "autocommit-recovery-$(date -u +%s)" 2>/dev/null || true
    if ! git checkout workspace 2>/dev/null; then
        log "ERROR: failed to checkout workspace branch"
        exit 1
    fi
    git stash pop 2>/dev/null || true
    log "RECOVERY: back on workspace branch"
fi

# Stage modifications to tracked files
git add -u

# Selectively stage untracked files in known directories
KNOWN_DIRS=(
    infra/
    scripts/
    openclaw-config/
    agents/
    docs/
    team/
    data/self-update/
)

for dir in "${KNOWN_DIRS[@]}"; do
    if [ -d "${WORKSPACE}/${dir}" ]; then
        git add --ignore-errors "${dir}" 2>/dev/null || true
    fi
done

# Check if there's anything to commit
if git diff --cached --quiet; then
    exit 0
fi

# Read author attribution if available
AUTHOR="colony-autocommit <colony@futarchy.ai>"
MESSAGE="auto: $(date -u +%Y-%m-%dT%H:%M:%SZ)"

if [ -f "$AUTHOR_FILE" ]; then
    AUTHOR_LINE=$(sed -n '1p' "$AUTHOR_FILE" 2>/dev/null || echo "")
    MESSAGE_LINE=$(sed -n '2p' "$AUTHOR_FILE" 2>/dev/null || echo "")

    if [ -n "$AUTHOR_LINE" ]; then
        AUTHOR="$AUTHOR_LINE"
    fi
    if [ -n "$MESSAGE_LINE" ]; then
        MESSAGE="$MESSAGE_LINE"
    fi

    # Consume the attribution file
    rm -f "$AUTHOR_FILE"
fi

# Commit
git commit \
    --author="$AUTHOR" \
    -m "$MESSAGE" \
    --no-verify \
    2>/dev/null || {
    log "WARN: commit failed"
    exit 0
}

COMMIT=$(git rev-parse --short HEAD)
log "Committed ${COMMIT}: ${MESSAGE}"

# Push to origin (non-fatal on failure)
if ! git push origin workspace 2>/dev/null; then
    log "WARN: push failed (will retry next cycle)"
fi
