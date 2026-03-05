#!/usr/bin/env bash
# watchdog.sh -- Health monitor for OpenClaw colony services.
#
# Checks: gateway health, executor process, pairing status, stuck tasks.
# Auto-fixes: restarts crashed services, approves repair pairing, resets
# stuck in-progress tasks.
#
# Designed to run as a systemd timer (every 2 minutes).
# Logs to ~/.openclaw/workspace/logs/watchdog.log
#
# Usage: watchdog.sh [--dry-run] [--verbose]

set -euo pipefail

WORKSPACE="${OPENCLAW_STATE_DIR:-$HOME/.openclaw/workspace}"
TASKS_FILE="$WORKSPACE/data/task-dashboard/state.json"
LOG_FILE="$WORKSPACE/logs/watchdog.log"
KAS_DM_TARGET="1129753305"
STATUS_UPDATES_TARGET="-5270769777"
HEALTH_URL="http://127.0.0.1:18789/__openclaw__/canvas/"
EXECUTOR_SERVICE="${OPENCLAW_EXECUTOR_SERVICE:-taskcore-daemon.service}"
EXECUTOR_SYSTEM_LEVEL="${OPENCLAW_EXECUTOR_SYSTEM_LEVEL:-true}"  # true = system-level service (sudo systemctl)
DASHBOARD_SERVICE="${OPENCLAW_DASHBOARD_SERVICE:-task-dashboard.service}"
GATEWAY_STARTUP_GRACE_SEC="${GATEWAY_STARTUP_GRACE_SEC:-30}"  # skip restart if gateway started < N sec ago
STUCK_THRESHOLD_MIN=15  # tasks in-progress longer than this are stuck
HUMAN_REVIEW_SLO_SEC=$((4 * 60 * 60))
SLO_ALERT_STATE_FILE="$WORKSPACE/data/watchdog-slo-alert-state.json"
RECOVERY_GUARD_SCRIPT="$WORKSPACE/scripts/recovery_guard.py"
RECOVERY_AUDIT_SINK_SCRIPT="$WORKSPACE/scripts/recovery_audit_sink.py"
RECOVERY_AUDIT_TASK_ID="${RECOVERY_AUDIT_TASK_ID:-636}"
RECOVERY_AUDIT_TASK_LOG="${RECOVERY_AUDIT_TASK_LOG:-$WORKSPACE/logs/task-log.md}"

TELEGRAM_SLA_STATE_FILE="${TELEGRAM_SLA_STATE_FILE:-$WORKSPACE/data/watchdog-telegram-sla-state.json}"
TELEGRAM_SLA_WARN_MS="${TELEGRAM_SLA_WARN_MS:-5000}"
TELEGRAM_SLA_TIMEOUT_SEC="${TELEGRAM_SLA_TIMEOUT_SEC:-6}"
TELEGRAM_STALE_SOCKET_WINDOW_SEC="${TELEGRAM_STALE_SOCKET_WINDOW_SEC:-900}"
TELEGRAM_STALE_SOCKET_BREACH_COUNT="${TELEGRAM_STALE_SOCKET_BREACH_COUNT:-3}"
TELEGRAM_POLL_ACTIVITY_IDLE_SEC="${TELEGRAM_POLL_ACTIVITY_IDLE_SEC:-900}"
TELEGRAM_POLL_ACTIVITY_BREACH_COUNT="${TELEGRAM_POLL_ACTIVITY_BREACH_COUNT:-2}"

DRY_RUN=false
VERBOSE=false

# Source incident emitter
INCIDENT_SH="${WORKSPACE}/scripts/incident.sh"
if [ -f "$INCIDENT_SH" ]; then
    source "$INCIDENT_SH"
    export INCIDENT_SOURCE="watchdog"
fi

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --verbose) VERBOSE=true ;;
  esac
done

# --- Helpers ---

# executor_systemctl <args...> — route to sudo systemctl or systemctl --user
executor_systemctl() {
  if [[ "$EXECUTOR_SYSTEM_LEVEL" == "true" ]]; then
    sudo systemctl "$@"
  else
    systemctl --user "$@"
  fi
}

log() {
  local ts
  ts=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
  echo "[$ts] $1" >> "$LOG_FILE"
  if $VERBOSE; then
    echo "[$ts] $1"
  fi
}

recovery_audit_required() {
  local action_class="$1"
  local detector="$2"
  local phase="$3"
  local summary="$4"
  local detail="${5:-}"
  local severity="${6:-info}"

  if [[ ! -f "$RECOVERY_AUDIT_SINK_SCRIPT" ]]; then
    log "  FAIL-CLOSED recovery_audit missing sink script: $RECOVERY_AUDIT_SINK_SCRIPT"
    type report_incident &>/dev/null && report_incident error health-check-fail "Recovery audit sink missing: $action_class"
    return 1
  fi

  local audit_out
  if ! audit_out=$(python3 "$RECOVERY_AUDIT_SINK_SCRIPT" \
      --task-id "$RECOVERY_AUDIT_TASK_ID" \
      --action-class "$action_class" \
      --detector "$detector" \
      --phase "$phase" \
      --status "in-progress" \
      --severity "$severity" \
      --summary "$summary" \
      --detail "$detail" \
      --task-log-path "$RECOVERY_AUDIT_TASK_LOG" \
      --source "watchdog" 2>&1); then
    log "  FAIL-CLOSED recovery_audit action=${action_class} detector=${detector} phase=${phase} output=${audit_out}"
    type report_incident &>/dev/null && report_incident error health-check-fail "Recovery audit failed: action=${action_class} detector=${detector} phase=${phase}" "$audit_out"
    return 1
  fi

  log "  recovery_audit ok action=${action_class} detector=${detector} phase=${phase}"
  return 0
}

RECOVERY_GUARD_STATE_FILE="${RECOVERY_GUARD_STATE_FILE:-$WORKSPACE/data/recovery/watchdog-recovery-state.json}"
RECOVERY_ACTIONS_LOG="${RECOVERY_ACTIONS_LOG:-$WORKSPACE/data/recovery/watchdog-actions.jsonl}"
RECOVERY_GUARD_DEFAULT_COOLDOWN_SEC="${RECOVERY_GUARD_DEFAULT_COOLDOWN_SEC:-120}"
RECOVERY_GUARD_DEFAULT_RETRY_BUDGET="${RECOVERY_GUARD_DEFAULT_RETRY_BUDGET:-6}"
RECOVERY_GUARD_DEFAULT_OPEN_SEC="${RECOVERY_GUARD_DEFAULT_OPEN_SEC:-1200}"
RECOVERY_GUARD_DEFAULT_FAILURE_THRESHOLD="${RECOVERY_GUARD_DEFAULT_FAILURE_THRESHOLD:-2}"
RECOVERY_GUARD_DEFAULT_FAILURE_WINDOW_SEC="${RECOVERY_GUARD_DEFAULT_FAILURE_WINDOW_SEC:-900}"
RECOVERY_GUARD_DEFAULT_ATTEMPT_THRESHOLD="${RECOVERY_GUARD_DEFAULT_ATTEMPT_THRESHOLD:-3}"
RECOVERY_GUARD_DEFAULT_ATTEMPT_WINDOW_SEC="${RECOVERY_GUARD_DEFAULT_ATTEMPT_WINDOW_SEC:-1800}"
RECOVERY_GUARD_DEFAULT_MIN_SUCCESS_RATE="${RECOVERY_GUARD_DEFAULT_MIN_SUCCESS_RATE:-0.5}"

