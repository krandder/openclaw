#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

echo "[T618] Syntax check"
bash -n scripts/watchdog.sh

echo "[T618] Guard unit tests"
python3 -m unittest -q scripts/tests/test_recovery_guard.py

echo "[T618] Watchdog integration tests"
python3 -m unittest -q scripts/tests/test_watchdog_recovery_integration.py

echo "[T618] Dry-run watchdog smoke"
OPENCLAW_STATE_DIR="$ROOT" scripts/watchdog.sh --dry-run --verbose >/tmp/t618_watchdog_dryrun.log 2>&1 || {
  echo "watchdog dry-run failed; tail follows:" >&2
  tail -n 120 /tmp/t618_watchdog_dryrun.log >&2 || true
  exit 1
}

echo "[T618] OK"
