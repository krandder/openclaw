#!/usr/bin/env bash
# claude-claw — Run Claude Code interactively on the claw host.
#
# Sessions run inside tmux on the remote host, surviving SSH disconnects.
# Re-run the same command to reattach to a running session.
#
# Usage:
#   claude-claw                              # interactive slot picker
#   claude-claw restore 2                    # resume saved slot 2
#   claude-claw create 14                    # new session in slot 14
#   claude-claw kill 3                       # kill running slot 3
#   claude-claw rename 14 telegram           # rename slot 14
#   claude-claw list                         # show all slots (no attach)
#   claude-claw "fix the tests"              # start with a prompt
#   claude-claw --resume 504212e5            # partial session ID works
#   claude-claw --slot 2                     # explicitly pick a slot
#   claude-claw --slot 19 --name my-project  # new slot with name
#   claude-claw create 19 my-project        # same, subcommand form
#   claude-claw --slot 2 --resume abc "msg"  # all combined

set -euo pipefail

# --- Config ---
SLOT_HOST="claw"
HOST="claw"
WORKDIR="/home/ubuntu/.openclaw/workspace"
SESSIONS_DIR="/home/ubuntu/.claude/projects/-home-ubuntu--openclaw-workspace"
SESSIONS_ROOT="/home/ubuntu/.claude/projects"
SSH_OPTS=(-o ServerAliveInterval=5 -o ServerAliveCountMax=2 -o ConnectTimeout=10)
RECONNECT_DELAY=3
MAX_RETRIES=100

# --- Load shared slot management ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib-claude-slots.sh"

parse_slot_args "$@"

# --- Fetch running tmux sessions, health, and sync pane titles ---
fetch_running_status() {
    declare -gA RUNNING_STATUS=()
    declare -gA HEALTH_STATUS=()
    local tmux_info
    tmux_info=$(ssh "${SSH_OPTS[@]}" "$HOST" \
        'tmux list-panes -a -F "#{session_name} #{session_attached} #{pane_title} #{pane_current_command}" 2>/dev/null | grep "^claw-"' \
    ) || true
    if [[ -n "$tmux_info" ]]; then
        while IFS=' ' read -r sname sattached ptitle pcmd; do
            local snum="${sname#claw-}"
            if [[ "$sattached" -gt 0 ]]; then
                RUNNING_STATUS[$snum]="attached"
            else
                RUNNING_STATUS[$snum]="running"
            fi
            # Health: if pane command is bash/zsh, claude has exited
            if [[ "$pcmd" == "bash" || "$pcmd" == "zsh" || "$pcmd" == "sh" ]]; then
                HEALTH_STATUS[$snum]="dead"
            else
                HEALTH_STATUS[$snum]="alive"
            fi
            # Sync remote pane title (set by /rename) back to slot map
            if [[ -n "$ptitle" && "$ptitle" != "~" && "$ptitle" != "bash" ]]; then
                local current_name
                current_name=$(slot_name "$snum")
                if [[ "$current_name" != "$ptitle" ]]; then
                    local current_sid
                    current_sid=$(slot_session_id "$snum")
                    slot_map_set "$snum" "${current_sid:--}" "$ptitle"
                fi
            fi
        done <<< "$tmux_info"
    fi
}

# --- Handle subcommands ---
if [[ -n "$SUBCMD" ]]; then
    case "$SUBCMD" in
        list)
            fetch_running_status
            show_slot_list
            exit 0
            ;;
        restore)
            handle_restore
            SESSION="claw-${SLOT}"
            ;;
        create)
            if [[ -z "$SLOT" ]]; then
                echo "Usage: claude-claw create <slot> [name]" >&2
                exit 1
            fi
            if [[ -z "$(slot_name "$SLOT")" ]]; then
                register_new_slot "$SLOT"
            fi
            SESSION="claw-${SLOT}"
            ;;
        kill)
            if [[ -z "$SLOT" ]]; then
                echo "Usage: claude-claw kill <slot>" >&2
                exit 1
            fi
            echo "Killing slot $SLOT..."
            ssh "${SSH_OPTS[@]}" "$HOST" "tmux kill-session -t claw-${SLOT} 2>/dev/null" || true
            echo "Slot $SLOT killed."
            exit 0
            ;;
        rename)
            if [[ -z "$SLOT" || -z "$RENAME_ARG" ]]; then
                echo "Usage: claude-claw rename <slot> <name>" >&2
                exit 1
            fi
            existing_sid=$(slot_session_id "$SLOT")
            slot_map_set "$SLOT" "${existing_sid:--}" "$RENAME_ARG"
            echo "Slot $SLOT renamed to '$RENAME_ARG'."
            exit 0
            ;;
    esac
