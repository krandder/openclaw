#!/usr/bin/env bash
# aws_ssh_recover.sh — Deterministic AWS recovery path for SSH incidents.
#
# Usage:
#   ./scripts/aws_ssh_recover.sh --ip 56.125.38.221 --action stop-start

set -euo pipefail

WORKSPACE="${OPENCLAW_STATE_DIR:-${HOME}/.openclaw/workspace}"
OUT_DIR="${WORKSPACE}/data/ssh-incidents"
mkdir -p "$OUT_DIR"

RUN_TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${OUT_DIR}/aws-ssh-recover-${RUN_TS}.log"

REGION="${AWS_DEFAULT_REGION:-${AWS_REGION:-}}"
PROFILE="${AWS_PROFILE:-}"
INSTANCE_ID="${CLAW_INSTANCE_ID:-}"
TARGET_IP="${CLAW_INSTANCE_IP:-}"
TARGET_NAME=""
ACTION="reboot"

WAIT_SECONDS=780
STATUS_INTERVAL=10
SSH_HOST=""
SSH_PORT="${SSH_PORT:-22}"
SSH_TIMEOUT="${SSH_HEALTH_TIMEOUT:-8}"
VERIFY_ATTEMPTS=12
VERIFY_WAIT=5
VERIFY_SSH=true
DRY_RUN=false

usage() {
  cat <<'EOF'
Usage: aws_ssh_recover.sh [options]

Resolve an EC2 instance, run one recovery action, then wait for host readiness and
optionally verify SSH socket/banner health.

Options:
  --instance-id ID       EC2 instance id (required unless --ip or --name provided)
  --ip ADDRESS           Match instance by public/private IP
  --name NAME            Match instance by Name tag
  --region REGION        AWS region
  --profile PROFILE      AWS CLI profile
  --action ACTION        reboot (default), stop-start, start
  --wait-seconds N      Maximum seconds to wait after action (default: 780)
  --check-interval N    Poll interval in seconds (default: 10)
  --ssh-host HOST       Host/IP for post-recovery SSH check
  --verify-ssh-host HOST  Alias for --ssh-host
  --ssh-port PORT       SSH port for post-recovery check (default: 22)
  --no-ssh-verify       Skip SSH verify
  --dry-run             Print commands, do not execute actions
  --help
EOF
}

log() {
  local ts
  ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "[${ts}] $*" | tee -a "$OUT_FILE"
}

run_aws() {
  local cmd=(aws)
  if [[ -n "$PROFILE" ]]; then
    cmd+=(--profile "$PROFILE")
  fi
  if [[ -n "$REGION" ]]; then
    cmd+=(--region "$REGION")
  fi
  cmd+=("$@")
  "${cmd[@]}"
}

snapshot_instance() {
  local label="$1"
  log "== ${label} =="
  run_aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
    --output json | tee -a "$OUT_FILE" >/dev/null
}

capture_status() {
  run_aws ec2 describe-instance-status --instance-ids "$INSTANCE_ID" \
    --include-all-instances --query 'InstanceStatuses[0].{instance:InstanceStatus.Status,system:SystemStatus.Status,state:InstanceState.Name}' \
    --output text | tee -a "$OUT_FILE"
}

resolve_instances() {
  local query
  local results=""
  query='Reservations[].Instances[].{id:InstanceId,state:State.Name,public:PublicIpAddress,private:PrivateIpAddress,type:InstanceType,launch:LaunchTime}'

  if [[ -n "$INSTANCE_ID" ]]; then
    run_aws ec2 describe-instances --instance-ids "$INSTANCE_ID" --query "$query" --output text
    return
  fi

  if [[ -n "$TARGET_IP" ]]; then
    results="$(run_aws ec2 describe-instances \
      --filters "Name=ip-address,Values=${TARGET_IP}" "Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down,terminated" \
      --query "$query" --output text || true)"
    if [[ -n "$(echo "$results" | tr -d '[:space:]')" ]]; then
      echo "$results"
      return
    fi

    results="$(run_aws ec2 describe-instances \
      --filters "Name=private-ip-address,Values=${TARGET_IP}" "Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down,terminated" \
      --query "$query" --output text || true)"
    if [[ -n "$(echo "$results" | tr -d '[:space:]')" ]]; then
      echo "$results"
      return
    fi
  fi

  if [[ -n "$TARGET_NAME" ]]; then
    run_aws ec2 describe-instances \
      --filters "Name=tag:Name,Values=${TARGET_NAME}" "Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down,terminated" \
      --query "$query" --output text
    return
  fi

  return 1
}

