#!/usr/bin/env bash
set -euo pipefail

fail(){ echo "SMOKE_FAIL: $1"; exit 1; }

ROOT="/home/ubuntu/.openclaw"
WORKER_ID="a79546d4-b303-4bf5-938b-b972a6b2ebeb"

detect_host_for_port(){
  local port="$1"
  python3 - "$port" <<'PY'
import re
import subprocess
import sys

port = sys.argv[1]
out = subprocess.check_output(['ss', '-ltn'], text=True)
host = '127.0.0.1'
for line in out.splitlines():
    if f':{port}' not in line:
        continue
    cols = line.split()
    if len(cols) < 4:
        continue
    local = cols[3]
    m = re.search(r'(.+):\d+$', local)
    if not m:
        continue
    cand = m.group(1).strip('[]')
    if cand in ('*', '0.0.0.0', '::'):
        host = '127.0.0.1'
    else:
        host = cand
    break
print(host)
PY
}

step(){ echo "[$1/5] $2"; }

DASH_HOST="$(detect_host_for_port 3000)"
TOWNHALL_HOST="$(detect_host_for_port 3001)"
export DASH_HOST TOWNHALL_HOST

step 1 "openclaw status"
timeout 15 openclaw status >/tmp/openclaw_status_smoke.txt 2>&1 || fail "openclaw status"

step 2 "check cron scheduler health + worker job"
python3 - <<'PY' || exit 1
import json
import pathlib
import time

root = pathlib.Path('/home/ubuntu/.openclaw')
worker_id = 'a79546d4-b303-4bf5-938b-b972a6b2ebeb'

jobs_path = root / 'cron' / 'jobs.json'
if not jobs_path.exists():
    raise SystemExit('SMOKE_FAIL: cron jobs.json missing')

jobs = json.loads(jobs_path.read_text()).get('jobs', [])
worker = next((j for j in jobs if j.get('id') == worker_id), None)
if not worker:
    raise SystemExit('SMOKE_FAIL: worker cron missing')
if not worker.get('enabled', True):
    raise SystemExit('SMOKE_FAIL: worker cron disabled')

runs_path = root / 'cron' / 'runs' / f'{worker_id}.jsonl'
if not runs_path.exists():
    raise SystemExit('SMOKE_FAIL: worker runs jsonl missing')

last_ts = None
for line in runs_path.read_text().splitlines()[::-1]:
    line = line.strip()
    if not line:
        continue
    try:
        row = json.loads(line)
    except Exception:
        continue
    last_ts = row.get('finishedAtMs') or row.get('startedAtMs') or row.get('queuedAtMs') or row.get('runAtMs') or row.get('ts')
    if last_ts:
        break

if not last_ts:
    raise SystemExit('SMOKE_FAIL: worker has no recorded runs')

age_ms = int(time.time() * 1000) - int(last_ts)
if age_ms > 4 * 60 * 60 * 1000:
    raise SystemExit(f'SMOKE_FAIL: worker last run too old age_ms={age_ms}')

print('cron_ok worker_ok age_ms=' + str(age_ms))
PY

step 3 "check dashboard :3000"
python3 - <<'PY' || fail "dashboard_http_check"
import json
import time
import urllib.error
import urllib.request

import os
u=f"http://{os.environ['DASH_HOST']}:3000/"
last_err = None
for _ in range(2):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'openclaw-smoke/1'})
        with urllib.request.urlopen(req, timeout=6) as r:
            body = r.read(20000).decode('utf-8', errors='ignore')
        if 'Taskmaster Dashboard' not in body:
            raise RuntimeError('dashboard_marker_missing')
        print('dashboard_ok')
        raise SystemExit(0)
    except Exception as e:
        last_err = e
        time.sleep(0.6)
raise SystemExit(f'SMOKE_FAIL: dashboard_http_check: {type(last_err).__name__}: {last_err}')
PY

step 4 "check townhall :3001"
python3 - <<'PY' || fail "townhall_http_check"
import json
import time
import urllib.request

import os
u=f"http://{os.environ['TOWNHALL_HOST']}:3001/healthz"
last_err = None
for _ in range(2):
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'openclaw-smoke/1'})
        with urllib.request.urlopen(req, timeout=6) as r:
            d=json.loads(r.read().decode())
        if d.get('ok') is not True:
            raise RuntimeError('ok_false')
        print('townhall_ok')
        raise SystemExit(0)
    except Exception as e:
        last_err = e
        time.sleep(0.6)
raise SystemExit(f'SMOKE_FAIL: townhall_http_check: {type(last_err).__name__}: {last_err}')
PY

step 5 "check gateway daemon status"
timeout 15 openclaw gateway status >/tmp/openclaw_gateway_status_smoke.txt 2>&1 || fail "openclaw gateway status"

echo "SMOKE_OK"