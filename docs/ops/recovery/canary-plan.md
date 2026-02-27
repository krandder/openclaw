# T620 — Canary Rollout Plan for Recovery Controls

Date: 2026-02-27 (UTC)  
Parent: T593  
Assignee: analyst  
Reviewer: hermes

## Objective
Validate recovery controls with a strict low-blast-radius rollout before any production-wide enablement.

## Hard guardrails
- No production-wide flip unless all gates pass.
- Canary scope starts on one host/service set only.
- Any abort trigger immediately freezes rollout and executes rollback checklist.

---

## Current evidence (captured 2026-02-27 UTC)

### E1 — Platform status + config health
Command:
```bash
openclaw status | sed -n '1,120p'
```
Observed output (excerpt):
```text
Invalid config at /home/ubuntu/.openclaw/openclaw.json
... Unrecognized key: "streaming"
Gateway ... reachable 69ms
```
Interpretation: gateway is reachable, but config is invalid (risk for rollout).

### E2 — Core service states
Command:
```bash
systemctl --user is-active task-executor.service task-dashboard.service colony-watchdog.service
```
Observed output:
```text
inactive
active
failed
```
Interpretation: executor was inactive and watchdog failed at collection time.

### E3 — Watchdog failure loop
Command:
```bash
journalctl --user -u colony-watchdog.service -n 40 --no-pager
```
Observed output (excerpt):
```text
... Main process exited, code=exited, status=1/FAILURE
... Failed to start colony-watchdog.service - Colony watchdog health check.
(repeated every timer interval)
```
Interpretation: repeated recover-fail loop already present.

### E4 — Dry-run watchdog behavior
Command:
```bash
bash scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
```
Observed output (excerpt):
```text
Checking dashboard SLO + allocation health...
Dashboard checks: unavailable (... HTTP Error 500 ...)
EXIT:1
```
Interpretation: watchdog currently exits non-zero during dry-run, blocking canary gate progression.

### E5 — Data health snapshot
Command:
```bash
python3 - <<'PY'
import json
print(json.load(open('data/task-dashboard/exporter-heartbeat.json')))
print(json.load(open('data/cron-health.json'))['summary'])
PY
```
Observed output:
```text
{'ts': '2026-02-27T16:22:21Z', 'ok': True, 'durationMs': 15240, 'error': ''}
{'jobs': 4, 'enabled': 1, 'erroring': 1, 'maxConsecutiveErrors': 1}
```
Interpretation: exporter heartbeat is fresh, but cron summary is not clean (`erroring=1`).

---

## Phased rollout gates

## Phase 0 — Readiness (no broad enablement)
Duration: 24h

Pass gates:
1. Watchdog stability
   - Command: `bash scripts/watchdog.sh --dry-run --verbose`
   - Requirement: >= 95% successful exits (code 0) across 24h sample; no >2 consecutive failures.
2. Service health
   - `task-executor`, `task-dashboard`, `colony-watchdog` all healthy for 24h.
3. Data health
   - exporter heartbeat age <= 180s; cron summary `erroring=0` and `maxConsecutiveErrors=0`.
4. Config health
   - `openclaw status` contains no config invalid errors.

Abort criteria:
- >3 watchdog failures in 30 min.
- Any core service down >5 min.
- Config invalid persists after remediation attempt.

## Phase 1 — Single-canary execution
Duration: 24–48h

Pass gates:
1. Run all five failure simulations (gateway down, executor stall, cron miss, exporter stale, recover-fail loop).
2. >= 90% first-attempt recovery success on canary.
3. False positive rate <= 10% for recovery alerts.
4. No non-canary side effects.

Abort criteria:
- Repeated recover-fail loop (>=3 consecutive) for same detector class.
- Any accidental impact outside canary scope.
- Rollback drill cannot complete end-to-end.

## Phase 2 — Expanded canary (max 25% scope)
Duration: 48h

Pass gates:
1. 0 Sev-1 incidents attributable to recovery controls.
2. p95 time-to-remediation-start <= 2 min.
3. No sustained SLO fast-burn from canary changes (>30 min).

Abort criteria:
- Any Sev-1 attributable to controls.
- SLO fast-burn >30 min.

## Phase 3 — Broad enablement
Allowed only if Phases 0–2 pass and reviewer signs off.

---

## Launch decision (go/no-go)

**Recommendation: NO-GO for broad enablement.**

