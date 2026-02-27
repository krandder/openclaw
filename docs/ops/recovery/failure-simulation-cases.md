# T620 — Failure Simulation Cases (Canary Safety)

Date: 2026-02-27 (UTC)  
Parent: T593

## Safety constraints
- Canary-only execution; no production-wide flips.
- Prefer dry-run/synthetic injections first.
- Back up any mutated local artifact and restore it in the same session.

---

## Case 1 — Gateway down

Goal: validate gateway-down detection path without stopping live gateway.

Injection used (safe synthetic):
```bash
tmp=$(mktemp)
cp scripts/watchdog.sh "$tmp"
sed -i 's#^HEALTH_URL=.*#HEALTH_URL="http://127.0.0.1:1"#' "$tmp"
bash "$tmp" --dry-run --verbose; echo EXIT:$?
rm -f "$tmp"
```
Observed output:
```text
Checking gateway health...
Gateway: UNHEALTHY
EXIT:1
```
Result: **PASS (detected synthetic gateway down)**.

Abort condition for canary rollout:
- Two failed recovery attempts or unresolved gateway outage >5 minutes.

---

## Case 2 — Executor stall

Goal: validate executor-inactive detection without touching real executor process.

Injection used (safe synthetic):
```bash
OPENCLAW_EXECUTOR_SERVICE=nonexistent-executor.service \
  bash scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
```
Observed output:
```text
Checking executor service...
Executor: NOT ACTIVE (nonexistent-executor.service state=inactive)
EXIT:1
```
Result: **PASS (detected synthetic executor stall)**.

Abort condition for canary rollout:
- Executor not active after restart attempt window (<=2 attempts / 5 minutes).

---

## Case 3 — Cron miss

Goal: validate stale/missed cron heartbeat handling.

Injection used:
```bash
cp data/cron-health.json /tmp/t620-cron-health.backup.json
python3 - <<'PY'
import json
p='data/cron-health.json'
j=json.load(open(p))
j['generatedAt']='2000-01-01T00:00:00+00:00'
json.dump(j, open(p,'w'), indent=2)
print(j['generatedAt'])
PY
```
Observed output:
```text
2000-01-01T00:00:00+00:00
```
Validation probe:
```bash
python3 - <<'PY'
import json
j=json.load(open('data/cron-health.json'))
print('generatedAt=', j.get('generatedAt'))
print('summary=', j.get('summary'))
PY
```
Observed output:
```text
generatedAt= 2000-01-01T00:00:00+00:00
summary= {'jobs': 4, 'enabled': 1, 'erroring': 1, 'maxConsecutiveErrors': 1}
```
Recovery:
```bash
cp /tmp/t620-cron-health.backup.json data/cron-health.json
```
Result: **PARTIAL** — stale condition successfully injected/restored, but watchdog does not yet provide a direct cron-miss detector signal in current run path.

Abort condition for canary rollout:
- Cron stale/miss unresolved >15 minutes.

---

## Case 4 — Exporter stale

Goal: validate stale exporter heartbeat handling.

Injection used:
```bash
cp data/task-dashboard/exporter-heartbeat.json /tmp/t620-exporter.backup.json
python3 - <<'PY'
import json
p='data/task-dashboard/exporter-heartbeat.json'
j=json.load(open(p))
j['ts']='2000-01-01T00:00:00Z'
j['ok']=False
j['error']='simulated stale heartbeat for T620'
json.dump(j, open(p,'w'), indent=2)
print(j['ts'], j['ok'])
PY
```
Observed output:
```text
2000-01-01T00:00:00Z False
```
Validation probe:
```bash
python3 - <<'PY'
import json
print(json.dumps(json.load(open('data/task-dashboard/exporter-heartbeat.json')), indent=2))
PY
```
Observed output (excerpt):
```json
{
  "ts": "2000-01-01T00:00:00Z",
  "ok": false,
  "error": "simulated stale heartbeat for T620"
}
```
Recovery:
```bash
cp /tmp/t620-exporter.backup.json data/task-dashboard/exporter-heartbeat.json
```
Result: **PARTIAL** — stale condition successfully injected/restored; direct watchdog stale-heartbeat gate needs explicit validation once watchdog hard-fail path is fixed.

Abort condition for canary rollout:
- Exporter stale state persists >10 minutes after restore.

---

## Case 5 — Repeated recover-fail loop

Goal: confirm loop detection and rollback trigger readiness.

Evidence command:
```bash
journalctl --user -u colony-watchdog.service -n 20 --no-pager
```
Observed output (excerpt):
```text
... Main process exited, code=exited, status=1/FAILURE
... Failed to start colony-watchdog.service - Colony watchdog health check.
(repeated across consecutive timer runs)
```
Result: **FAIL-SAFE TRIGGERED** — loop is already present; canary advancement must stay frozen.

Abort condition for canary rollout:
- >=3 consecutive failures for same detector class in <=30 minutes.

---

## Consolidated outcome
- Gateway synthetic down: pass.
- Executor synthetic stall: pass.
- Cron miss injection: partial (detection path incomplete under current watchdog behavior).
- Exporter stale injection: partial (same reason).
- Recover-fail loop: active and blocks rollout.

**Overall simulation verdict: NO-GO for canary progression beyond readiness remediation.**

## T620 review packet snippets (Round 3)

### Direct snippet — all required simulation cases
```md
## Case 1 — Gateway down
## Case 2 — Executor stall
## Case 3 — Cron miss
## Case 4 — Exporter stale
## Case 5 — Repeated recover-fail loop
```

### Direct snippet — command + observed output evidence style
Injection used (safe synthetic):
```bash
OPENCLAW_EXECUTOR_SERVICE=nonexistent-executor.service bash scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
```
Observed output:
```text
Executor: NOT ACTIVE ...
EXIT:1
```

### Exact command outputs for auditability
```bash
$ rg -n '^## Case [1-5]|^## Consolidated outcome|Overall simulation verdict' docs/ops/recovery/failure-simulation-cases.md
13:## Case 1 — Gateway down
38:## Case 2 — Executor stall
60:## Case 3 — Cron miss
105:## Case 4 — Exporter stale
153:## Case 5 — Repeated recover-fail loop
174:## Consolidated outcome
181:**Overall simulation verdict: NO-GO for canary progression beyond readiness remediation.**
```

