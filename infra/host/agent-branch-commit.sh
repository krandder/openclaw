#!/usr/bin/env bash
# Auto-commit workspace changes to a persistent agent branch.
# Usage: agent-branch-commit.sh <agent-id> <file1> [file2...]
#
# Copies files from the main workspace into the agent's worktree,
# commits them, and pushes the agent branch to origin.
set -euo pipefail

AGENT="${1:?Usage: agent-branch-commit.sh <agent-id> <file1> [file2...]}"
shift

WORKSPACE="$HOME/.openclaw/workspace"
WORKTREE="$HOME/.openclaw/agent-worktrees/$AGENT"
BRANCH="agent/$AGENT"

if [[ ! -d "$WORKTREE" ]]; then
  echo "ERROR: worktree not found at $WORKTREE" >&2
  exit 1
fi

if [[ $# -eq 0 ]]; then
  echo "ERROR: no files specified" >&2
  exit 1
fi

# Copy each file from workspace to worktree
for f in "$@"; do
  src="$WORKSPACE/$f"
  dst="$WORKTREE/$f"
  if [[ ! -f "$src" ]]; then
    echo "WARNING: $src does not exist, skipping" >&2
    continue
  fi
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
done

# Commit and push from the worktree
cd "$WORKTREE"
git add -A

if git diff --cached --quiet; then
  echo "No changes to commit on $BRANCH"
  exit 0
fi

FILELIST=$(printf '%s ' "$@")
git commit -m "auto: $(date -u +%Y-%m-%dT%H:%M:%SZ) — ${FILELIST% }"
git push origin "$BRANCH"
echo "Committed and pushed to $BRANCH"
