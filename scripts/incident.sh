#!/usr/bin/env bash
# incident.sh — Bash incident emitter (source this file).
#
# Usage:
#   source scripts/incident.sh
#   report_incident error health-check-fail "Gateway returned 502"
#   report_incident warning pairing-failure "Stuck tasks detected" "detail text"

INCIDENT_WORKSPACE="${OPENCLAW_STATE_DIR:-${HOME}/.openclaw/workspace}"
INCIDENT_DIR="${INCIDENT_WORKSPACE}/data/incidents"

report_incident() {
    local severity="${1:?severity required (critical|error|warning|info)}"
    local category="${2:?category required}"
    local summary="${3:?summary required}"
    local detail="${4:-}"
    local source="${INCIDENT_SOURCE:-${5:-$(basename "$0")}}"
    local chain_id="${INCIDENT_CHAIN_ID:-}"
    local parent_id="${INCIDENT_PARENT_ID:-}"

    local now
    now="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
    local date_part
    date_part="$(date -u +%Y-%m-%d)"
    local time_part
    time_part="$(date -u +%H%M%S)"
    local rand
    rand="$(head -c 5 /dev/urandom | od -An -tx1 | tr -d ' \n' | head -c 5)"
    local inc_id="inc_${date_part//-/}_${time_part}_${rand}"

    mkdir -p "${INCIDENT_DIR}"
    local filepath="${INCIDENT_DIR}/${date_part}.jsonl"

    # Build JSON with printf (no jq dependency)
    local detail_json="null"
    if [ -n "$detail" ]; then
        # Escape special JSON characters
        detail_json="\"$(printf '%s' "$detail" | sed 's/\\/\\\\/g; s/"/\\"/g; s/\t/\\t/g' | tr '\n' ' ')\""
    fi

    local chain_json="null"
    [ -n "$chain_id" ] && chain_json="\"$chain_id\""
    local parent_json="null"
    [ -n "$parent_id" ] && parent_json="\"$parent_id\""

    local json
    json=$(printf '{"id":"%s","ts":"%s","severity":"%s","category":"%s","source":"%s","detection":"auto","summary":"%s","detail":%s,"context":null,"chain_id":%s,"parent_id":%s,"tags":[],"resolved":false,"resolved_at":null,"resolved_by":null}' \
        "$inc_id" "$now" "$severity" "$category" "$source" \
        "$(printf '%s' "$summary" | sed 's/\\/\\\\/g; s/"/\\"/g')" \
        "$detail_json" "$chain_json" "$parent_json")

    # Atomic append
    printf '%s\n' "$json" >> "$filepath"

    echo "$inc_id"
}
