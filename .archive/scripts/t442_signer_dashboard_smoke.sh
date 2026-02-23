#!/usr/bin/env bash
set -euo pipefail
ROOT="/home/ubuntu/.openclaw/workspace"
SVC="$ROOT/apps/snapshot-link-signer-dashboard/server.js"
QUEUE="$ROOT/data/snapshot_link_ops.json"
HIST="$ROOT/data/snapshot_link_ops_history.jsonl"

mkdir -p "$ROOT/data"
cat > "$QUEUE" <<'JSON'
{"items":[{"id":"op-smoke-1","status":"pending","action":"upsert","snapshotId":"0xabc","futarchyId":"99"}]}
JSON
: > "$HIST"

node "$SVC" >/tmp/t442_smoke_server.log 2>&1 &
PID=$!
cleanup(){ kill "$PID" >/dev/null 2>&1 || true; }
trap cleanup EXIT
sleep 1

curl -fsS http://127.0.0.1:3002/ >/tmp/t442_ui.html
curl -fsS http://127.0.0.1:3002/api/ops >/tmp/t442_ops_0.json
curl -fsS -X POST http://127.0.0.1:3002/api/ops/transition -H 'content-type: application/json' -d '{"opId":"op-smoke-1","toStatus":"ready_to_sign","actor":"smoke"}' >/tmp/t442_tx_1.json
curl -fsS -X POST http://127.0.0.1:3002/api/ops/transition -H 'content-type: application/json' -d '{"opId":"op-smoke-1","toStatus":"signed","actor":"smoke"}' >/tmp/t442_tx_bad.json || true
curl -fsS http://127.0.0.1:3002/api/ops/history?limit=5 >/tmp/t442_hist.json

python3 - <<'PY'
import json,sys
ops0=json.load(open('/tmp/t442_ops_0.json'))
tx1=json.load(open('/tmp/t442_tx_1.json'))
h=json.load(open('/tmp/t442_hist.json'))
html=open('/tmp/t442_ui.html').read()
assert 'Recent History' in html and 'Operations' in html
assert ops0.get('total')==1
assert tx1.get('ok') is True and tx1.get('to')=='ready_to_sign'
assert h.get('count',0)>=1
print('PASS t442 smoke')
PY

echo "PASS t442_signer_dashboard_smoke"
