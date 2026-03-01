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
TASKS_FILE="$WORKSPACE/.taskmaster/tasks/tasks.json"
LOG_FILE="$WORKSPACE/logs/watchdog.log"
KAS_DM_TARGET="1129753305"
STATUS_UPDATES_TARGET="-5270769777"
HEALTH_URL="http://127.0.0.1:18789"
EXECUTOR_SERVICE="${OPENCLAW_EXECUTOR_SERVICE:-task-executor.service}"
DASHBOARD_SERVICE="${OPENCLAW_DASHBOARD_SERVICE:-task-dashboard.service}"
STUCK_THRESHOLD_MIN=15  # tasks in-progress longer than this are stuck
HUMAN_REVIEW_SLO_SEC=$((4 * 60 * 60))
SLO_ALERT_STATE_FILE="$WORKSPACE/data/watchdog-slo-alert-state.json"
RECOVERY_GUARD_SCRIPT="$WORKSPACE/scripts/recovery_guard.py"
RECOVERY_AUDIT_SINK_SCRIPT="$WORKSPACE/scripts/recovery_audit_sink.py"
RECOVERY_AUDIT_TASK_ID="${RECOVERY_AUDIT_TASK_ID:-636}"
RECOVERY_AUDIT_TASK_LOG="${RECOVERY_AUDIT_TASK_LOG:-$WORKSPACE/team/TASK_LOG.md}"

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

