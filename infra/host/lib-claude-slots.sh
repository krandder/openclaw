#!/usr/bin/env bash
# lib-claude-slots.sh — Shared slot management for claude-claw and claude-local.
#
# Source this file from your wrapper script. Before sourcing, set:
#   SLOT_HOST    — identifier for the slot map file (e.g. "claw", "local")
#   SESSIONS_DIR — remote or local path to Claude session .jsonl files
#
# After sourcing, the following are available:
#   Functions: slot_name, slot_session_id, slot_map_set, show_slot_picker,
#              parse_slot_args
#   Variables: SLOT, EXTRA_FLAGS, PROMPT, SUBCMD, SLOT_MAP

SLOT_MAP="${HOME}/.config/claude-claw/slots-${SLOT_HOST:-local}.tsv"

EXTRA_FLAGS=()
PROMPT=""
SLOT=""
SLOT_NAME=""
SUBCMD=""
RENAME_ARG=""

# --- Slot map helpers ---

slot_name() {
    local s="$1"
    [[ -f "$SLOT_MAP" ]] || return 0
    awk -v slot="$s" '$1 == slot && !/^#/ { print $3 }' "$SLOT_MAP" | tail -1
}

slot_session_id() {
    local s="$1"
    [[ -f "$SLOT_MAP" ]] || return 0
    local sid
    sid=$(awk -v slot="$s" '$1 == slot && !/^#/ { print $2 }' "$SLOT_MAP" | tail -1)
    [[ "$sid" != "-" ]] && echo "$sid"
    return 0
}

slot_created() {
    local s="$1"
    [[ -f "$SLOT_MAP" ]] || return 0
    awk -v slot="$s" '$1 == slot && !/^#/ { print $4 }' "$SLOT_MAP" | tail -1
}

slot_last_connected() {
    local s="$1"
    [[ -f "$SLOT_MAP" ]] || return 0
    awk -v slot="$s" '$1 == slot && !/^#/ { print $5 }' "$SLOT_MAP" | tail -1
}

slot_map_set() {
    local s="$1" sid="$2" name="$3" created="${4:-}" last_conn="${5:-}"
    mkdir -p "$(dirname "$SLOT_MAP")"
    # Preserve existing timestamps if not explicitly provided
    if [[ -z "$created" ]]; then
        created=$(slot_created "$s")
        [[ -z "$created" ]] && created=$(date +%s)
    fi
    [[ -z "$last_conn" ]] && last_conn=$(slot_last_connected "$s")
    if [[ -f "$SLOT_MAP" ]]; then
        grep -v "^${s}	" "$SLOT_MAP" > "${SLOT_MAP}.tmp" 2>/dev/null || true
        mv "${SLOT_MAP}.tmp" "$SLOT_MAP"
    else
        echo "# slot	session_id	name	created	last_connected" > "$SLOT_MAP"
    fi
    echo "${s}	${sid}	${name}	${created}	${last_conn}" >> "$SLOT_MAP"
}

# Update last_connected timestamp for a slot
slot_touch_connected() {
    local s="$1"
    local now
    now=$(date +%s)
    local sid name created
    sid=$(slot_session_id "$s")
    name=$(slot_name "$s")
    created=$(slot_created "$s")
    [[ -z "$name" ]] && return 0
    slot_map_set "$s" "${sid:--}" "$name" "${created:-$now}" "$now"
}

# Format epoch timestamp as relative time (e.g. "2h ago", "3d ago")
_fmt_relative_time() {
    local epoch="$1"
    [[ -z "$epoch" || "$epoch" == "-" ]] && return 0
    local now diff
    now=$(date +%s)
    diff=$((now - epoch))
    if [[ $diff -lt 60 ]]; then
        echo "just now"
    elif [[ $diff -lt 3600 ]]; then
        echo "$((diff / 60))m ago"
    elif [[ $diff -lt 86400 ]]; then
        echo "$((diff / 3600))h ago"
    elif [[ $diff -lt 604800 ]]; then
        echo "$((diff / 86400))d ago"
    else
        echo "$((diff / 604800))w ago"
    fi
}