RECOVERY_GUARD_LAST_REASON=""
RECOVERY_GUARD_LAST_STATE=""
RECOVERY_GUARD_LAST_JSON=""
RECOVERY_GUARD_ARGS=()

build_recovery_guard_args() {
  local action_class="$1"
  local cooldown="$RECOVERY_GUARD_DEFAULT_COOLDOWN_SEC"
  local retry_budget="$RECOVERY_GUARD_DEFAULT_RETRY_BUDGET"
  local open_sec="$RECOVERY_GUARD_DEFAULT_OPEN_SEC"
  local failure_threshold="$RECOVERY_GUARD_DEFAULT_FAILURE_THRESHOLD"
  local failure_window_sec="$RECOVERY_GUARD_DEFAULT_FAILURE_WINDOW_SEC"
  local attempt_threshold="$RECOVERY_GUARD_DEFAULT_ATTEMPT_THRESHOLD"
  local attempt_window_sec="$RECOVERY_GUARD_DEFAULT_ATTEMPT_WINDOW_SEC"
  local min_success_rate="$RECOVERY_GUARD_DEFAULT_MIN_SUCCESS_RATE"

  case "$action_class" in
    gateway-restart)
      cooldown="${RECOVERY_GUARD_GATEWAY_COOLDOWN_SEC:-$cooldown}"
      retry_budget="${RECOVERY_GUARD_GATEWAY_RETRY_BUDGET:-$retry_budget}"
      open_sec="${RECOVERY_GUARD_GATEWAY_OPEN_SEC:-$open_sec}"
      failure_threshold="${RECOVERY_GUARD_GATEWAY_FAILURE_THRESHOLD:-$failure_threshold}"
      ;;
    executor-restart)
      cooldown="${RECOVERY_GUARD_EXECUTOR_COOLDOWN_SEC:-$cooldown}"
      retry_budget="${RECOVERY_GUARD_EXECUTOR_RETRY_BUDGET:-$retry_budget}"
      open_sec="${RECOVERY_GUARD_EXECUTOR_OPEN_SEC:-$open_sec}"
      failure_threshold="${RECOVERY_GUARD_EXECUTOR_FAILURE_THRESHOLD:-$failure_threshold}"
      ;;
    exporter-restart)
      cooldown="${RECOVERY_GUARD_EXPORTER_COOLDOWN_SEC:-$cooldown}"
      retry_budget="${RECOVERY_GUARD_EXPORTER_RETRY_BUDGET:-$retry_budget}"
      open_sec="${RECOVERY_GUARD_EXPORTER_OPEN_SEC:-$open_sec}"
      failure_threshold="${RECOVERY_GUARD_EXPORTER_FAILURE_THRESHOLD:-$failure_threshold}"
      ;;
  esac

  RECOVERY_GUARD_ARGS=(
    --action-class "$action_class"
    --state-file "$RECOVERY_GUARD_STATE_FILE"
    --cooldown-sec "$cooldown"
    --retry-budget "$retry_budget"
    --open-sec "$open_sec"
    --failure-threshold "$failure_threshold"
    --failure-window-sec "$failure_window_sec"
    --attempt-threshold "$attempt_threshold"
    --attempt-window-sec "$attempt_window_sec"
    --min-success-rate "$min_success_rate"
    --execution-affecting auto
  )
}

append_recovery_action_log() {
  local action_class="$1"
  local detector="$2"
  local phase="$3"
  local payload="$4"

  python3 - "$RECOVERY_ACTIONS_LOG" "$action_class" "$detector" "$phase" "$payload" <<'PY' >/dev/null 2>&1 || return 1
import json
import os
import sys
from datetime import datetime, timezone

path, action_class, detector, phase, payload_raw = sys.argv[1:]
os.makedirs(os.path.dirname(path), exist_ok=True)
try:
    payload = json.loads(payload_raw)
except Exception:
    payload = {"raw": payload_raw}
row = {
    "ts": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    "actionClass": action_class,
    "detector": detector,
    "phase": phase,
    "payload": payload,
}
with open(path, "a", encoding="utf-8") as f:
    f.write(json.dumps(row) + "\n")
PY
}

extract_guard_fields() {
  local guard_json="$1"
  python3 - "$guard_json" <<'PY'
import json
import sys
obj = json.loads(sys.argv[1])
allow = bool(obj.get("allow"))
reason = str(obj.get("reason") or "unknown")
state_after = str(obj.get("stateAfter") or obj.get("state") or "unknown")
print(("true" if allow else "false") + "\t" + reason + "\t" + state_after)
PY
}

recovery_guard_decide() {
  local action_class="$1"
  local detector="$2"
  local _summary="$3"

  RECOVERY_GUARD_LAST_REASON=""
  RECOVERY_GUARD_LAST_STATE=""
  RECOVERY_GUARD_LAST_JSON=""

  if [[ ! -f "$RECOVERY_GUARD_SCRIPT" ]]; then
    local payload='{"allow":false,"reason":"guard_missing","stateAfter":"UNKNOWN"}'
    append_recovery_action_log "$action_class" "$detector" "decide" "$payload" || true
    type report_incident &>/dev/null && report_incident error health-check-fail "Recovery guard missing for ${action_class}"
    log "  FAIL-CLOSED recovery_guard missing script: $RECOVERY_GUARD_SCRIPT"
    RECOVERY_GUARD_LAST_REASON="guard_missing"
    RECOVERY_GUARD_LAST_STATE="UNKNOWN"
    RECOVERY_GUARD_LAST_JSON="$payload"
    return 1
  fi

  build_recovery_guard_args "$action_class"

  local guard_out
  if ! guard_out=$(python3 "$RECOVERY_GUARD_SCRIPT" decide "${RECOVERY_GUARD_ARGS[@]}" 2>&1); then
    local payload
    payload=$(python3 - "$guard_out" <<'PY'
import json
import sys
print(json.dumps({"allow": False, "reason": "guard_error", "stateAfter": "UNKNOWN", "error": sys.argv[1]}))
PY
)
    append_recovery_action_log "$action_class" "$detector" "decide" "$payload" || true
    type report_incident &>/dev/null && report_incident error health-check-fail "Recovery guard decide failed for ${action_class}" "$guard_out"
    log "  FAIL-CLOSED recovery_guard decide action=${action_class} detector=${detector} output=${guard_out}"
    RECOVERY_GUARD_LAST_REASON="guard_error"
    RECOVERY_GUARD_LAST_STATE="UNKNOWN"
    RECOVERY_GUARD_LAST_JSON="$payload"
    return 1
  fi

  append_recovery_action_log "$action_class" "$detector" "decide" "$guard_out" || true

  local fields
  fields=$(extract_guard_fields "$guard_out")
  local allow reason state_after
  IFS=$'\t' read -r allow reason state_after <<< "$fields"

  RECOVERY_GUARD_LAST_REASON="$reason"
  RECOVERY_GUARD_LAST_STATE="$state_after"
  RECOVERY_GUARD_LAST_JSON="$guard_out"

  if [[ "$allow" == "true" ]]; then
    type report_incident &>/dev/null && report_incident info health-check-fail "Recovery guard allow: ${action_class}" "detector=${detector} reason=${reason} state=${state_after}"
    return 0
  fi

  type report_incident &>/dev/null && report_incident warning health-check-fail "Recovery guard blocked: ${action_class}" "detector=${detector} reason=${reason} state=${state_after}"
  return 1
}

