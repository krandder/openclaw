#!/usr/bin/env bash
# claude-local — Run Claude Code locally with slot management.
#
# Usage:
#   claude-local                       # interactive slot picker
#   claude-local restore 2             # resume saved slot 2
#   claude-local create 5              # new session in slot 5
#   claude-local list                  # show all slots
#   claude-local "fix the tests"       # start with a prompt
#   claude-local --resume abc123       # resume a session
#   claude-local -c                    # continue most recent session

set -euo pipefail

# --- Config ---
SLOT_HOST="local"

# --- Load shared slot management ---
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib-claude-slots.sh"

parse_slot_args "$@"

# --- No running status for local (no tmux) ---
declare -A RUNNING_STATUS=()

# --- Handle subcommands ---
if [[ -n "$SUBCMD" ]]; then
    case "$SUBCMD" in
        list)
            show_slot_list
            exit 0
            ;;
        restore)
            handle_restore
            ;;
        create)
            if [[ -z "$SLOT" ]]; then
                echo "Usage: claude-local create <slot>" >&2
                exit 1
            fi
            ;;
        kill)
            echo "kill is not supported for local sessions (no tmux)." >&2
            exit 1
            ;;
    esac
fi

# --- Slot selection (interactive) ---
if [[ -z "$SLOT" && ${#EXTRA_FLAGS[@]} -eq 0 && -z "$PROMPT" ]]; then
    if [[ -f "$SLOT_MAP" ]]; then
        show_slot_picker
    else
        # No slot map, no args — just run claude directly
        exec claude --dangerously-skip-permissions
    fi
fi

# Update slot map
if [[ -n "$SLOT" ]]; then
    update_slot_map_from_flags
fi

# --- Build and exec claude ---
mapped_name=""
if [[ -n "$SLOT" ]]; then
    mapped_name=$(slot_name "$SLOT")
fi

CMD=(env)
[[ -n "$SLOT" ]] && CMD+=("CLAW_SLOT=$SLOT")
[[ -n "$mapped_name" ]] && CMD+=("CLAW_NAME=$mapped_name")
CMD+=(claude --dangerously-skip-permissions)
CMD+=("${EXTRA_FLAGS[@]}")
if [[ -n "$PROMPT" ]]; then
    CMD+=("$PROMPT")
fi

# Set terminal tab title
if [[ -n "$SLOT" ]]; then
    tab_name="local:$SLOT"
    [[ -n "$mapped_name" ]] && tab_name="$SLOT:$mapped_name"
    printf '\033]0;%s\007' "$tab_name"
fi

exec "${CMD[@]}"
