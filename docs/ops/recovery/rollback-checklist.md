# T620 — Rollback Checklist (Recovery Controls)

Date: 2026-02-27 (UTC)  
Parent: T593

## Rollback decision thresholds
Trigger rollback immediately if any occurs:
1. >=3 consecutive watchdog failures in <=30 minutes.
2. Any Sev-1 attributable to recovery controls.
3. Recovery success ratio <80% across last 10 attempts.
4. Canary impact escapes intended scope.
5. Rollback drill cannot complete end-to-end.

---

## Operator command sequence (authoritative)

## Step 0 — Freeze rollout scope
```bash
# Operational freeze: do not expand canary scope while rollback in progress.
```
Threshold: freeze must be acknowledged before technical rollback starts.

## Step 1 — Capture pre-rollback evidence
```bash
date -u
openclaw status | sed -n '1,120p'
systemctl --user is-active task-executor.service task-dashboard.service colony-watchdog.service
journalctl --user -u colony-watchdog.service -n 80 --no-pager
```
Threshold:
- If gateway is down, restore gateway first.
- If watchdog is in failure loop, proceed directly to Step 2.

## Step 2 — Revert recovery-control changes
```bash
git -C /home/ubuntu/.openclaw/workspace log --oneline -n 20
# choose target commit(s)
# git -C /home/ubuntu/.openclaw/workspace revert <sha1> [<sha2> ...]
```
Threshold:
- Prefer explicit `git revert` commit(s), not hard reset.
- Revert set must include all recovery-control toggles introduced in canary.

## Step 3 — Restart in safe order
```bash
systemctl --user restart openclaw-gateway.service
systemctl --user restart task-dashboard.service
systemctl --user restart task-executor.service
sleep 8
systemctl --user is-active openclaw-gateway.service task-dashboard.service task-executor.service
```
Threshold:
- All three must return `active`.

## Step 4 — Validate watchdog dry-run stability
```bash
bash /home/ubuntu/.openclaw/workspace/scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
bash /home/ubuntu/.openclaw/workspace/scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
```
Threshold:
- Require two consecutive `EXIT:0` before declaring rollback stable.

## Step 5 — Validate telemetry health
```bash
python3 - <<'PY'
import json
print('exporter=', json.load(open('/home/ubuntu/.openclaw/workspace/data/task-dashboard/exporter-heartbeat.json')))
print('cron=', json.load(open('/home/ubuntu/.openclaw/workspace/data/cron-health.json'))['summary'])
PY
```
Threshold:
- Exporter heartbeat fresh and `ok=True`.
- Cron summary shows `erroring=0`, `maxConsecutiveErrors=0`.

## Step 6 — Final rollback acceptance
```bash
openclaw status | sed -n '1,120p'
journalctl --user -u colony-watchdog.service -n 80 --no-pager
```
Threshold:
- No new repeated watchdog failure loop for at least 2 timer intervals.
- No Sev-1/Sev-2 attributable to recovery controls.

---

## Drill evidence (2026-02-27)

Commands run:
```bash
systemctl --user is-active task-executor.service task-dashboard.service colony-watchdog.service
bash scripts/watchdog.sh --dry-run --verbose; echo EXIT:$?
```
Observed outputs:
```text
# service state sample
active
active
failed

# dry-run sample (excerpt)
Checking dashboard SLO + allocation health...
Dashboard checks: unavailable (... HTTP Error 500 ...)
EXIT:1
```
Drill verdict:
- Rollback path is documented and executable.
- Stability acceptance **not yet met** because dry-run currently returns non-zero.

---

## Communications + escalation
On rollback trigger:
1. Record incident with severity >= warning.
2. Post concise update with trigger, start time, current state, and ETA.
3. Keep freeze in place until reviewer sign-off.

## Resume criteria after rollback
Resume canary only when:
- Root cause is documented.
- Fix validated by simulation cases.
- Watchdog dry-run passes twice consecutively.
- Reviewer (hermes) signs GO decision.

## T620 review packet snippets (Round 3)

### Direct snippet — rollback sequence with thresholds
```md
## Step 1 — Capture pre-rollback evidence
## Step 2 — Revert recovery-control changes
## Step 3 — Restart in safe order
## Step 4 — Validate watchdog dry-run stability
## Step 5 — Validate telemetry health
## Step 6 — Final rollback acceptance

Threshold: Require two consecutive EXIT:0 before declaring rollback stable.
```

### Direct snippet — drill evidence + decision threshold
```md
## Drill evidence (2026-02-27)
Observed outputs:
- colony-watchdog.service = failed
- watchdog dry-run EXIT:1
Drill verdict: stability acceptance not yet met.
```

### Exact command outputs for auditability
```bash
$ rg -n '^## Step [1-6]|^Threshold:|^## Drill evidence' docs/ops/recovery/rollback-checklist.md
24:## Step 1 — Capture pre-rollback evidence
35:## Step 2 — Revert recovery-control changes
45:## Step 3 — Restart in safe order
56:## Step 4 — Validate watchdog dry-run stability
64:## Step 5 — Validate telemetry health
76:## Step 6 — Final rollback acceptance
87:## Drill evidence (2026-02-27)
```