recovery_guard_record() {
  local action_class="$1"
  local detector="$2"
  local result="$3"
  local detail="${4:-}"

  if [[ ! -f "$RECOVERY_GUARD_SCRIPT" ]]; then
    log "  recovery_guard record skipped (missing script) action=${action_class} result=${result}"
    return 1
  fi

  build_recovery_guard_args "$action_class"

  local record_out
  if ! record_out=$(python3 "$RECOVERY_GUARD_SCRIPT" record "${RECOVERY_GUARD_ARGS[@]}" --result "$result" 2>&1); then
    type report_incident &>/dev/null && report_incident error health-check-fail "Recovery guard record failed for ${action_class}" "$record_out"
    append_recovery_action_log "$action_class" "$detector" "record" "{\"result\":\"${result}\",\"reason\":\"guard_record_error\"}" || true
    log "  recovery_guard record failed action=${action_class} result=${result} output=${record_out}"
    return 1
  fi

  append_recovery_action_log "$action_class" "$detector" "record" "$record_out" || true

  if [[ "$result" == "failure" ]]; then
    type report_incident &>/dev/null && report_incident warning health-check-fail "Recovery action failed: ${action_class}" "$detail"
  else
    type report_incident &>/dev/null && report_incident info health-check-fail "Recovery action succeeded: ${action_class}" "$detail"
  fi
  return 0
}

notify_group() {
  if $DRY_RUN; then
    log "DRY-RUN notify-group ($1): $2"
    return
  fi
  openclaw message send \
    --channel telegram \
    --target "$1" \
    --message "$2" >/dev/null 2>&1 || true
}

notify_status_updates() {
  notify_group "$STATUS_UPDATES_TARGET" "$1"
}

notify_kas_dm() {
  notify_group "$KAS_DM_TARGET" "$1"
}

# Urgent alerts: notify status-updates group only.
notify_urgent_restart() {
  notify_status_updates "$1"
}

# --- Checks ---

issues=0
fixes=0

# 1. Gateway health
log "Checking gateway health..."
if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
  log "  Gateway: healthy"
