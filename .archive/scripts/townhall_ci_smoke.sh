#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_URL="${TOWNHALL_BASE_URL:-http://127.0.0.1:3001}"

cd "$ROOT"

python3 -m py_compile scripts/townhall_mvp_server.py scripts/townhall_proposal_schema.py scripts/townhall_bond_schema.py
python3 -m unittest \
  scripts.tests.test_townhall_proposal_schema \
  scripts.tests.test_townhall_bond_schema \
  scripts.tests.test_townhall_action_endpoints

curl -fsS "$BASE_URL/healthz" >/dev/null
curl -fsS "$BASE_URL/proposals" >/dev/null
curl -fsS "$BASE_URL/bonds" >/dev/null
curl -fsS "$BASE_URL/activity" >/dev/null

echo "TOWNHALL_CI_SMOKE_OK"