Evidence basis:
- E2/E3: watchdog currently in repeated failure state.
- E4: dry-run watchdog exits 1 under current conditions.
- E1: config currently invalid.
- E5: cron health currently degraded (`erroring=1`).

**Limited action allowed now:**
- Continue canary simulation only (safe injection methods) and rollback drills.
- Do not advance beyond Phase 0 until blockers are remediated and re-validated.

## Required follow-up tasks before re-evaluation
- **HIGH:** Fix watchdog non-zero exit behavior (including arithmetic + `set -e` interaction) and prove stable dry-run exit 0 under healthy conditions.
- **HIGH:** Clear config validation errors in `~/.openclaw/openclaw.json` and verify via `openclaw status`.
- **HIGH:** Resolve cron health erroring state (`erroring=1`) and re-run readiness gates.
- **CRITICAL (if broad rollout pressure exists):** Execute rollback drill with signed evidence before any scope expansion.

## T620 review packet snippets (Round 2)

### Direct snippet — phased gates + abort criteria + final decision
```md
## Phase 0 — Readiness
Pass gates: watchdog stability, service health, data health, config health.
Abort: >3 watchdog failures/30m; core service down >5m; config invalid persists.

## Phase 1 — Single-canary execution
Pass gates: run 5 simulations, >=90% first-attempt recovery, <=10% false positives.
Abort: repeated recover-fail loop, non-canary impact, rollback drill incomplete.

## Launch decision (go/no-go)
Recommendation: NO-GO for broad enablement.
```

### Direct snippet — required simulation cases covered
```md
# T620 — Failure Simulation Cases
Case 1 — Gateway down
Case 2 — Executor stall
Case 3 — Cron miss
Case 4 — Exporter stale
Case 5 — Repeated recover-fail loop
```

### Direct snippet — rollback sequence + decision thresholds
```md
# T620 — Rollback Checklist
Step 1: Capture pre-rollback evidence
Step 2: Revert recovery-control changes
Step 3: Restart in safe order
Step 4: Validate watchdog dry-run stability
Step 5: Validate telemetry health
Step 6: Final rollback acceptance
```

### Exact command outputs proving acceptance criteria
```bash
$ rg -n '^## Phase 0|^## Phase 1|^## Phase 2|^## Phase 3|Abort criteria:|Recommendation: NO-GO' docs/ops/recovery/canary-plan.md
83:## Phase 0 — Readiness (no broad enablement)
99:Abort criteria:
104:## Phase 1 — Single-canary execution
113:Abort criteria:
118:## Phase 2 — Expanded canary (max 25% scope)
126:Abort criteria:
130:## Phase 3 — Broad enablement
136:**Recommendation: NO-GO for broad enablement.**

$ rg -n '^## Case 1|^## Case 2|^## Case 3|^## Case 4|^## Case 5|^## Consolidated outcome|Overall simulation verdict' docs/ops/recovery/failure-simulation-cases.md
12:## Case 1 — Gateway down
34:## Case 2 — Executor stall
55:## Case 3 — Cron miss
87:## Case 4 — Exporter stale
123:## Case 5 — Repeated recover-fail loop
145:## Consolidated outcome
152:**Overall simulation verdict: NO-GO for canary progression beyond readiness remediation.**

$ rg -n '^## Step 1|^## Step 2|^## Step 3|^## Step 4|^## Step 5|^## Step 6|^Threshold:' docs/ops/recovery/rollback-checklist.md
20:## Step 1 — Capture pre-rollback evidence
31:## Step 2 — Revert recovery-control changes
40:## Step 3 — Restart in safe order
50:## Step 4 — Validate watchdog dry-run stability
58:## Step 5 — Validate telemetry health
68:## Step 6 — Final rollback acceptance

$ python3 - <<'PY'
from pathlib import Path
p1=Path('docs/ops/recovery/canary-plan.md').read_text()
p2=Path('docs/ops/recovery/failure-simulation-cases.md').read_text()
p3=Path('docs/ops/recovery/rollback-checklist.md').read_text()
print('has_go_no_go', 'Recommendation: NO-GO' in p1)
for k in ['gateway down','executor stall','cron miss','exporter stale','recover-fail loop']:
    print(k, k in p2.lower())
print('rollback_steps_present', all(f'## Step {i}' in p3 for i in range(1,7)))
PY
has_go_no_go True
gateway down True
executor stall True
cron miss True
exporter stale True
recover-fail loop True
rollback_steps_present True
```

