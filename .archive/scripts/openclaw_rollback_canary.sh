#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"
SNAP_ROOT="$ROOT/backups/openclaw-upgrade"
SMOKE_SCRIPT="$ROOT/scripts/openclaw_upgrade_canary_smoke.sh"
CONF_DST="/home/ubuntu/.openclaw/openclaw.json"

usage() {
  cat <<'EOF'
Usage: openclaw_rollback_canary.sh [--snapshot <UTC_TS|path>] [--dry-run]

Restores OpenClaw config from a pre-upgrade snapshot and restarts gateway,
then runs smoke checks.

Options:
  --snapshot <id|path>  Snapshot folder name under backups/openclaw-upgrade/
                        (e.g. 20260216T070402Z) or absolute path.
                        Default: newest snapshot directory.
  --dry-run             Print planned actions only; do not mutate runtime.
  -h, --help            Show help.
EOF
}

DRY_RUN=0
SNAP_INPUT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --snapshot)
      SNAP_INPUT="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown arg: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

resolve_snapshot() {
  if [[ -n "$SNAP_INPUT" ]]; then
    if [[ -d "$SNAP_INPUT" ]]; then
      printf '%s\n' "$SNAP_INPUT"
      return 0
    fi
    if [[ -d "$SNAP_ROOT/$SNAP_INPUT" ]]; then
      printf '%s\n' "$SNAP_ROOT/$SNAP_INPUT"
      return 0
    fi
    echo "Snapshot not found: $SNAP_INPUT" >&2
    exit 1
  fi

  local latest
  latest="$(ls -1dt "$SNAP_ROOT"/* 2>/dev/null | head -n1 || true)"
  if [[ -z "$latest" ]]; then
    echo "No snapshots found under $SNAP_ROOT" >&2
    exit 1
  fi
  printf '%s\n' "$latest"
}

SNAP_DIR="$(resolve_snapshot)"
MANIFEST="$SNAP_DIR/manifest.txt"
CONF_SRC="$SNAP_DIR/openclaw.json"

if [[ ! -f "$MANIFEST" ]]; then
  echo "Missing manifest: $MANIFEST" >&2
  exit 1
fi
if [[ ! -f "$CONF_SRC" ]]; then
  echo "Missing config snapshot: $CONF_SRC" >&2
  exit 1
fi

echo "ROLLBACK_SNAPSHOT=$SNAP_DIR"
echo "ROLLBACK_DRY_RUN=$DRY_RUN"

run() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "DRY_RUN: $*"
  else
    "$@"
  fi
}

run cp -f "$CONF_SRC" "$CONF_DST"
run "$ROOT/scripts/ops_gateway_restart_safe.sh"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "DRY_RUN: $SMOKE_SCRIPT"
else
  "$SMOKE_SCRIPT"
fi

echo "ROLLBACK_OK"
