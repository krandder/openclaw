#!/usr/bin/env bash
# claude-claw — Run Claude Code interactively on the claw host.
#
# Sessions run inside tmux on the remote host, surviving SSH disconnects.
# Re-run the same command to reattach to a running session.
#
# Usage:
#   claude-claw                              # interactive (auto-detects slot from tmux)
#   claude-claw "fix the tests"              # start with a prompt
#   claude-claw --resume 504212e5            # partial session ID works
#   claude-claw --slot 2                     # explicitly pick a slot
#   claude-claw --slot 2 --resume abc "msg"  # all combined

set -euo pipefail

HOST="claw"
WORKDIR="/home/ubuntu/.openclaw/workspace"
SESSIONS_DIR="/home/ubuntu/.claude/projects/-home-ubuntu--openclaw-workspace"
SSH_OPTS=(-o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ConnectTimeout=15)
RECONNECT_DELAY=3
MAX_RETRIES=100

EXTRA_FLAGS=()
PROMPT=""
SLOT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --slot) SLOT="$2"; shift 2 ;;
        --*) EXTRA_FLAGS+=("$1")
             if [[ $# -gt 1 && ! "$2" == --* ]]; then
                 EXTRA_FLAGS+=("$2"); shift
             fi
             shift ;;
        *)   PROMPT="$1"; shift ;;
    esac
done

# Auto-detect slot from local tmux window index
if [[ -z "$SLOT" && -n "${TMUX:-}" ]]; then
    SLOT=$(tmux display-message -p '#{window_index}')
fi
SLOT="${SLOT:-1}"
SESSION="claw-${SLOT}"

# Resolve partial --resume / --continue IDs to full UUIDs on the remote
for i in "${!EXTRA_FLAGS[@]}"; do
    flag="${EXTRA_FLAGS[$i]}"
    if [[ "$flag" == "--resume" || "$flag" == "--continue" || "$flag" == "-r" || "$flag" == "-c" ]]; then
        next=$((i + 1))
        partial="${EXTRA_FLAGS[$next]:-}"
        # Skip if already a full UUID or empty (interactive picker)
        if [[ -n "$partial" && ! "$partial" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; then
            echo "[$SESSION] Resolving session ID prefix '$partial'..."
            full_id=$(ssh "${SSH_OPTS[@]}" "$HOST" \
                "ls $SESSIONS_DIR/*.jsonl 2>/dev/null | xargs -n1 basename | sed 's/\.jsonl$//' | grep '^${partial}' | head -1") || true
            if [[ -n "$full_id" ]]; then
                echo "[$SESSION] Resolved to $full_id"
                EXTRA_FLAGS[$next]="$full_id"
            else
                echo "[$SESSION] WARNING: No session matching '$partial' found. Passing as-is."
            fi
        fi
    fi
done

# Build the claude command to run inside the remote tmux session
CLAUDE_CMD="cd $WORKDIR && claude --dangerously-skip-permissions"
for flag in "${EXTRA_FLAGS[@]}"; do
    CLAUDE_CMD+=" $(printf '%q' "$flag")"
done
if [[ -n "$PROMPT" ]]; then
    CLAUDE_CMD+=" -p $(printf '%q' "$PROMPT")"
fi

# If extra flags or a prompt were given, we need the command to actually run,
# so kill any stale session for this slot first. Otherwise just reattach.
TMUX_SESSION=$(printf '%q' "$SESSION")
if [[ ${#EXTRA_FLAGS[@]} -gt 0 || -n "$PROMPT" ]]; then
    REMOTE_CMD="tmux kill-session -t $TMUX_SESSION 2>/dev/null; tmux new-session -s $TMUX_SESSION $(printf '%q' "$CLAUDE_CMD")"
else
    REMOTE_CMD="tmux new-session -A -s $TMUX_SESSION $(printf '%q' "$CLAUDE_CMD")"
fi

# --- reconnect loop ---
attempt=0
while true; do
    attempt=$((attempt + 1))
    echo "[$SESSION] Connecting to $HOST... (attempt $attempt)"

    set +e
    ssh -t "${SSH_OPTS[@]}" "$HOST" "$REMOTE_CMD"
    rc=$?
    set -e

    # Clean exit — user detached or claude quit normally
    if [[ $rc -eq 0 ]]; then
        echo "[$SESSION] Session ended."
        break
    fi

    if [[ $attempt -ge $MAX_RETRIES ]]; then
        echo "[$SESSION] Gave up after $MAX_RETRIES attempts."
        exit 1
    fi

    # On reconnect, just reattach to the tmux session (don't re-run the command)
    REMOTE_CMD="tmux new-session -A -s $TMUX_SESSION"

    echo "[$SESSION] Connection lost (exit $rc). Reconnecting in ${RECONNECT_DELAY}s..."
    sleep "$RECONNECT_DELAY"
done