# Urgent alerts: notify both status-updates group and Kas DM.
notify_urgent_restart() {
  notify_status_updates "$1"
  notify_kas_dm "$1"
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
    if recovery_audit_required \
      "gateway-restart" \
      "gateway-health" \
      "attempt" \
      "watchdog auto-restart gateway" \
      "gateway health probe failed" \
      "warning"; then
      log "  Attempting gateway restart via systemd..."
      systemctl --user restart openclaw-gateway.service 2>/dev/null || true
      sleep 5

      if curl -sf -o /dev/null "$HEALTH_URL" 2>/dev/null; then
        log "  Gateway recovered after restart"
        notify_urgent_restart "🔧 Watchdog: gateway was down, restarted successfully"
        fixes=$((fixes + 1))
      else
        log "  Gateway still unhealthy after restart"
        notify_urgent_restart "🚨 Watchdog: gateway is DOWN and restart failed. Manual intervention needed."
        type report_incident &>/dev/null && report_incident error health-check-fail "Gateway down and restart failed"
      fi
    else
      log "  Skipping gateway restart due to recovery audit failure (fail-closed)"
      notify_urgent_restart "🚨 Watchdog: gateway restart skipped because recovery audit failed (fail-closed)."
    fi
  fi
fi

# 2. Executor process
log "Checking executor service..."
executor_state=$(systemctl --user is-active "$EXECUTOR_SERVICE" 2>/dev/null || true)
if [[ "$executor_state" == "active" ]]; then
  log "  Executor: active ($EXECUTOR_SERVICE)"
else
  log "  Executor: NOT ACTIVE ($EXECUTOR_SERVICE state=$executor_state)"
  issues=$((issues + 1))

  if ! $DRY_RUN; then
    if recovery_audit_required \
      "executor-restart" \
      "executor-health" \
      "attempt" \
      "watchdog auto-restart executor service" \
      "executor service not active" \
      "warning"; then
      log "  Restarting executor via systemd..."
      systemctl --user restart "$EXECUTOR_SERVICE" 2>/dev/null || true
      sleep 2
      executor_state=$(systemctl --user is-active "$EXECUTOR_SERVICE" 2>/dev/null || true)
      if [[ "$executor_state" == "active" ]]; then
        log "  Executor recovered via systemd"
        notify_urgent_restart "🔧 Watchdog: executor service was down, restarted successfully"
        fixes=$((fixes + 1))
      else
        log "  Executor still inactive after restart attempt"
        notify_urgent_restart "🚨 Watchdog: executor service is down and restart failed"
        type report_incident &>/dev/null && report_incident error health-check-fail "Executor service down and restart failed"
      fi
    else
      log "  Skipping executor restart due to recovery audit failure (fail-closed)"
      notify_urgent_restart "🚨 Watchdog: executor restart skipped because recovery audit failed (fail-closed)."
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
    if recovery_audit_required \
      "exporter-restart" \
      "dashboard-health" \
      "attempt" \
      "watchdog auto-restart dashboard/exporter service" \
      "dashboard service not active" \
      "warning"; then
      log "  Restarting dashboard via systemd..."
      systemctl --user restart "$DASHBOARD_SERVICE" 2>/dev/null || true
      sleep 2
      dashboard_state=$(systemctl --user is-active "$DASHBOARD_SERVICE" 2>/dev/null || true)
      if [[ "$dashboard_state" == "active" ]]; then
        log "  Dashboard recovered via systemd"
        notify_status_updates "🔧 Watchdog: dashboard service was down, restarted successfully"
        fixes=$((fixes + 1))
      else
        log "  Dashboard still inactive after restart attempt"
        notify_status_updates "🚨 Watchdog: dashboard service is down and restart failed"
        type report_incident &>/dev/null && report_incident error health-check-fail "Dashboard service down and restart failed"
      fi
    else
      log "  Skipping dashboard restart due to recovery audit failure (fail-closed)"
      notify_status_updates "🚨 Watchdog: dashboard restart skipped because recovery audit failed (fail-closed)."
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
candidates.extend(["http://127.0.0.1:3000", "http://100.71.71.17:3000"])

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
        models = fetch(base, "/api/models")
        slo = fetch(base, "/api/slo")
        used = base
        break
    except Exception as e:
        err = str(e)

resp = {
    "ok": bool(state and models and slo),
    "base": used,
    "error": err,
    "sloFailCount": 0,
    "sloFailedKeys": [],
    "sloFailedLongKeys": [],
    "sloFailedTransientKeys": [],
    "allocationDecision": None,
    "fallbackActive": False,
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

if models and isinstance(models, dict):
    alloc = models.get("allocation")
    if isinstance(alloc, dict):
        health = alloc.get("health")
        if isinstance(health, dict):
            decision = health.get("decision")
            if decision:
                resp["allocationDecision"] = str(decision)
        fb = alloc.get("fallback")
        if isinstance(fb, dict):
            resp["fallbackActive"] = bool(fb.get("active"))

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
  alloc_decision=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print((json.loads(sys.argv[1]).get("allocationDecision") or "unknown"))
PY
)
  fallback_active=$(python3 - "$dashboard_check_json" <<'PY'
import json, sys
print("1" if bool(json.loads(sys.argv[1]).get("fallbackActive")) else "0")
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

  log "  Dashboard checks: alloc=${alloc_decision} slo_fail=${slo_fail_count} fallback_active=${fallback_active} human_overdue=${human_overdue}"

  if [[ "$alloc_decision" != "allow" ]]; then
    issues=$((issues + 1))
    notify_status_updates "⚠️ Watchdog: allocation health decision is ${alloc_decision} (dispatch gate not fully open)"
    type report_incident &>/dev/null && report_incident warning health-check-fail "Allocation health decision=${alloc_decision}"
  fi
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
  if [[ "$fallback_active" == "1" ]]; then
    issues=$((issues + 1))
    type report_incident &>/dev/null && report_incident info health-check-fail "Model health is running in local fallback mode (centralized source unavailable)"
  fi
  if [[ "$human_overdue" -gt 0 ]]; then
    ((issues+=human_overdue))
    notify_status_updates "⚠️ Watchdog: ${human_overdue} human-review tasks exceed 4h (max age ${human_max_age}s)"
    type report_incident &>/dev/null && report_incident warning performance "Human review queue overdue: count=${human_overdue} max_age_sec=${human_max_age}"
  fi
fi

# 6. Summary
log "Watchdog complete: issues=$issues fixes=$fixes"
if [[ $issues -eq 0 ]]; then
  log "  All systems nominal"
fi

# --- Run incident ingestion ---
if [ -f "${WORKSPACE}/scripts/incident_ingest.py" ]; then
    python3 "${WORKSPACE}/scripts/incident_ingest.py" 2>/dev/null || true
fi