else
  log "  Gateway: UNHEALTHY"
  issues=$((issues + 1))

  if ! $DRY_RUN; then
    # Startup grace: skip restart if gateway recently started (still booting)
    gw_active_us=$(systemctl --user show -p ActiveEnterTimestampMonotonic openclaw-gateway.service --value 2>/dev/null || echo 0)
    now_mono_us=$(awk '{printf "%.0f\n", $1 * 1000000}' /proc/uptime 2>/dev/null || echo 0)
    gw_age_sec=$(( (now_mono_us - gw_active_us) / 1000000 ))

    if (( gw_age_sec >= 0 && gw_age_sec < GATEWAY_STARTUP_GRACE_SEC )); then
      log "  Gateway started ${gw_age_sec}s ago (grace=${GATEWAY_STARTUP_GRACE_SEC}s) — skipping restart"
    else
    # Exponential backoff: increase cooldown based on consecutive failures
    gw_consecutive_failures=$(python3 -c "
import json
try:
    s = json.load(open('${RECOVERY_GUARD_STATE_FILE}'))
    a = s.get('actions', {}).get('gateway-restart', {})
    fails, succs = a.get('failures', []), a.get('successes', [])
    last_success = max(succs) if succs else 0
    print(sum(1 for f in fails if f > last_success))
except: print(0)
" 2>/dev/null || echo 0)
    backoff_exp=$((gw_consecutive_failures > 4 ? 4 : gw_consecutive_failures))
    RECOVERY_GUARD_GATEWAY_COOLDOWN_SEC=$(( 120 * (1 << backoff_exp) ))
    if (( RECOVERY_GUARD_GATEWAY_COOLDOWN_SEC > 1200 )); then RECOVERY_GUARD_GATEWAY_COOLDOWN_SEC=1200; fi
    log "  Backoff: ${gw_consecutive_failures} consecutive failure(s), cooldown=${RECOVERY_GUARD_GATEWAY_COOLDOWN_SEC}s"

    if recovery_guard_decide "gateway-restart" "gateway-health" "gateway health probe failed"; then
      if recovery_audit_required \
        "gateway-restart" \
        "gateway-health" \
        "attempt" \
        "watchdog auto-restart gateway" \
        "guard allow reason=${RECOVERY_GUARD_LAST_REASON}; gateway health probe failed" \
        "warning"; then
        log "  Attempting gateway restart via systemd..."
        systemctl --user restart openclaw-gateway.service 2>/dev/null || true
        sleep 5

        if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
          log "  Gateway recovered after restart"
          recovery_guard_record "gateway-restart" "gateway-health" "success" "gateway recovered after restart" || true
          if recovery_audit_required "gateway-restart" "gateway-health" "success" "watchdog gateway restart recovered service" "state=${RECOVERY_GUARD_LAST_STATE}" "info"; then
            notify_urgent_restart "🔧 Watchdog: gateway was down, restarted successfully"
            fixes=$((fixes + 1))
          else
            log "  Recovery action outcome could not be audited (gateway-restart success); marking as issue"
            notify_urgent_restart "🚨 Watchdog: gateway restart succeeded but success audit failed (fail-closed)."
            issues=$((issues + 1))
          fi
        else
          log "  Gateway still unhealthy after restart"
          recovery_guard_record "gateway-restart" "gateway-health" "failure" "gateway still unhealthy after restart" || true
          if ! recovery_audit_required "gateway-restart" "gateway-health" "failure" "watchdog gateway restart failed" "state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
            log "  Recovery failure outcome could not be audited (gateway-restart failure)"
            notify_urgent_restart "🚨 Watchdog: gateway restart failed and failure audit also failed (fail-closed)."
          fi
          notify_urgent_restart "🚨 Watchdog: gateway is DOWN and restart failed. Manual intervention needed."
          type report_incident &>/dev/null && report_incident error health-check-fail "Gateway down and restart failed"
        fi
      else
        log "  Skipping gateway restart due to recovery audit failure (fail-closed)"
        notify_urgent_restart "🚨 Watchdog: gateway restart skipped because recovery audit failed (fail-closed)."
      fi
    else
      log "  Guard blocked gateway restart (reason=${RECOVERY_GUARD_LAST_REASON}, state=${RECOVERY_GUARD_LAST_STATE})"
      if ! recovery_audit_required "gateway-restart" "gateway-health" "guard-block" "watchdog guard blocked gateway restart" "reason=${RECOVERY_GUARD_LAST_REASON} state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
        log "  Guard-block event could not be audited for gateway-restart"
        issues=$((issues + 1))
      fi
      notify_urgent_restart "⚠️ Watchdog: gateway auto-restart blocked by guard (${RECOVERY_GUARD_LAST_REASON})."
    fi
    fi  # close startup grace else
  fi
fi

# 1b. Telegram SLA responsiveness + stale polling monitor
log "Checking Telegram SLA responsiveness..."
telegram_sla_json=$(python3 - "$TELEGRAM_SLA_STATE_FILE" "$TELEGRAM_SLA_WARN_MS" "$TELEGRAM_SLA_TIMEOUT_SEC" "$TELEGRAM_STALE_SOCKET_WINDOW_SEC" "$TELEGRAM_STALE_SOCKET_BREACH_COUNT" "$TELEGRAM_POLL_ACTIVITY_IDLE_SEC" "$TELEGRAM_POLL_ACTIVITY_BREACH_COUNT" <<'PY'
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from time import perf_counter

state_path = sys.argv[1]
warn_ms = int(float(sys.argv[2]))
timeout_sec = float(sys.argv[3])
stale_window_sec = int(float(sys.argv[4]))
stale_breach_count = int(float(sys.argv[5]))
poll_idle_sec = int(float(sys.argv[6]))
poll_idle_breach_count = int(float(sys.argv[7]))

now = datetime.now(timezone.utc)
now_epoch = int(now.timestamp())

accounts = []
default_token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
if default_token:
    accounts.append(("default", default_token))
ceo_token = (os.environ.get("CEO_TELEGRAM_BOT_TOKEN") or "").strip()
if ceo_token:
    accounts.append(("ceo", ceo_token))

probe_results = []
for account_id, token in accounts:
    started = perf_counter()
    status = "ok"
    err = ""
    latency_ms = None
    bot_username = None
    try:
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/getMe",
            headers={"User-Agent": "watchdog/telegram-sla"},
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as r:
            payload = json.loads(r.read().decode("utf-8", errors="replace"))
        latency_ms = int((perf_counter() - started) * 1000)
        if not payload.get("ok"):
            status = "down"
            err = "getMe_not_ok"
        else:
            result = payload.get("result") or {}
            bot_username = result.get("username")
            if latency_ms > warn_ms:
                status = "slow"
    except Exception as e:
        latency_ms = int((perf_counter() - started) * 1000)
        status = "down"
        err = str(e)

    probe_results.append(
        {
            "account": account_id,
            "status": status,
            "latencyMs": latency_ms,
            "bot": bot_username,
            "error": err,
        }
    )

if not probe_results:
    probe_status = "unknown"
    worst_latency = None
    probe_error = "missing TELEGRAM_BOT_TOKEN/CEO_TELEGRAM_BOT_TOKEN"
else:
    # precedence: down > slow > ok
    statuses = [r["status"] for r in probe_results]
    if "down" in statuses:
        probe_status = "down"
    elif "slow" in statuses:
        probe_status = "slow"
    else:
        probe_status = "ok"
    lats = [r["latencyMs"] for r in probe_results if isinstance(r.get("latencyMs"), int)]
    worst_latency = max(lats) if lats else None
    probe_error = "; ".join([r["error"] for r in probe_results if r.get("error")])

stale_pattern = re.compile(r"health-monitor: restarting \(reason: stale-socket\)")
telegram_pattern = re.compile(r"\[telegram:[^\]]+\]")
telegram_activity_pattern = re.compile(r'telegram/network|gateway/channels/telegram|\[telegram:[^\]]+\]')
time_pattern = re.compile(r'"time":"([^"]+)"')

recent_stale = 0
latest_stale_age_sec = None
latest_poll_activity_age_sec = None

log_paths = []
for day_offset in (0, 1):
    d = (now - timedelta(days=day_offset)).strftime("%Y-%m-%d")
    p = f"/tmp/openclaw/openclaw-{d}.log"
    if os.path.exists(p):
        log_paths.append(p)

for path in log_paths:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = time_pattern.search(line)
                if not m:
                    continue
                ts_raw = m.group(1)
                try:
                    ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                age_sec = int((now - ts).total_seconds())
                if age_sec < 0:
                    continue

                if telegram_activity_pattern.search(line):
                    if latest_poll_activity_age_sec is None or age_sec < latest_poll_activity_age_sec:
                        latest_poll_activity_age_sec = age_sec

                if stale_pattern.search(line) and telegram_pattern.search(line):
                    if age_sec <= stale_window_sec:
                        recent_stale += 1
                    if latest_stale_age_sec is None or age_sec < latest_stale_age_sec:
                        latest_stale_age_sec = age_sec
    except Exception:
        pass

latency_breach = probe_status in ("slow", "down")
stale_breach = recent_stale >= stale_breach_count
poll_idle_breach = (
    latest_poll_activity_age_sec is None
    or latest_poll_activity_age_sec > poll_idle_sec
)

prev = {}
if os.path.exists(state_path):
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:
        prev = {}

prev_latency_breach = bool(prev.get("latencyBreach", False))
prev_stale_breach = bool(prev.get("staleSocketBreach", False))
prev_poll_idle_breach = bool(prev.get("pollIdleBreach", False))
prev_poll_idle_streak = int(prev.get("pollIdleBreachStreak", 0) or 0)

poll_idle_streak = (prev_poll_idle_streak + 1) if poll_idle_breach else 0
poll_idle_effective_breach = poll_idle_streak >= max(1, poll_idle_breach_count)

latency_alert = latency_breach and not prev_latency_breach
latency_recovery = (not latency_breach) and prev_latency_breach
stale_alert = stale_breach and not prev_stale_breach
stale_recovery = (not stale_breach) and prev_stale_breach
poll_idle_alert = poll_idle_effective_breach and not prev_poll_idle_breach
poll_idle_recovery = (not poll_idle_effective_breach) and prev_poll_idle_breach

new_state = {
    "lastCheckedAt": now.isoformat().replace("+00:00", "Z"),
    "lastCheckedEpoch": now_epoch,
    "probeStatus": probe_status,
    "probeWorstLatencyMs": worst_latency,
    "probeResults": probe_results,
    "probeError": probe_error,
    "latencyBreach": latency_breach,
    "recentStaleSocketCount": recent_stale,
    "latestStaleSocketAgeSec": latest_stale_age_sec,
    "staleSocketBreach": stale_breach,
    "latestPollActivityAgeSec": latest_poll_activity_age_sec,
    "pollActivityIdleSec": poll_idle_sec,
    "pollIdleBreachStreak": poll_idle_streak,
    "pollIdleBreach": poll_idle_effective_breach,
}

os.makedirs(os.path.dirname(state_path), exist_ok=True)
with open(state_path, "w", encoding="utf-8") as f:
    json.dump(new_state, f, indent=2)
    f.write("\n")

out = dict(new_state)
out.update(
    {
        "latencyAlert": latency_alert,
        "latencyRecovery": latency_recovery,
        "staleSocketAlert": stale_alert,
        "staleSocketRecovery": stale_recovery,
        "pollIdleAlert": poll_idle_alert,
        "pollIdleRecovery": poll_idle_recovery,
    }
)
print(json.dumps(out))
PY
)

telegram_probe_status=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print(obj.get("probeStatus") or "unknown")
PY
)

telegram_probe_latency=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
val = obj.get("probeWorstLatencyMs")
print("" if val is None else str(val))
PY
)

telegram_probe_error=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print(obj.get("probeError") or "")
PY
)

telegram_recent_stale=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print(int(obj.get("recentStaleSocketCount") or 0))
PY
)

telegram_latency_breach=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("latencyBreach") else "0")
PY
)