query_state() {
  run_aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
    --query 'Reservations[].Instances[].State.Name' --output text
}

wait_for_state() {
  local target="$1"
  local end=$(( $(date +%s) + WAIT_SECONDS ))
  while :; do
    local state
    state="$(query_state)"
    state="$(echo "$state" | tr -d '\n' )"
    log "Instance state=${state}, target=${target}"
    if [[ "$state" == "$target" ]]; then
      return 0
    fi
    if (( $(date +%s) >= end )); then
      return 1
    fi
    sleep "$STATUS_INTERVAL"
  done
}

checks_ok() {
  local line
  line="$(capture_status | tr -d '\n')"
  if [[ -z "$line" || "$line" == "None" ]]; then
    return 1
  fi

  local instance_status=""
  local system_status=""
  local state=""
  IFS=$'\t' read -r instance_status system_status state <<< "$line"

  if [[ "$state" != "running" ]]; then
    return 1
  fi
  if [[ "$instance_status" == "ok" && "$system_status" == "ok" ]]; then
    return 0
  fi
  return 1
}

wait_for_health_checks() {
  local end=$(( $(date +%s) + WAIT_SECONDS ))
  while :; do
    if checks_ok; then
      log "EC2 health checks passed"
      return 0
    fi
    if (( $(date +%s) >= end )); then
      log "Timed out waiting for EC2 checks"
      return 1
    fi
    sleep "$STATUS_INTERVAL"
  done
}

verify_ssh() {
  local host="$1"
  local attempt=1
  while (( attempt <= VERIFY_ATTEMPTS )); do
    if command -v nc >/dev/null 2>&1; then
      if nc -z -w "$SSH_TIMEOUT" "$host" "$SSH_PORT" </dev/null >/dev/null 2>&1; then
        if command -v ssh-keyscan >/dev/null 2>&1; then
          if ssh-keyscan -T "$SSH_TIMEOUT" -p "$SSH_PORT" "$host" >/dev/null 2>&1; then
            log "SSH verify succeeded (nc + ssh-keyscan)"
            return 0
          fi
          log "SSH banner check failed on attempt ${attempt}/${VERIFY_ATTEMPTS}"
        else
          log "SSH socket check succeeded (nc)"
          return 0
        fi
      else
        log "SSH socket check failed on attempt ${attempt}/${VERIFY_ATTEMPTS}"
      fi
    else
      if bash -c "exec 3<>/dev/tcp/${host}/${SSH_PORT}" >/dev/null 2>&1; then
        log "SSH socket check succeeded (bash /dev/tcp)"
        return 0
      fi
      log "SSH socket check failed on attempt ${attempt}/${VERIFY_ATTEMPTS}"
    fi
    attempt=$((attempt+1))
    sleep "$VERIFY_WAIT"
  done
  return 1
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 2
  fi
}

if [[ "$#" -eq 0 ]]; then
  usage
  exit 1
fi

while (( "$#" > 0 )); do
  case "$1" in
    --instance-id)
      INSTANCE_ID="$2"
      shift 2
      ;;
    --ip)
      TARGET_IP="$2"
      shift 2
      ;;
    --name)
      TARGET_NAME="$2"
      shift 2
      ;;
    --region)
      REGION="$2"
      shift 2
      ;;
    --profile)
      PROFILE="$2"
      shift 2
      ;;
    --action)
      ACTION="$2"
      shift 2
      ;;
    --wait-seconds)
      WAIT_SECONDS="$2"
      shift 2
      ;;
    --check-interval)
      STATUS_INTERVAL="$2"
      shift 2
      ;;
    --ssh-host)
      SSH_HOST="$2"
      shift 2
      ;;
    --verify-ssh-host)
      SSH_HOST="$2"
      shift 2
      ;;
    --ssh-port)
      SSH_PORT="$2"
      shift 2
      ;;
    --ssh-timeout)
      SSH_TIMEOUT="$2"
      shift 2
      ;;
    --no-ssh-verify)
      VERIFY_SSH=false
      shift
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ -z "$ACTION" ]]; then
  echo "--action requires a value" >&2
  exit 1
fi

case "$ACTION" in
  reboot|stop-start|start)
    :
    ;;
  *)
    echo "Unsupported action: $ACTION" >&2
    exit 1
    ;;
esac

require_cmd aws

log "Starting AWS SSH recovery helper"
log "Log file: $OUT_FILE"

