# T620 — Failure Simulation Cases for Recovery Canary

Date: 2026-02-26 UTC  
Parent: T593

## Safety notes
- Run these only in canary scope.
- Do not execute broad production flips from this checklist.
- Capture command output for each step in incident log + run artifact.

---

## Case 1 — Gateway down

Objective: verify gateway-down detection and controlled recovery.

Inject
```bash
systemctl --user stop openclaw-gateway.service
```

Detect
```bash
bash scripts/watchdog.sh --verbose
```
Expected signal: gateway unhealthy detected.

Recover
```bash
systemctl --user start openclaw-gateway.service
sleep 5
openclaw status | sed -n '1,80p'
```
Pass criteria:
- gateway status returns running
- watchdog next run exits 0

Abort trigger:
- gateway does not recover within 2 attempts / 5 minutes.

---

## Case 2 — Executor stall

Objective: verify executor inactivity detection and restart path.

Inject
```bash
systemctl --user stop task-executor.service
```

Detect
```bash
bash scripts/watchdog.sh --verbose
systemctl --user is-active task-executor.service
```
Expected signal: executor inactive detected.

Recover
```bash
systemctl --user start task-executor.service
sleep 5
systemctl --user is-active task-executor.service
```
Pass criteria:
- executor returns active
- no repeated recover-fail loop in next 3 watchdog runs

Abort trigger:
- executor remains inactive after restart attempt.

---

## Case 3 — Cron miss

Objective: verify cron-health miss detection and alerting.

Inject (canary-safe method)
```bash
python3 - <<'PY'
import json, time
p='data/cron-health.json'
j=json.load(open(p))
j['generatedAt']='2000-01-01T00:00:00+00:00'
open(p,'w').write(json.dumps(j))
print('wrote stale generatedAt to',p)
PY
```

Detect
```bash
python3 - <<'PY'
import json
j=json.load(open('data/cron-health.json'))
print(j['generatedAt'])
PY
bash scripts/watchdog.sh --dry-run --verbose
```
Expected signal: cron health stale/miss condition flagged (once detector is wired).

Recover
```bash
# restore from backup or regenerate cron-health via scheduled producer
# (implementation-specific in canary environment)
```
Pass criteria:
- stale condition clears on next run
- no lingering critical alert after data refresh

Abort trigger:
- stale condition remains unresolved >15 minutes.

---

## Case 4 — Exporter stale

Objective: verify stale exporter heartbeat detection.

Inject (canary-safe method)
```bash
python3 - <<'PY'
import json
p='data/task-dashboard/exporter-heartbeat.json'
j=json.load(open(p))
j['ts']='2000-01-01T00:00:00Z'
j['ok']=False
open(p,'w').write(json.dumps(j))
print('wrote stale heartbeat to',p)
PY
```

Detect
```bash
python3 - <<'PY'
import json
print(json.load(open('data/task-dashboard/exporter-heartbeat.json')))
PY
bash scripts/watchdog.sh --dry-run --verbose
```
Expected signal: exporter stale path triggers degraded/fail state (once detector is wired).

Recover
```bash
# restore heartbeat producer output (or restore file backup)
```
Pass criteria:
- heartbeat returns fresh timestamp
- stale alert clears in <=2 watchdog intervals

Abort trigger:
- stale state persists >10 minutes after restore.

---

## Case 5 — Repeated recover-fail loop

Objective: ensure loop breaker and rollback path activate before blast radius grows.

Inject
```bash
# force repeated failing runs in canary by keeping one dependency unavailable
systemctl --user stop task-dashboard.service
for i in 1 2 3; do
  bash scripts/watchdog.sh --verbose || true
done
```

Detect
```bash
journalctl --user -u colony-watchdog.service -n 80 --no-pager
```
Expected signal: repeated `status=1/FAILURE` / recover-fail pattern visible.

Recover
```bash
systemctl --user start task-dashboard.service
sleep 5
systemctl --user is-active task-dashboard.service
bash scripts/watchdog.sh --dry-run --verbose
```
Pass criteria:
- service active
- loop condition cleared in next 2 runs

Abort trigger:
- >3 consecutive recover-fail cycles for same detector class.

---

## Evidence capture template (per case)

Record per run:
1. Timestamp (UTC)
2. Commands executed
3. Raw output snippets
4. Detection latency
5. Recovery latency
6. Pass/fail result
7. Incident ID (if generated)