telegram_latency_alert=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("latencyAlert") else "0")
PY
)

telegram_latency_recovery=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("latencyRecovery") else "0")
PY
)

telegram_stale_breach=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("staleSocketBreach") else "0")
PY
)

telegram_stale_alert=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("staleSocketAlert") else "0")
PY
)

telegram_stale_recovery=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("staleSocketRecovery") else "0")
PY
)

telegram_poll_idle_breach=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("pollIdleBreach") else "0")
PY
)

telegram_poll_idle_alert=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("pollIdleAlert") else "0")
PY
)

telegram_poll_idle_recovery=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
print("1" if obj.get("pollIdleRecovery") else "0")
PY
)

telegram_poll_activity_age=$(python3 - "$telegram_sla_json" <<'PY'
import json, sys
obj = json.loads(sys.argv[1])
val = obj.get("latestPollActivityAgeSec")
print("" if val is None else str(int(val)))
PY
)

if [[ "$telegram_probe_status" == "unknown" ]]; then
  log "  Telegram probe: skipped (${telegram_probe_error})"
else
  log "  Telegram probe: ${telegram_probe_status} (${telegram_probe_latency}ms, warn>${TELEGRAM_SLA_WARN_MS}ms)"
fi

if [[ -n "$telegram_poll_activity_age" ]]; then
  log "  Telegram poll activity: age=${telegram_poll_activity_age}s (idle>${TELEGRAM_POLL_ACTIVITY_IDLE_SEC}s)"
else
  log "  Telegram poll activity: no recent telegram log activity found"
fi

if [[ "$telegram_latency_breach" == "1" ]]; then
  issues=$((issues + 1))
  if [[ "$telegram_probe_status" == "down" ]]; then
    type report_incident &>/dev/null && report_incident error connectivity "Telegram SLA probe failed" "status=down latency_ms=${telegram_probe_latency:-na} error=${telegram_probe_error}"
  else
    type report_incident &>/dev/null && report_incident warning performance "Telegram SLA degraded" "status=${telegram_probe_status} latency_ms=${telegram_probe_latency:-na} warn_ms=${TELEGRAM_SLA_WARN_MS}"
  fi

  if [[ "$telegram_latency_alert" == "1" ]]; then
    notify_status_updates "⚠️ Watchdog: Telegram SLA breach (${telegram_probe_status}, ${telegram_probe_latency:-na}ms; threshold ${TELEGRAM_SLA_WARN_MS}ms)."
  fi
elif [[ "$telegram_latency_recovery" == "1" ]]; then
  notify_status_updates "✅ Watchdog: Telegram SLA recovered (${telegram_probe_latency:-na}ms)."
fi

# Polling checks disabled — Telegram now uses webhooks (2026-03-05)

# Polling checks disabled — Telegram now uses webhooks (2026-03-05)

# 2. Executor process
log "Checking executor service..."
executor_state=$(executor_systemctl is-active "$EXECUTOR_SERVICE" 2>/dev/null || true)
if [[ "$executor_state" == "active" ]]; then
  log "  Executor: active ($EXECUTOR_SERVICE, system_level=$EXECUTOR_SYSTEM_LEVEL)"
else
  log "  Executor: NOT ACTIVE ($EXECUTOR_SERVICE state=$executor_state, system_level=$EXECUTOR_SYSTEM_LEVEL)"
  issues=$((issues + 1))

  if ! $DRY_RUN; then
    if recovery_guard_decide "executor-restart" "executor-health" "executor service not active"; then
      if recovery_audit_required \
        "executor-restart" \
        "executor-health" \
        "attempt" \
        "watchdog auto-restart executor service" \
        "guard allow reason=${RECOVERY_GUARD_LAST_REASON}; executor service not active" \
        "warning"; then
        log "  Restarting executor via systemd (system_level=$EXECUTOR_SYSTEM_LEVEL)..."
        executor_systemctl restart "$EXECUTOR_SERVICE" 2>/dev/null || true
        sleep 2
        executor_state=$(executor_systemctl is-active "$EXECUTOR_SERVICE" 2>/dev/null || true)
        if [[ "$executor_state" == "active" ]]; then
          log "  Executor recovered via systemd"
          recovery_guard_record "executor-restart" "executor-health" "success" "executor recovered via systemd" || true
          if recovery_audit_required "executor-restart" "executor-health" "success" "watchdog executor restart recovered service" "state=${RECOVERY_GUARD_LAST_STATE}" "info"; then
            notify_urgent_restart "🔧 Watchdog: executor service was down, restarted successfully"
            fixes=$((fixes + 1))
          else
            log "  Recovery action outcome could not be audited (executor-restart success); marking as issue"
            notify_urgent_restart "🚨 Watchdog: executor restart succeeded but success audit failed (fail-closed)."
            issues=$((issues + 1))
          fi
        else
          log "  Executor still inactive after restart attempt"
          recovery_guard_record "executor-restart" "executor-health" "failure" "executor still inactive after restart" || true
          if ! recovery_audit_required "executor-restart" "executor-health" "failure" "watchdog executor restart failed" "state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
            log "  Recovery failure outcome could not be audited (executor-restart failure)"
            notify_urgent_restart "🚨 Watchdog: executor restart failed and failure audit also failed (fail-closed)."
          fi
          notify_urgent_restart "🚨 Watchdog: executor service is down and restart failed"
          type report_incident &>/dev/null && report_incident error health-check-fail "Executor service down and restart failed"
        fi
      else
        log "  Skipping executor restart due to recovery audit failure (fail-closed)"
        notify_urgent_restart "🚨 Watchdog: executor restart skipped because recovery audit failed (fail-closed)."
      fi
    else
      log "  Guard blocked executor restart (reason=${RECOVERY_GUARD_LAST_REASON}, state=${RECOVERY_GUARD_LAST_STATE})"
      if ! recovery_audit_required "executor-restart" "executor-health" "guard-block" "watchdog guard blocked executor restart" "reason=${RECOVERY_GUARD_LAST_REASON} state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
        log "  Guard-block event could not be audited for executor-restart"
        issues=$((issues + 1))
      fi
      notify_urgent_restart "⚠️ Watchdog: executor auto-restart blocked by guard (${RECOVERY_GUARD_LAST_REASON})."
    fi
  fi
fi

# 2b. Dashboard service ownership check (avoid split ownership with ad-hoc starts)
log "Checking dashboard service..."
dashboard_state=$(systemctl --user is-active "$DASHBOARD_SERVICE" 2>/dev/null || true)
if [[ "$dashboard_state" == "active" ]]; then
  log "  Dashboard: active ($DASHBOARD_SERVICE)"
