#!/usr/bin/env bash
set -euo pipefail

# Smoke tests for scripts/task_dashboard_server.py
#
# Usage:
#   ./scripts/task_dashboard_smoke.sh
#   BASE_URL=http://100.71.71.17:3000 DASH_TOKEN=... ./scripts/task_dashboard_smoke.sh
#
# Note: We avoid writes. The POST test uses an empty note which returns 400 after auth.

BASE_URL="${BASE_URL:-http://100.71.71.17:3000}"
TOKEN="${DASH_TOKEN:-${TASK_DASHBOARD_TOKEN:-}}"

fail() { echo "FAIL: $*" >&2; exit 1; }

echo "[1/3] GET /api/state.json"
curl -fsS "$BASE_URL/api/state.json" > /tmp/task-dashboard-state.json

python3 - <<'PY'
import json
p = '/tmp/task-dashboard-state.json'
with open(p, 'r', encoding='utf-8') as f:
    j = json.load(f)
assert 'generatedAt' in j, 'missing generatedAt'
assert 'counts' in j, 'missing counts'
assert 'tasks' in j, 'missing tasks'
print('state_ok')
PY

if [[ -z "$TOKEN" ]]; then
  echo "NOTE: no DASH_TOKEN provided; skipping POST auth checks."
  exit 0
fi

echo "[2/3] POST /api/task/1/note with wrong token => 401"
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST   -H "Content-Type: application/json"   -H "X-Auth-Token: WRONG"   --data '{"note":""}'   "$BASE_URL/api/task/1/note" || true)
[[ "$code" == "401" ]] || fail "expected 401, got $code"

echo "[3/3] POST /api/task/1/note with correct token + empty note => 400"
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST   -H "Content-Type: application/json"   -H "X-Auth-Token: $TOKEN"   --data '{"note":""}'   "$BASE_URL/api/task/1/note" || true)
[[ "$code" == "400" ]] || fail "expected 400, got $code"

echo "OK"