mapfile -t INSTANCE_LINES < <(resolve_instances | awk 'NF {print}')
if (( ${#INSTANCE_LINES[@]} == 0 )); then
  log "No instances matched the provided target"
  exit 1
fi
if (( ${#INSTANCE_LINES[@]} > 1 )); then
  log "Ambiguous target; multiple instances matched:"
  for row in "${INSTANCE_LINES[@]}"; do
    log "  $row"
  done
  exit 1
fi

IFS=$'\t' read -r INSTANCE_ID CURRENT_STATE CURRENT_PUBLIC_IP CURRENT_PRIVATE_IP INSTANCE_TYPE INSTANCE_LAUNCH_TIME <<< "${INSTANCE_LINES[0]}"
CURRENT_STATE="$(echo "$CURRENT_STATE" | tr -d '\n')"
CURRENT_PUBLIC_IP="$(echo "$CURRENT_PUBLIC_IP" | tr -d '\n')"
CURRENT_PRIVATE_IP="$(echo "$CURRENT_PRIVATE_IP" | tr -d '\n')"
INSTANCE_TYPE="$(echo "$INSTANCE_TYPE" | tr -d '\n')"
INSTANCE_LAUNCH_TIME="$(echo "$INSTANCE_LAUNCH_TIME" | tr -d '\n')"

log "Resolved instance ${INSTANCE_ID} state=${CURRENT_STATE} type=${INSTANCE_TYPE} public=${CURRENT_PUBLIC_IP:-<none>} private=${CURRENT_PRIVATE_IP:-<none>} launch=${INSTANCE_LAUNCH_TIME}"
snapshot_instance "pre-recovery"

if [[ "$DRY_RUN" == "true" ]]; then
  log "DRY RUN complete. No action executed."
  echo "DRY RUN complete. No action executed."
  echo "Log file: $OUT_FILE"
  exit 0
fi

case "$ACTION" in
  reboot)
    if [[ "$CURRENT_STATE" == "running" ]]; then
      log "Running reboot action on ${INSTANCE_ID}"
      run_aws ec2 reboot-instances --instance-ids "$INSTANCE_ID" >>"$OUT_FILE" 2>&1
      wait_for_state running
      wait_for_health_checks
    else
      log "Instance not running (${CURRENT_STATE}); starting instead"
      run_aws ec2 start-instances --instance-ids "$INSTANCE_ID" >>"$OUT_FILE" 2>&1
      wait_for_state running
      wait_for_health_checks
    fi
    ;;
  stop-start)
    if [[ "$CURRENT_STATE" == "running" ]]; then
      log "Stopping ${INSTANCE_ID} for stop-start recovery"
      run_aws ec2 stop-instances --instance-ids "$INSTANCE_ID" >>"$OUT_FILE" 2>&1
      wait_for_state stopped
    else
      log "Instance already not running (${CURRENT_STATE}); skipping stop"
    fi
    log "Starting ${INSTANCE_ID}"
    run_aws ec2 start-instances --instance-ids "$INSTANCE_ID" >>"$OUT_FILE" 2>&1
    wait_for_state running
    wait_for_health_checks
    ;;
  start)
    if [[ "$CURRENT_STATE" == "running" ]]; then
      log "Instance already running; skip start"
    else
      log "Starting ${INSTANCE_ID}"
      run_aws ec2 start-instances --instance-ids "$INSTANCE_ID" >>"$OUT_FILE" 2>&1
      wait_for_state running
      wait_for_health_checks
    fi
    ;;
esac

snapshot_instance "post-action"

if [[ "$VERIFY_SSH" == "true" ]]; then
  final_host="${SSH_HOST}"
  if [[ -z "$final_host" ]]; then
    final_host="${CURRENT_PUBLIC_IP}"
  fi
  if [[ -z "$final_host" ]]; then
    final_host="${CURRENT_PRIVATE_IP}"
  fi

  if [[ -z "$final_host" ]]; then
    log "No SSH host available to verify (missing public and private IPs)."
  else
    if verify_ssh "$final_host"; then
      log "SSH verification passed for ${final_host}"
      echo "Recovery successful. SSH reachable at ${final_host}:${SSH_PORT}."
      echo "Log file: $OUT_FILE"
      exit 0
    fi
    log "SSH verification failed for ${final_host}."
    echo "Recovery completed but SSH remains unavailable for ${final_host}:${SSH_PORT}." >&2
    echo "Log file: $OUT_FILE" >&2
    exit 1
  fi
fi

echo "Recovery action completed for ${INSTANCE_ID}."
echo "Log file: $OUT_FILE"
exit 0