else
  log "  Dashboard: NOT ACTIVE ($DASHBOARD_SERVICE state=$dashboard_state)"
  issues=$((issues + 1))
  if ! $DRY_RUN; then
    if recovery_guard_decide "exporter-restart" "dashboard-health" "dashboard service not active"; then
      if recovery_audit_required \
        "exporter-restart" \
        "dashboard-health" \
        "attempt" \
        "watchdog auto-restart dashboard/exporter service" \
        "guard allow reason=${RECOVERY_GUARD_LAST_REASON}; dashboard service not active" \
        "warning"; then
        log "  Restarting dashboard via systemd..."
        systemctl --user restart "$DASHBOARD_SERVICE" 2>/dev/null || true
        sleep 2
        dashboard_state=$(systemctl --user is-active "$DASHBOARD_SERVICE" 2>/dev/null || true)
        if [[ "$dashboard_state" == "active" ]]; then
          log "  Dashboard recovered via systemd"
          recovery_guard_record "exporter-restart" "dashboard-health" "success" "dashboard recovered via systemd" || true
          if recovery_audit_required "exporter-restart" "dashboard-health" "success" "watchdog dashboard restart recovered service" "state=${RECOVERY_GUARD_LAST_STATE}" "info"; then
            notify_status_updates "🔧 Watchdog: dashboard service was down, restarted successfully"
            fixes=$((fixes + 1))
          else
            log "  Recovery action outcome could not be audited (exporter-restart success); marking as issue"
            notify_status_updates "🚨 Watchdog: dashboard restart succeeded but success audit failed (fail-closed)."
            issues=$((issues + 1))
          fi
        else
          log "  Dashboard still inactive after restart attempt"
          recovery_guard_record "exporter-restart" "dashboard-health" "failure" "dashboard still inactive after restart" || true
          if ! recovery_audit_required "exporter-restart" "dashboard-health" "failure" "watchdog dashboard restart failed" "state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
            log "  Recovery failure outcome could not be audited (exporter-restart failure)"
            notify_status_updates "🚨 Watchdog: dashboard restart failed and failure audit also failed (fail-closed)."
          fi
          notify_status_updates "🚨 Watchdog: dashboard service is down and restart failed"
          type report_incident &>/dev/null && report_incident error health-check-fail "Dashboard service down and restart failed"
        fi
      else
        log "  Skipping dashboard restart due to recovery audit failure (fail-closed)"
        notify_status_updates "🚨 Watchdog: dashboard restart skipped because recovery audit failed (fail-closed)."
      fi
    else
      log "  Guard blocked dashboard restart (reason=${RECOVERY_GUARD_LAST_REASON}, state=${RECOVERY_GUARD_LAST_STATE})"
      if ! recovery_audit_required "exporter-restart" "dashboard-health" "guard-block" "watchdog guard blocked dashboard restart" "reason=${RECOVERY_GUARD_LAST_REASON} state=${RECOVERY_GUARD_LAST_STATE}" "warning"; then
        log "  Guard-block event could not be audited for exporter-restart"
        issues=$((issues + 1))
      fi
      notify_status_updates "⚠️ Watchdog: dashboard auto-restart blocked by guard (${RECOVERY_GUARD_LAST_REASON})."
    fi
  fi
fi

# 3. Pairing status (only if gateway is healthy)
if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
  log "Checking pairing status..."

  # First ensure scopes are correct in paired.json
  python3 -c "
import json, os, sys
full_scopes = ['operator.read','operator.admin','operator.approvals','operator.pairing']
paired_path = os.path.expanduser('~/.openclaw/devices/paired.json')
auth_path = os.path.expanduser('~/.openclaw/identity/device-auth.json')
fixed = False
for path in [paired_path]:
    if not os.path.exists(path): continue
    with open(path) as f:
        data = json.load(f)
    for dev_id, dev in data.items():
        if set(dev.get('scopes',[])) != set(full_scopes):
            dev['scopes'] = full_scopes
            if 'tokens' in dev and 'operator' in dev['tokens']:
                dev['tokens']['operator']['scopes'] = full_scopes
            fixed = True
    if fixed:
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        os.rename(tmp, path)
if os.path.exists(auth_path):
    with open(auth_path) as f:
        auth = json.load(f)
    for role, tok in auth.get('tokens', {}).items():
        if set(tok.get('scopes',[])) != set(full_scopes):
            tok['scopes'] = full_scopes
            fixed = True
    if fixed:
        tmp = auth_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(auth, f, indent=2)
            f.write('\n')
        os.rename(tmp, auth_path)
if fixed:
    print('scopes-fixed')
else:
    print('scopes-ok')