fi

# --- Slot selection (interactive) ---
if [[ -z "$SLOT" && ${#EXTRA_FLAGS[@]} -eq 0 && -z "$PROMPT" ]]; then
    echo "Fetching slots from $HOST..."
    fetch_running_status
    show_slot_picker
    SESSION="claw-${SLOT}"
else
    # Non-interactive: resolve slot from pane registry or --slot flag
    if [[ -z "$SLOT" ]]; then
        SLOT_REGISTRY="${HOME}/.config/claude-claw/pane-slots"
        PANE_ID=""
        if [[ -n "${TMUX:-}" ]]; then
            PANE_ID=$(tmux display-message -p '#{session_name}-w#{window_index}-p#{pane_index}')
        elif [[ -n "${ITERM_SESSION_ID:-}" ]]; then
            PANE_ID="iterm-${ITERM_SESSION_ID}"
        elif [[ -n "${TERM_SESSION_ID:-}" ]]; then
            PANE_ID="term-${TERM_SESSION_ID}"
        else
            PANE_ID="tty-$(tty 2>/dev/null | tr '/' '-')"
        fi

        if [[ -n "$PANE_ID" && -f "$SLOT_REGISTRY" ]]; then
            SLOT=$(grep "^${PANE_ID}=" "$SLOT_REGISTRY" 2>/dev/null | tail -1 | cut -d= -f2) || true
        fi
        SLOT="${SLOT:-$PANE_ID}"
    fi

    # Register pane → slot mapping
    if [[ -n "${PANE_ID:-}" ]]; then
        SLOT_REGISTRY="${HOME}/.config/claude-claw/pane-slots"
        mkdir -p "$(dirname "$SLOT_REGISTRY")"
        if [[ -f "$SLOT_REGISTRY" ]]; then
            grep -v "^${PANE_ID}=" "$SLOT_REGISTRY" > "${SLOT_REGISTRY}.tmp" 2>/dev/null || true
            mv "${SLOT_REGISTRY}.tmp" "$SLOT_REGISTRY"
        fi
        echo "${PANE_ID}=${SLOT}" >> "$SLOT_REGISTRY"
    fi

    SLOT="${SLOT:-1}"
    SESSION="claw-${SLOT}"
fi

# --- Auto-register unknown slots ---
if [[ -z "$(slot_name "$SLOT")" ]]; then
    register_new_slot "$SLOT"
fi

# --- Resolve partial --resume / --continue IDs to full UUIDs on the remote ---
for i in "${!EXTRA_FLAGS[@]}"; do
    flag="${EXTRA_FLAGS[$i]}"
    if [[ "$flag" == "--resume" || "$flag" == "--continue" || "$flag" == "-r" || "$flag" == "-c" ]]; then
        next=$((i + 1))
        partial="${EXTRA_FLAGS[$next]:-}"
        if [[ -n "$partial" && ! "$partial" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; then
            echo "[$SESSION] Resolving session ID prefix '$partial'..."
            full_id=$(ssh "${SSH_OPTS[@]}" "$HOST" \
                "ls $SESSIONS_DIR/*.jsonl 2>/dev/null | xargs -n1 basename | sed 's/\\.jsonl$//' | grep '^${partial}' | head -1") || true
            if [[ -z "$full_id" ]]; then
                full_id=$(ssh "${SSH_OPTS[@]}" "$HOST" \
                    "find $SESSIONS_ROOT -mindepth 2 -maxdepth 2 -type f -name '*.jsonl' 2>/dev/null | xargs -n1 basename | sed 's/\\.jsonl$//' | grep '^${partial}' | grep -v '^agent-' | head -1") || true
            fi
            if [[ -n "$full_id" ]]; then
                echo "[$SESSION] Resolved to $full_id"
                EXTRA_FLAGS[$next]="$full_id"
            else
                echo "[$SESSION] WARNING: No session matching '$partial' found. Passing as-is."
            fi
        fi
    fi
done

# Only set titles on the specific session (not globally) and throttle updates
# to avoid iTerm2 blue-dot notifications on every status-interval refresh.
TMUX_TITLE_SETUP="tmux set -s set-titles on 2>/dev/null; tmux set -s set-titles-string '#{session_name}: #{pane_title}' 2>/dev/null; tmux set -s status-interval 3600 2>/dev/null"

# Build the claude command to run inside the remote tmux session
mapped_name=$(slot_name "$SLOT")
CLAUDE_CMD="cd $WORKDIR && CLAW_SLOT=$(printf '%q' "$SLOT") CLAW_NAME=$(printf '%q' "${mapped_name:-slot-${SLOT}}") claude --dangerously-skip-permissions"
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
    REMOTE_CMD="${TMUX_TITLE_SETUP}; tmux kill-session -t $TMUX_SESSION 2>/dev/null; tmux new-session -s $TMUX_SESSION $(printf '%q' "$CLAUDE_CMD")"
else
    REMOTE_CMD="${TMUX_TITLE_SETUP}; tmux new-session -A -s $TMUX_SESSION $(printf '%q' "$CLAUDE_CMD")"
fi

# Update slot map
update_slot_map_from_flags

# --- Auto-rename: send /rename to Claude if the session doesn't already have the right name ---
# Only when starting a new Claude process (not reattaching to existing tmux).
NEEDS_RENAME=false
if [[ -n "$mapped_name" && ( ${#EXTRA_FLAGS[@]} -gt 0 || -n "$PROMPT" ) ]]; then
    # New session being launched — check if pane title already matches
    current_title=$(ssh "${SSH_OPTS[@]}" "$HOST" \
        "tmux display-message -t $TMUX_SESSION -p '#{pane_title}' 2>/dev/null" \
    ) || true
    if [[ "$current_title" != "$mapped_name" ]]; then
        NEEDS_RENAME=true
    fi
fi

# --- Record connection time ---
slot_touch_connected "$SLOT"

# --- reconnect loop ---
tab_name="$SESSION"
[[ -n "$mapped_name" ]] && tab_name="$SLOT:$mapped_name"
printf '\033]0;%s\007' "$tab_name"

attempt=0
while true; do
    attempt=$((attempt + 1))
    echo "[$SESSION] Connecting to $HOST... (attempt $attempt)"

    # Send /rename after Claude loads (only on first attempt, only if needed)
    if [[ "$attempt" -eq 1 && "$NEEDS_RENAME" == true ]]; then
        (
            sleep 5
            ssh "${SSH_OPTS[@]}" "$HOST" \
                "tmux send-keys -t $(printf '%q' "$SESSION") '/rename $(printf '%q' "$mapped_name")' Enter" \
                2>/dev/null
        ) &
        RENAME_PID=$!
    fi

    set +e
    ssh -t "${SSH_OPTS[@]}" "$HOST" "$REMOTE_CMD"
    rc=$?
    set -e

    # Clean up background rename if still running
    [[ -n "${RENAME_PID:-}" ]] && kill "$RENAME_PID" 2>/dev/null || true
    unset RENAME_PID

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
    REMOTE_CMD="${TMUX_TITLE_SETUP}; tmux new-session -A -s $TMUX_SESSION"

    echo "[$SESSION] Connection lost (exit $rc). Reconnecting in ${RECONNECT_DELAY}s..."
    sleep "$RECONNECT_DELAY"
done