# --- Argument parsing ---
# Call: parse_slot_args "$@"
# Sets: SUBCMD, SLOT, EXTRA_FLAGS, PROMPT
parse_slot_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            restore|kill|list)
                SUBCMD="$1"
                if [[ $# -gt 1 && "$2" =~ ^[0-9]+$ ]]; then
                    SLOT="$2"; shift
                fi
                shift ;;
            create)
                SUBCMD="$1"; shift
                if [[ $# -gt 0 && "$1" =~ ^[0-9]+$ ]]; then
                    SLOT="$1"; shift
                fi
                if [[ $# -gt 0 && ! "$1" == --* ]]; then
                    SLOT_NAME="$1"; shift
                fi
                ;;
            rename)
                SUBCMD="$1"; shift
                if [[ $# -gt 0 && "$1" =~ ^[0-9]+$ ]]; then
                    SLOT="$1"; shift
                fi
                if [[ $# -gt 0 && ! "$1" == --* ]]; then
                    RENAME_ARG="$1"; shift
                fi
                ;;
            --slot) SLOT="$2"; shift 2 ;;
            --name) SLOT_NAME="$2"; shift 2 ;;
            --*) EXTRA_FLAGS+=("$1")
                 if [[ $# -gt 1 && ! "$2" == --* ]]; then
                     EXTRA_FLAGS+=("$2"); shift
                 fi
                 shift ;;
            *)   PROMPT="$1"; shift ;;
        esac
    done
}

# --- Register a new slot ---
# Call: register_new_slot <slot_number>
# Uses SLOT_NAME if set, else defaults to "slot-N"
register_new_slot() {
    local s="$1"
    slot_map_set "$s" "-" "${SLOT_NAME:-slot-${s}}"
}

# --- Slot picker UI ---
# Call: show_slot_picker
# Requires: RUNNING_STATUS associative array (slot_num → "running"|"attached")
# Sets: SLOT, EXTRA_FLAGS (may add --resume)
show_slot_picker() {
    if [[ -f "$SLOT_MAP" ]]; then
        echo ""
        echo "Slots (${SLOT_HOST}):"
        echo ""
        declare -a KNOWN_SLOTS=()
        while IFS=$'\t' read -r mslot msid mname mcreated mlastconn; do
            [[ "$mslot" == "#"* || -z "$mslot" ]] && continue
            KNOWN_SLOTS+=("$mslot")
            status="${RUNNING_STATUS[$mslot]:-}"
            health="${HEALTH_STATUS[$mslot]:-}"
            if [[ "$status" == "attached" ]]; then
                status_label="\033[32m● attached\033[0m"
            elif [[ "$status" == "running" && "$health" == "dead" ]]; then
                status_label="\033[31m● exited\033[0m"
            elif [[ "$status" == "running" ]]; then
                status_label="\033[33m● running\033[0m"
            else
                status_label="\033[2m○ saved\033[0m"
            fi
            local age=""
            if [[ -n "$mlastconn" && "$mlastconn" != "-" ]]; then
                age="\033[2m$(_fmt_relative_time "$mlastconn")\033[0m"
            fi
            printf "  \033[1m%2s)\033[0m \033[36m%-20s\033[0m %b  %b\n" "$mslot" "$mname" "$status_label" "$age"
        done < <(sort -t$'\t' -k1 -n "$SLOT_MAP")

        # Show any running slots NOT in the map
        for rslot in "${!RUNNING_STATUS[@]}"; do
            in_map=false
            for ks in "${KNOWN_SLOTS[@]}"; do
                [[ "$ks" == "$rslot" ]] && in_map=true
            done
            if ! $in_map; then
                KNOWN_SLOTS+=("$rslot")
                status="${RUNNING_STATUS[$rslot]}"
                if [[ "$status" == "attached" ]]; then
                    status_label="\033[32m● attached\033[0m"
                else
                    status_label="\033[33m● running\033[0m"
                fi
                printf "  \033[1m%2s)\033[0m \033[2m(unmapped)\033[0m          %b\n" "$rslot" "$status_label"
            fi
        done

        echo ""
        read -rp "Slot number (or N for new): " choice
        if [[ "$choice" =~ ^[Nn] ]]; then
            read -rp "Slot number: " SLOT
            SLOT="${SLOT:-1}"
            if [[ -z "$(slot_name "$SLOT")" ]]; then
                read -rp "Slot name (default slot-${SLOT}): " new_name
                slot_map_set "$SLOT" "-" "${new_name:-slot-${SLOT}}"
            fi
        elif [[ "$choice" =~ ^[0-9]+$ ]]; then
            SLOT="$choice"
            # If not currently running, auto-resume from the map
            if [[ -z "${RUNNING_STATUS[$SLOT]:-}" ]]; then
                mapped_sid=$(slot_session_id "$SLOT")
                if [[ -n "$mapped_sid" ]]; then
                    mapped_name=$(slot_name "$SLOT")
                    echo "Resuming slot $SLOT → $mapped_name"
                    EXTRA_FLAGS+=(--resume "$mapped_sid")
                fi
            fi
        else
            echo "Invalid selection." >&2
            exit 1
        fi
    else
        echo "No slot map found at $SLOT_MAP"
        read -rp "Slot number (default 1): " SLOT
        SLOT="${SLOT:-1}"
    fi
}

# --- Slot list (non-interactive) ---
show_slot_list() {
    echo ""
    echo "Slots (${SLOT_HOST}):"
    echo ""
    if [[ -f "$SLOT_MAP" ]]; then
        sort -t$'\t' -k1 -n "$SLOT_MAP" | while IFS=$'\t' read -r mslot msid mname mcreated mlastconn; do
            [[ "$mslot" == "#"* || -z "$mslot" ]] && continue
            status="${RUNNING_STATUS[$mslot]:-}"
            health="${HEALTH_STATUS[$mslot]:-}"
            local age=""
            if [[ -n "$mlastconn" && "$mlastconn" != "-" ]]; then
                age="\033[2m$(_fmt_relative_time "$mlastconn")\033[0m"
            fi
            if [[ "$status" == "attached" ]]; then
                printf "  slot \033[1m%2s\033[0m — \033[36m%-20s\033[0m \033[32m● attached\033[0m  %b\n" "$mslot" "$mname" "$age"
            elif [[ "$status" == "running" && "$health" == "dead" ]]; then
                printf "  slot \033[1m%2s\033[0m — \033[36m%-20s\033[0m \033[31m● exited\033[0m   %b\n" "$mslot" "$mname" "$age"
            elif [[ "$status" == "running" ]]; then
                printf "  slot \033[1m%2s\033[0m — \033[36m%-20s\033[0m \033[33m● running\033[0m  %b\n" "$mslot" "$mname" "$age"
            else
                printf "  slot \033[1m%2s\033[0m — \033[36m%-20s\033[0m \033[2m○ saved\033[0m    %b\n" "$mslot" "$mname" "$age"
            fi
        done
    else
        echo "  (no slot map)"
    fi
    echo ""
}

# --- Handle restore subcommand ---
handle_restore() {
    if [[ -z "$SLOT" ]]; then
        echo "Usage: $0 restore <slot>" >&2
        exit 1
    fi
    mapped_sid=$(slot_session_id "$SLOT")
    if [[ -n "$mapped_sid" ]]; then
        mapped_name=$(slot_name "$SLOT")
        echo "Restoring slot $SLOT → $mapped_name"
        EXTRA_FLAGS+=(--resume "$mapped_sid")
    else
        echo "No saved session for slot $SLOT." >&2
        exit 1
    fi
}

# --- Update slot map after resume ---
update_slot_map_from_flags() {
    for i in "${!EXTRA_FLAGS[@]}"; do
        flag="${EXTRA_FLAGS[$i]}"
        if [[ "$flag" == "--resume" || "$flag" == "--continue" || "$flag" == "-r" || "$flag" == "-c" ]]; then
            next=$((i + 1))
            resume_sid="${EXTRA_FLAGS[$next]:-}"
            if [[ -n "$resume_sid" ]]; then
                existing_name=$(slot_name "$SLOT")
                slot_map_set "$SLOT" "$resume_sid" "${existing_name:-slot-${SLOT}}"
            fi
            break
        fi
    done
}
