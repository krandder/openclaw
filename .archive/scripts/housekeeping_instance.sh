#!/usr/bin/env bash
set -euo pipefail

WORKSPACE_DEFAULT="/home/ubuntu/.openclaw/workspace"
WORKSPACE="${WORKSPACE:-$WORKSPACE_DEFAULT}"
TMP_LOGS_DAYS="${TMP_LOGS_DAYS:-7}"
CLEAN_CACHES=0
DRY_RUN=1
SIZE_BUDGET_MB="${SIZE_BUDGET_MB:-0}"

usage() {
  cat <<EOF
Usage: $(basename "$0") [--workspace PATH] [--tmp-logs-days N] [--size-budget-mb N] [--clean-caches] [--dry-run|--live]

Safe housekeeping for this OpenClaw instance.
- Prunes files under <workspace>/tmp_logs older than N days.
- Removes stale logs*.tgz artifacts under workspace root older than N days.
- Optional apt/npm/pip cache cleanup.
- Prints before/after sizes and a deletion summary.
EOF
}

log(){ printf '%s\n' "$*"; }
run_cmd(){
  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "[dry-run] $*"
  else
    eval "$@"
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace) WORKSPACE="$2"; shift 2 ;;
    --tmp-logs-days) TMP_LOGS_DAYS="$2"; shift 2 ;;
    --size-budget-mb) SIZE_BUDGET_MB="$2"; shift 2 ;;
    --clean-caches) CLEAN_CACHES=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --live) DRY_RUN=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) log "Unknown option: $1"; usage; exit 2 ;;
  esac
done

if [[ ! -d "$WORKSPACE" ]]; then
  log "ERROR: workspace not found: $WORKSPACE"
  exit 1
fi

before_workspace_kb=$(du -sk "$WORKSPACE" | awk '{print $1}')
root_fs="$(df -P "$WORKSPACE" | awk 'NR==2{print $6}')"
before_root_pct=$(df -P "$WORKSPACE" | awk 'NR==2{print $5}')

log "Workspace: $WORKSPACE"
log "Root filesystem: $root_fs used=$before_root_pct"
log "Before workspace size: $((before_workspace_kb/1024)) MB"

deleted_count=0

tmp_logs_dir="$WORKSPACE/tmp_logs"
if [[ -d "$tmp_logs_dir" ]]; then
  log "Scanning $tmp_logs_dir for files older than $TMP_LOGS_DAYS days"
  mapfile -t old_tmp_logs < <(find "$tmp_logs_dir" -type f -mtime +"$TMP_LOGS_DAYS" 2>/dev/null)
  if [[ ${#old_tmp_logs[@]} -gt 0 ]]; then
    deleted_count=$((deleted_count + ${#old_tmp_logs[@]}))
    for p in "${old_tmp_logs[@]}"; do
      run_cmd "rm -f \"$p\""
    done
  else
    log "No old tmp_logs files found"
  fi
else
  log "tmp_logs directory not found; skipping"
fi

log "Scanning workspace root for stale logs*.tgz older than $TMP_LOGS_DAYS days"
mapfile -t old_tgz < <(find "$WORKSPACE" -maxdepth 1 -type f \( -name 'logs.tgz' -o -name 'logs-*.tgz' -o -name '*.logs.tgz' \) -mtime +"$TMP_LOGS_DAYS" 2>/dev/null)
if [[ ${#old_tgz[@]} -gt 0 ]]; then
  deleted_count=$((deleted_count + ${#old_tgz[@]}))
  for p in "${old_tgz[@]}"; do
    run_cmd "rm -f \"$p\""
  done
else
  log "No stale tgz artifacts found"
fi

if [[ "$CLEAN_CACHES" -eq 1 ]]; then
  log "Optional cache cleanup enabled"
  run_cmd "sudo apt-get clean"
  run_cmd "npm cache clean --force"
  run_cmd "python3 -m pip cache purge"
fi

if [[ "$DRY_RUN" -eq 0 && -d "$tmp_logs_dir" ]]; then
  run_cmd "find \"$tmp_logs_dir\" -type d -empty -delete"
fi

after_workspace_kb=$(du -sk "$WORKSPACE" | awk '{print $1}')
after_root_pct=$(df -P "$WORKSPACE" | awk 'NR==2{print $5}')
saved_kb=$((before_workspace_kb-after_workspace_kb))

log "Deleted candidates: $deleted_count"
log "After workspace size: $((after_workspace_kb/1024)) MB"
log "Estimated reclaimed: $((saved_kb/1024)) MB"
log "Root filesystem after used=$after_root_pct"

if [[ "$SIZE_BUDGET_MB" -gt 0 ]]; then
  workspace_mb=$((after_workspace_kb/1024))
  if [[ "$workspace_mb" -gt "$SIZE_BUDGET_MB" ]]; then
    log "BUDGET_EXCEEDED workspace=${workspace_mb}MB budget=${SIZE_BUDGET_MB}MB"
    exit 3
  fi
fi

log "DONE"
