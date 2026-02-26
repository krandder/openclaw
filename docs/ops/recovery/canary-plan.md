# T620 — Recovery Controls Canary Plan

Date: 2026-02-26 UTC  
Parent: T593

## Objective
Validate new recovery controls with low blast radius before any production-wide enablement.

## Hard rule
No production-wide flip unless all canary gates pass.

---

## Evidence snapshot (captured now)

### Command E1
```bash
openclaw status | sed -n '1,120p'
```
Observed (excerpt):
- `Gateway: running (v2026.2.24)`
- `Config status: invalid`

### Command E2
```bash
systemctl --user is-active task-executor.service
systemctl --user is-active task-dashboard.service
```
Observed:
- `active`
- `active`

### Command E3
```bash
systemctl --user status colony-watchdog.service --no-pager -n 30
```
Observed (excerpt):
- `Active: failed (Result: exit-code)`
- `ExecStart=/bin/bash .../scripts/watchdog.sh (code=exited, status=1/FAILURE)`

### Command E4
```bash
journalctl --user -u colony-watchdog.service -n 80 --no-pager
```
Observed (excerpt):
- repeated cycles of `status=1/FAILURE`
- intermittent success windows, then repeated failures again
- one `status=2/INVALIDARGUMENT` event in recent history

### Command E5
```bash
bash scripts/watchdog.sh --dry-run --verbose
```
Observed (full terminal sequence):
- gateway healthy
- executor active
- dashboard active
- pairing ok
- no stuck tasks
- `Dashboard checks: alloc=unknown slo_fail=4 fallback_active=0 human_overdue=0`
- process exit code: `1`

### Command E6
```bash
python3 - <<'PY'
import json
print(json.load(open('data/task-dashboard/exporter-heartbeat.json')))
print(json.load(open('data/cron-health.json'))['summary'])
PY
```
Observed (excerpt):
- exporter heartbeat: `ok=True`
- cron summary: `jobs=4, enabled=1, erroring=0, maxConsecutiveErrors=0`

---

## Phased canary rollout gates

## Phase 0 — Readiness (no control flip)
Duration: 24h

Gate P0.1
- `bash scripts/watchdog.sh --dry-run --verbose` every 15 min (timer or manual loop)
- Pass: >=95% runs exit 0, no repeated `alloc=unknown slo_fail>=1` for >30 min

Gate P0.2
- `colony-watchdog.service` timer executions
- Pass: no more than 1 failed run in 24h

Gate P0.3
- Validate recovery prerequisites
- Pass:
  - task-executor active
  - task-dashboard active
  - exporter heartbeat age <= 180s
  - cron summary `erroring=0`

Abort criteria (Phase 0)
- >3 watchdog failures in 1h
- any critical service down >5 min
- config status remains invalid after owner-confirmed remediation window

## Phase 1 — Single-host canary (limited actions)
Duration: 24–48h

Scope:
- keep new recovery controls active only on canary host/service scope
- no changes to non-canary host(s)

Gate P1.1
- Recovery action success ratio
- Pass: >=90% successful first remediation on injected/simulated failures (see simulation cases)

Gate P1.2
- False-positive ratio
- Pass: <=10% of emitted alerts are adjudicated false positives

Gate P1.3
- MTTR trend
- Pass: median MTTR not worse than baseline during canary period

Abort criteria (Phase 1)
- repeated recover-fail loop detected twice for same failure mode in 6h
- accidental non-canary impact detected
- rollback checklist cannot be executed end-to-end in drill

## Phase 2 — Expanded canary (25% scope)
Duration: 48h

Gate P2.1
- No Sev-1 incidents attributable to new controls
- Pass: 0 Sev-1

Gate P2.2
- Recovery time objective
- Pass: p95 remediation attempt starts <=2 min from detection

Gate P2.3
- SLO burn guard
- Pass: no fast-burn alerts tied to canary control changes

Abort criteria (Phase 2)
- any Sev-1 attributable to recovery control
- SLO fast-burn alert sustained >30 min

## Phase 3 — Production-wide enablement
Allowed only when P0+P1+P2 all passed and signed by reviewer.

---

## Final go/no-go recommendation (backed by current evidence)

### Recommendation now: **NO-GO for production-wide flip**

Rationale:
1. `colony-watchdog.service` currently shows recurrent failure cycles (E3, E4).
2. Dry-run watchdog exits non-zero with `alloc=unknown slo_fail=4` (E5).
3. `openclaw status` reports config invalid (E1), increasing rollout risk.

### Recommendation now: **GO for Phase 0 canary readiness only**

Rationale:
- critical services are active (E2)
- exporter/cron baseline currently healthy (E6)
- safe dry-run path exists for immediate gating without broad blast radius.

Decision threshold to switch to GO for broad enablement:
- 24h stable Phase 0 + 24–48h stable Phase 1 + 48h stable Phase 2, all gates passing, no unresolved abort conditions.
