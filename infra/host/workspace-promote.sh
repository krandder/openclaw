#!/usr/bin/env bash
# workspace-promote.sh — Cherry-pick or checkout specific changes from workspace
# branch into a PR targeting main.
#
# Usage:
#   workspace-promote.sh <task-id> <file1> [file2...]    # promote specific files
#   workspace-promote.sh <task-id> --cherry-pick <sha>   # cherry-pick a commit
#
# Creates a branch promote/T<id> from origin/main, applies changes, pushes, and
# creates a PR via gh CLI.

set -euo pipefail

WORKSPACE="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_ID="${1:?Usage: workspace-promote.sh <task-id> <file1> [file2...] | --cherry-pick <sha>}"
shift

cd "$WORKSPACE"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] [promote] $*"; }

# Verify we're on workspace branch
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
if [ "$CURRENT_BRANCH" != "workspace" ]; then
    echo "ERROR: must be on workspace branch (on: ${CURRENT_BRANCH})" >&2
    exit 1
fi

PROMOTE_BRANCH="promote/T${TASK_ID}"

# Fetch latest main
git fetch origin main --quiet

# Create promote branch from origin/main
git branch -D "$PROMOTE_BRANCH" 2>/dev/null || true
git checkout -b "$PROMOTE_BRANCH" origin/main

if [ "${1:-}" = "--cherry-pick" ]; then
    SHA="${2:?Usage: workspace-promote.sh <task-id> --cherry-pick <sha>}"
    log "Cherry-picking ${SHA} onto ${PROMOTE_BRANCH}"
    if ! git cherry-pick "$SHA"; then
        echo "ERROR: cherry-pick failed. Resolve conflicts and run:" >&2
        echo "  git cherry-pick --continue && git push origin ${PROMOTE_BRANCH}" >&2
        exit 1
    fi
else
    # Checkout specific files from workspace
    FILES=("$@")
    if [ ${#FILES[@]} -eq 0 ]; then
        echo "ERROR: no files specified" >&2
        git checkout workspace
        exit 1
    fi

    log "Promoting ${#FILES[@]} file(s) from workspace to ${PROMOTE_BRANCH}"
    for f in "${FILES[@]}"; do
        git checkout workspace -- "$f" 2>/dev/null || {
            echo "WARN: $f not found on workspace branch" >&2
        }
    done

    git add -A
    if git diff --cached --quiet; then
        echo "No changes to promote." >&2
        git checkout workspace
        exit 0
    fi

    git commit -m "T${TASK_ID}: promote changes from workspace"
fi

# Push and create PR
git push -u origin "$PROMOTE_BRANCH"

PR_URL=$(gh pr create \
    --base main \
    --head "$PROMOTE_BRANCH" \
    --title "T${TASK_ID}: promote from workspace" \
    --body "Promoted from workspace branch for task T${TASK_ID}." \
    2>/dev/null || echo "")

if [ -n "$PR_URL" ]; then
    log "PR created: ${PR_URL}"
else
    log "WARN: PR creation failed — push succeeded, create PR manually"
fi

# Return to workspace branch
git checkout workspace

log "Done."