" 2>/dev/null | while read -r line; do
    log "  Scopes: $line"
  done

  # Auto-approve pending repair requests
  repair_ids=$(openclaw devices list --json 2>/dev/null | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    for p in data.get('pending', []):
        flags = p.get('flags', [])
        if isinstance(flags, str): flags = [flags]
        if 'repair' in flags:
            rid = p.get('requestId', p.get('request', p.get('id', '')))
            if rid: print(rid)
except: pass
" 2>/dev/null || true)

  if [[ -n "$repair_ids" ]]; then
    log "  Found pending repair requests"
    issues=$((issues + 1))
    if ! $DRY_RUN; then
      if recovery_audit_required \
        "pairing-repair-approve" \
        "pairing-health" \
        "attempt" \
        "watchdog auto-approve repair pairing requests" \
        "pending repair IDs present" \
        "warning"; then
        while IFS= read -r rid; do
          log "  Auto-approving repair: $rid"
          openclaw devices approve "$rid" >/dev/null 2>&1 || true
          fixes=$((fixes + 1))
        done <<< "$repair_ids"
        notify_status_updates "🔧 Watchdog: auto-approved repair pairing request"
      else
        log "  Skipping repair auto-approval due to recovery audit failure (fail-closed)"
        notify_status_updates "🚨 Watchdog: repair pairing auto-approval skipped because recovery audit failed (fail-closed)."
      fi
    fi
  else
    log "  Pairing: ok (no pending repairs)"
  fi
fi

# 4. Stuck in-progress tasks
log "Checking for stuck tasks..."
if [[ -f "$TASKS_FILE" ]]; then
  stuck_count=$(python3 -c "
import json, sys
from datetime import datetime, timezone, timedelta
threshold = timedelta(minutes=$STUCK_THRESHOLD_MIN)
now = datetime.now(timezone.utc)
with open('$TASKS_FILE') as f:
    data = json.load(f)
tasks = data.get('master', {}).get('tasks', data if isinstance(data, list) else [])
stuck = []
for t in tasks:
    # Skip terminal tasks (failed, blocked, done, canceled)
    if t.get('terminal'): continue
    # Skip exhausted tasks (ran out of budget, awaiting human intervention)
    if t.get('condition') == 'exhausted': continue
    # Only check actively dispatched tasks (in-progress in dashboard terms)
    if t.get('status') != 'in-progress': continue
    dispatched = t.get('metadata', {}).get('lastDispatchedAt', '')
    if not dispatched: continue
    try:
        dt = datetime.fromisoformat(dispatched.replace('Z', '+00:00'))
        if now - dt > threshold:
            stuck.append(t['id'])
    except: pass
print(len(stuck))
for tid in stuck:
    print(f'T{tid}', file=sys.stderr)
" 2>/tmp/watchdog-stuck.txt)

  if [[ "$stuck_count" -gt 0 ]]; then
    stuck_list=$(cat /tmp/watchdog-stuck.txt)
    log "  Stuck tasks ($stuck_count): $stuck_list"
    issues=$((issues + stuck_count))
    type report_incident &>/dev/null && report_incident warning performance "Stuck tasks detected: count=$stuck_count threshold=${STUCK_THRESHOLD_MIN}m ids=$stuck_list"
    # Don't auto-fix stuck tasks -- they might have running processes.
    # Just alert. The executor's runtime kill handles actual hangs.
    if [[ "$stuck_count" -gt 2 ]]; then
      notify_status_updates "⚠️ Watchdog: $stuck_count tasks stuck in-progress for >${STUCK_THRESHOLD_MIN}m: $stuck_list"
    fi
  else
    log "  No stuck tasks"
  fi
  rm -f /tmp/watchdog-stuck.txt
fi

# 5. Dashboard SLO/allocation/human-review alert checks
log "Checking dashboard SLO + allocation health..."
dashboard_check_json=$(python3 - <<'PY'
import json
import os
import urllib.request
from datetime import datetime, timezone

candidates = []
raw = (os.environ.get("OPENCLAW_DASHBOARD_URL") or "").strip()
if raw:
    candidates.extend([x.strip() for x in raw.split(",") if x.strip()])
candidates.extend(["http://127.0.0.1:3000", "http://127.0.0.1:3000"])

def fetch(base, path):
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))

state = None
models = None
slo = None
used = None
err = None
for base in candidates:
    try:
        state = fetch(base, "/api/state.json")
        try:
            models = fetch(base, "/api/models")
        except Exception:
            models = None  # optional
        try:
            slo = fetch(base, "/api/slo")
        except Exception:
            slo = None  # optional — not yet implemented
        used = base
        break
    except Exception as e:
        err = str(e)

resp = {
    "ok": bool(state),  # state.json is the only required endpoint
    "base": used,
    "error": err,
    "sloFailCount": 0,
    "sloFailedKeys": [],
    "sloFailedLongKeys": [],
    "sloFailedTransientKeys": [],
    "humanReviewOverdue": 0,
    "humanReviewMaxAgeSec": 0,
}

if slo and isinstance(slo, dict):
    reg = slo.get("slos")

    def push_failed(key, row):
        k = str(key)
        resp["sloFailedKeys"].append(k)
        win = str((row or {}).get("window") or (row or {}).get("windowLabel") or "")
        win_hours = (row or {}).get("windowHours")
        label = f"{k} {win}".lower()
        is_long = (
            "7d" in label
            or "168h" in label
            or (isinstance(win_hours, (int, float)) and float(win_hours) >= 72.0)
        )
        if is_long:
            resp["sloFailedLongKeys"].append(k)
        else:
            resp["sloFailedTransientKeys"].append(k)

    if isinstance(reg, dict):
        summary = reg.get("summary")
        if isinstance(summary, dict):
            resp["sloFailCount"] = int(summary.get("fail") or 0)

        for key, row in reg.items():
            if key == "summary" or not isinstance(row, dict):
                continue
            if row.get("ok") is False:
                push_failed(key, row)

    elif isinstance(reg, list):
        for idx, row in enumerate(reg):
            if not isinstance(row, dict):
                continue
            if row.get("ok") is False:
                key = row.get("key") or row.get("id") or row.get("name") or f"slo_{idx+1}"
                push_failed(key, row)

    if resp["sloFailCount"] <= 0 and resp["sloFailedKeys"]:
        resp["sloFailCount"] = len(resp["sloFailedKeys"])
    if resp["sloFailCount"] > 0 and not resp["sloFailedKeys"]:
        # Fallback when API only exposes aggregate fail count.
        resp["sloFailedKeys"] = [f"slo_fail_{i+1}" for i in range(resp["sloFailCount"])]
        resp["sloFailedTransientKeys"] = list(resp["sloFailedKeys"])

if state and isinstance(state, dict):
    hm = state.get("humanReview")
    if isinstance(hm, dict):
        overdue = hm.get("overdueCount")
        if isinstance(overdue, (int, float)):
            resp["humanReviewOverdue"] = int(overdue)
        max_age = hm.get("maxOverdueSec")
        if isinstance(max_age, (int, float)):
            resp["humanReviewMaxAgeSec"] = int(max_age)
print(json.dumps(resp))
PY
)

dashboard_ok=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
obj=json.loads(sys.argv[1])
print("1" if obj.get("ok") else "0")
PY
)

if [[ "$dashboard_ok" != "1" ]]; then
  log "  Dashboard checks: unavailable (${dashboard_check_json})"
  issues=$((issues + 1))
  type report_incident &>/dev/null && report_incident warning health-check-fail "Dashboard API unavailable for SLO/health checks"
else
  slo_fail_count=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(int(json.loads(sys.argv[1]).get("sloFailCount") or 0))
PY
)
  human_overdue=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(int(json.loads(sys.argv[1]).get("humanReviewOverdue") or 0))
PY
)
  human_max_age=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(int(json.loads(sys.argv[1]).get("humanReviewMaxAgeSec") or 0))
PY
)
  slo_failed_keys_csv=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(",".join(json.loads(sys.argv[1]).get("sloFailedKeys") or []))
PY
)
  slo_failed_long_csv=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(",".join(json.loads(sys.argv[1]).get("sloFailedLongKeys") or []))
PY
)
  slo_failed_transient_csv=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print(",".join(json.loads(sys.argv[1]).get("sloFailedTransientKeys") or []))
PY
)

  log "  Dashboard checks: slo_fail=${slo_fail_count} human_overdue=${human_overdue}"

  # NOTE: allocation/dispatch gating not yet implemented (see T755)
  if [[ "$slo_fail_count" -gt 0 ]]; then
    ((issues+=slo_fail_count))
  fi

  slo_transition_json=$(python3 - "$SLO_ALERT_STATE_FILE" "$slo_failed_keys_csv" "$slo_failed_long_csv" "$slo_failed_transient_csv" <<'PY'
import json, os, sys
from datetime import datetime, timezone

state_path = sys.argv[1]
failed = [x for x in (sys.argv[2] or "").split(",") if x]
failed_long = [x for x in (sys.argv[3] or "").split(",") if x]
failed_transient = [x for x in (sys.argv[4] or "").split(",") if x]

now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

state = {"openFailures": {}}
if os.path.exists(state_path):
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            if isinstance(loaded, dict) and isinstance(loaded.get("openFailures"), dict):
                state = loaded
    except Exception:
        pass

prev_open = state.get("openFailures", {})
prev_keys = set(prev_open.keys())
cur_keys = set(failed)
new_keys = sorted(cur_keys - prev_keys)
resolved_keys = sorted(prev_keys - cur_keys)

new_open = {}
for key in sorted(cur_keys):
    prev = prev_open.get(key, {}) if isinstance(prev_open.get(key), dict) else {}
    cls = "long-term" if key in failed_long else "transient"
    new_open[key] = {
        "class": cls,
        "firstSeenAt": prev.get("firstSeenAt") or now,
        "lastSeenAt": now,
    }

state = {
    "updatedAt": now,
    "openFailures": new_open,
}

os.makedirs(os.path.dirname(state_path), exist_ok=True)
with open(state_path, "w", encoding="utf-8") as f:
    json.dump(state, f, indent=2)


def classify(keys):
    long_keys = sorted([k for k in keys if k in failed_long])
    trans_keys = sorted([k for k in keys if k in failed_transient or k not in failed_long])
    return long_keys, trans_keys

new_long, new_trans = classify(new_keys)
res_long, res_trans = classify(resolved_keys)

msg_parts = []
if new_long:
    msg_parts.append(f"⚠️ SLO breach (long-term): {', '.join(new_long)}")
if new_trans:
    msg_parts.append(f"⚠️ SLO breach (transient): {', '.join(new_trans)}")
if res_long:
    msg_parts.append(f"✅ SLO recovered (long-term): {', '.join(res_long)}")
if res_trans:
    msg_parts.append(f"✅ SLO recovered (transient): {', '.join(res_trans)}")

print(json.dumps({
    "notify": "\n".join(msg_parts),
    "newCount": len(new_keys),
    "resolvedCount": len(resolved_keys),
    "activeCount": len(cur_keys),
}))
PY
)

