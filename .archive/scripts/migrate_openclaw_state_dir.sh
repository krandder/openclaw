#!/usr/bin/env bash
set -euo pipefail

# Idempotent helper for T219: migrate mutable OpenClaw state from workspace -> state dir.
# Default mode is dry-run. Use --apply to perform writes.

WORKSPACE_DEFAULT="/home/ubuntu/.openclaw/workspace"
STATE_DIR_DEFAULT="/var/lib/openclaw"
BACKUP_ROOT_DEFAULT="/var/backups/openclaw-state"
OWNER_DEFAULT="ubuntu:ubuntu"
MODE_DEFAULT="750"

WORKSPACE="$WORKSPACE_DEFAULT"
STATE_DIR="$STATE_DIR_DEFAULT"
BACKUP_ROOT="$BACKUP_ROOT_DEFAULT"
OWNER="$OWNER_DEFAULT"
MODE="$MODE_DEFAULT"
APPLY=0
SKIP_BACKUP=0

usage() {
  cat <<EOF
Usage: $0 [options]

Options:
  --workspace <path>     Workspace root (default: $WORKSPACE_DEFAULT)
  --state-dir <path>     Destination state dir (default: $STATE_DIR_DEFAULT)
  --backup-root <path>   Backup root dir (default: $BACKUP_ROOT_DEFAULT)
  --owner <user:group>   Owner for created dirs (default: $OWNER_DEFAULT)
  --mode <octal>         Permissions for created dirs (default: $MODE_DEFAULT)
  --apply                Perform writes (default: dry-run)
  --skip-backup          Skip backup rsync step (apply mode only)
  -h, --help             Show help

Mutable paths migrated:
  workspace/data      -> state-dir/data
  workspace/logs      -> state-dir/logs
  workspace/.taskmaster -> state-dir/taskmaster

Notes:
- This script does NOT rewrite OpenClaw config/systemd env automatically.
- After apply, set OPENCLAW_STATE_DIR to the chosen --state-dir and restart gateway in a maintenance window.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workspace) WORKSPACE="$2"; shift 2 ;;
    --state-dir) STATE_DIR="$2"; shift 2 ;;
    --backup-root) BACKUP_ROOT="$2"; shift 2 ;;
    --owner) OWNER="$2"; shift 2 ;;
    --mode) MODE="$2"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    --skip-backup) SKIP_BACKUP=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

run() {
  if [[ "$APPLY" -eq 1 ]]; then
    echo "+ $*"
    "$@"
  else
    echo "DRY-RUN + $*"
  fi
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }
}

require_cmd rsync
require_cmd install

SRC_DATA="$WORKSPACE/data"
SRC_LOGS="$WORKSPACE/logs"
SRC_TASKMASTER="$WORKSPACE/.taskmaster"

DST_DATA="$STATE_DIR/data"
DST_LOGS="$STATE_DIR/logs"
DST_TASKMASTER="$STATE_DIR/taskmaster"

for src in "$SRC_DATA" "$SRC_LOGS" "$SRC_TASKMASTER"; do
  if [[ ! -d "$src" ]]; then
    echo "Source missing (expected dir): $src" >&2
    exit 1
  fi
done

echo "Mode: $([[ "$APPLY" -eq 1 ]] && echo APPLY || echo DRY-RUN)"
echo "Workspace: $WORKSPACE"
echo "State dir: $STATE_DIR"
echo "Backup root: $BACKUP_ROOT"

run install -d -m "$MODE" "$STATE_DIR" "$DST_DATA" "$DST_LOGS" "$DST_TASKMASTER"
run chown -R "$OWNER" "$STATE_DIR"

TS="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="$BACKUP_ROOT/$TS"
if [[ "$SKIP_BACKUP" -eq 0 ]]; then
  run install -d -m 750 "$BACKUP_DIR"
  run rsync -a --delete "$SRC_DATA/" "$BACKUP_DIR/data/"
  run rsync -a --delete "$SRC_LOGS/" "$BACKUP_DIR/logs/"
  run rsync -a --delete "$SRC_TASKMASTER/" "$BACKUP_DIR/taskmaster/"
else
  echo "Skipping backup (--skip-backup set)."
fi

run rsync -a --delete "$SRC_DATA/" "$DST_DATA/"
run rsync -a --delete "$SRC_LOGS/" "$DST_LOGS/"
run rsync -a --delete "$SRC_TASKMASTER/" "$DST_TASKMASTER/"

echo
echo "Next steps:"
echo "1) Export OPENCLAW_STATE_DIR=$STATE_DIR in the gateway environment."
echo "2) Restart OpenClaw gateway during maintenance window."
echo "3) Smoke-check: openclaw status; verify dashboard, cron list, and task worker logs."
echo "4) Keep backup at: $BACKUP_DIR"
