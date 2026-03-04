#!/usr/bin/env bash
# Watch config/secrets for changes and auto-commit to agent branch.
# Uses inotifywait to detect writes and debounces rapid edits.
set -euo pipefail

WORKSPACE="$HOME/.openclaw/workspace"
COMMIT_SCRIPT="$WORKSPACE/infra/host/agent-branch-commit.sh"
AGENT="${1:-hermes}"

# Files to watch — add more paths here as needed
WATCHED_PATHS=(
  "$WORKSPACE/openclaw-config/openclaw.json5"
  "$WORKSPACE/infra/secrets/env/secrets.env"
)

echo "agent-branch-watcher: watching ${#WATCHED_PATHS[@]} paths for agent=$AGENT"

# Verify all watched paths exist
for p in "${WATCHED_PATHS[@]}"; do
  if [[ ! -e "$p" ]]; then
    echo "WARNING: watched path does not exist: $p" >&2
  fi
done

# Use inotifywait in monitor mode; debounce and commit on each change
inotifywait -m -e close_write -e moved_to "${WATCHED_PATHS[@]}" 2>/dev/null |
while read -r dir event file; do
  # Compute relative path from workspace root
  FULL_PATH="${dir}${file}"
  REL_PATH="${FULL_PATH#$WORKSPACE/}"

  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) detected $event on $REL_PATH"

  # Debounce: wait for rapid writes to settle
  sleep 2

  # Commit the changed file to the agent branch
  "$COMMIT_SCRIPT" "$AGENT" "$REL_PATH" || echo "WARNING: commit failed for $REL_PATH" >&2
done