slo_notify_msg=$(python3 - "$slo_transition_json" <<'PY'
import json, sys
print((json.loads(sys.argv[1]).get("notify") or "").strip())
PY
)
slo_new_count=$(python3 - "$slo_transition_json" <<'PY'
import json, sys
print(int(json.loads(sys.argv[1]).get("newCount") or 0))
PY
)
slo_resolved_count=$(python3 - "$slo_transition_json" <<'PY'
import json, sys
print(int(json.loads(sys.argv[1]).get("resolvedCount") or 0))
PY
)

if [[ -n "$slo_notify_msg" ]]; then
  notify_status_updates "$slo_notify_msg"
fi

if [[ "$slo_fail_count" -gt 0 ]]; then
  log "  SLO active failures: ${slo_failed_keys_csv} (new=${slo_new_count} resolved=${slo_resolved_count})"
  type report_incident &>/dev/null && report_incident warning performance "SLO failures active" "count=${slo_fail_count} keys=${slo_failed_keys_csv}"
fi
if [[ "$slo_resolved_count" -gt 0 ]]; then
  type report_incident &>/dev/null && report_incident info health-check-fail "SLO recovery observed" "resolved_count=${slo_resolved_count}"
fi
  if [[ "$human_overdue" -gt 0 ]]; then
    ((issues+=human_overdue))
    notify_status_updates "⚠️ Watchdog: ${human_overdue} human-review tasks exceed 4h (max age ${human_max_age}s)"
    type report_incident &>/dev/null && report_incident warning performance "Human review queue overdue: count=${human_overdue} max_age_sec=${human_max_age}"
  fi
fi

# 6. Gateway degradation detection
#    Tail gateway log, count errors in the last 15 minutes, file incident if threshold breached.
GATEWAY_LOG_DIR="/tmp/openclaw"
GATEWAY_LOG="$GATEWAY_LOG_DIR/openclaw-$(date -u +%Y-%m-%d).log"
GW_DEGRAD_WINDOW_MIN=15
GW_DEGRAD_ERROR_THRESHOLD=8
GW_DEGRAD_TIMEOUT_THRESHOLD=4

log "Checking gateway degradation..."
if [[ -f "$GATEWAY_LOG" ]]; then
  cutoff=$(date -u -d "$GW_DEGRAD_WINDOW_MIN minutes ago" +%Y-%m-%dT%H:%M 2>/dev/null || date -u +%Y-%m-%dT%H:%M)
  # Count ERROR-level entries in the window
  gw_errors=$(awk -v cutoff="$cutoff" '
    /"logLevelName":"ERROR"/ {
      match($0, /"date":"([^"]+)"/, m)
      if (m[1] >= cutoff) n++
    }
    END { print n+0 }
  ' "$GATEWAY_LOG" 2>/dev/null || echo 0)
  # Count timeout-related errors
  gw_timeouts=$(awk -v cutoff="$cutoff" '
    /timeout|ETIMEDOUT|ECONNRESET|EHOSTUNREACH/ && /"logLevelName":"ERROR"/ {
      match($0, /"date":"([^"]+)"/, m)
      if (m[1] >= cutoff) n++
    }
    END { print n+0 }
  ' "$GATEWAY_LOG" 2>/dev/null || echo 0)

  log "  Gateway errors (last ${GW_DEGRAD_WINDOW_MIN}m): total=$gw_errors timeouts=$gw_timeouts (thresholds: $GW_DEGRAD_ERROR_THRESHOLD / $GW_DEGRAD_TIMEOUT_THRESHOLD)"

  if [[ "$gw_errors" -ge "$GW_DEGRAD_ERROR_THRESHOLD" ]]; then
    issues=$((issues + 1))
    log "  Gateway degradation detected: $gw_errors errors in ${GW_DEGRAD_WINDOW_MIN}m"
    type report_incident &>/dev/null && report_incident warning connectivity "Gateway degradation: $gw_errors errors in ${GW_DEGRAD_WINDOW_MIN}m (timeouts=$gw_timeouts)"
  elif [[ "$gw_timeouts" -ge "$GW_DEGRAD_TIMEOUT_THRESHOLD" ]]; then
    issues=$((issues + 1))
    log "  Gateway timeout degradation: $gw_timeouts timeouts in ${GW_DEGRAD_WINDOW_MIN}m"
    type report_incident &>/dev/null && report_incident warning connectivity "Gateway timeout degradation: $gw_timeouts timeouts in ${GW_DEGRAD_WINDOW_MIN}m"
  else
    log "  Gateway: healthy"
  fi
else
  log "  Gateway log not found ($GATEWAY_LOG) — skipping degradation check"
fi

# 7. Orphaned agent/MCP process sweep
#    Find processes whose parent is PID 1 (orphaned) matching openclaw patterns.
#    These linger after gateway/taskcore restarts when cgroup kill misses them.
log "Checking for orphaned agent processes..."
orphan_pids=""

# Orphaned MCP servers (parent died, reparented to init)
mcp_orphans=$(pgrep -P 1 -f "openclaw-mcp-server" 2>/dev/null || true)
if [[ -n "$mcp_orphans" ]]; then
  orphan_pids="$mcp_orphans"
fi

# Orphaned openclaw agent processes
agent_orphans=$(pgrep -P 1 -f "openclaw agent" 2>/dev/null || true)
if [[ -n "$agent_orphans" ]]; then
  orphan_pids="${orphan_pids:+$orphan_pids$'\n'}$agent_orphans"
fi

if [[ -n "$orphan_pids" ]]; then
  orphan_count=$(echo "$orphan_pids" | wc -l)
  log "  Found $orphan_count orphaned process(es), killing: $(echo $orphan_pids | tr '\n' ' ')"
  issues=$((issues + orphan_count))
  if ! $DRY_RUN; then
    echo "$orphan_pids" | xargs -r kill 2>/dev/null || true
    # Give processes a moment, then force-kill any survivors
    sleep 2
    echo "$orphan_pids" | xargs -r kill -9 2>/dev/null || true
    fixes=$((fixes + orphan_count))
    type report_incident &>/dev/null && report_incident warning resource-exhaustion \
      "Watchdog killed $orphan_count orphaned agent/MCP process(es)" \
      "pids=$(echo $orphan_pids | tr '\n' ',')"
  fi
else
  log "  No orphaned agent processes"
fi

# 8. Summary
log "Watchdog complete: issues=$issues fixes=$fixes (incl. orphan sweep)"
if [[ $issues -eq 0 ]]; then
  log "  All systems nominal"
fi

# --- Run incident ingestion ---
if [ -f "${WORKSPACE}/scripts/incident_ingest.py" ]; then
    python3 "${WORKSPACE}/scripts/incident_ingest.py" 2>/dev/null || true
fi
