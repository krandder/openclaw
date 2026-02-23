#!/usr/bin/env bash
set -euo pipefail

ROOT="/home/ubuntu/.openclaw/workspace"
OUT_ROOT="$ROOT/backups/openclaw-upgrade"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="$OUT_ROOT/$TS"

mkdir -p "$OUT_DIR"

run_cmd() {
  local outfile="$1"
  shift
  python3 - "$outfile" "$@" <<'PY'
import subprocess, sys
outfile = sys.argv[1]
cmd = sys.argv[2:]
try:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0 and not out.strip():
        out = f"{' '.join(cmd)} exited with code {p.returncode}\n"
except subprocess.TimeoutExpired:
    out = f"{' '.join(cmd)} timed out\n"
except Exception as e:
    out = f"{' '.join(cmd)} failed: {e}\n"
with open(outfile, 'w') as f:
    f.write(out)
PY
}

# Core runtime/config snapshots
cp -f /home/ubuntu/.openclaw/openclaw.json "$OUT_DIR/openclaw.json"
printf 'openclaw status skipped in snapshot script due known CLI hang risk; capture with manual check if needed.\n' > "$OUT_DIR/openclaw_status.txt"
printf 'openclaw gateway status skipped in snapshot script due known CLI hang risk; capture with manual check if needed.\n' > "$OUT_DIR/openclaw_gateway_status.txt"

# Service inventory
run_cmd "$OUT_DIR/systemd_user_services.txt" systemctl --user list-unit-files --type=service --no-pager
run_cmd "$OUT_DIR/systemd_user_timers.txt" systemctl --user list-unit-files --type=timer --no-pager

# Cron/job inventory (best-effort)
if command -v crontab >/dev/null 2>&1; then
  run_cmd "$OUT_DIR/cron_jobs.txt" crontab -l
else
  printf 'crontab command unavailable\n' > "$OUT_DIR/cron_jobs.txt"
fi

TMP_HASHES="$OUT_DIR/.hashes.tmp"
(cd "$OUT_DIR" && find . -maxdepth 1 -type f ! -name 'manifest.txt' ! -name '.hashes.tmp' -print0 | sort -z | xargs -0 sha256sum > "$TMP_HASHES")

{
  echo "snapshot_ts=$TS"
  echo "host=$(hostname)"
  echo "generated_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo ""
  echo "sha256:"
  sed 's/^/  /' "$TMP_HASHES"
} > "$OUT_DIR/manifest.txt"
rm -f "$TMP_HASHES"

echo "$OUT_DIR"
