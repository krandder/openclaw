# T620 — Recovery Controls Rollback Checklist

Date: 2026-02-26 UTC  
Parent: T593

## Rollback trigger thresholds

Trigger rollback if any of the following occur during canary:
1. >3 consecutive watchdog failures for same class within 30 minutes
2. Any Sev-1 attributable to new recovery controls
3. Recovery action success ratio <80% over previous 10 attempts
4. Fast-burn error budget alert sustained >30 minutes
5. Canary change impacts non-canary scope

---

## Command sequence (operator runbook)

### Step 0 — Freeze expansion
```bash
# stop rollout progression; keep scope at current canary only
# (organizational control + deploy freeze)
```

### Step 1 — Snapshot current state
```bash
date -u
openclaw status | sed -n '1,120p'
systemctl --user list-units --type=service --all | rg -i 'task|watchdog|openclaw'
journalctl --user -u colony-watchdog.service -n 120 --no-pager
```
Decision threshold:
- if core services already down, prioritize service restore before policy/config rollback.

### Step 2 — Revert recovery-control changes
```bash
# git-level rollback in workspace (adjust commit range as needed)
git -C /home/ubuntu/.openclaw/workspace log --oneline -n 20
# choose rollback target commit and revert
# example:
# git -C /home/ubuntu/.openclaw/workspace revert <commit_sha>
```
Decision threshold:
- if multiple commits are entangled, prefer explicit revert commit over hard reset.

### Step 3 — Restart impacted services in controlled order
```bash
systemctl --user restart openclaw-gateway.service
systemctl --user restart task-dashboard.service
systemctl --user restart task-executor.service
sleep 8
systemctl --user is-active openclaw-gateway.service
systemctl --user is-active task-dashboard.service
systemctl --user is-active task-executor.service
```
Decision threshold:
- all 3 must be active before proceeding.

### Step 4 — Validate watchdog in dry-run first
```bash
bash /home/ubuntu/.openclaw/workspace/scripts/watchdog.sh --dry-run --verbose
```
Decision threshold:
- require exit code 0 for two consecutive runs before re-enabling non-dry execution progression.

### Step 5 — Validate data health probes
```bash
python3 - <<'PY'
import json
print('exporter', json.load(open('/home/ubuntu/.openclaw/workspace/data/task-dashboard/exporter-heartbeat.json')))
print('cron-summary', json.load(open('/home/ubuntu/.openclaw/workspace/data/cron-health.json'))['summary'])
PY
```
Decision threshold:
- exporter `ok=True`
- cron `erroring=0`

### Step 6 — Confirm rollback success
```bash
openclaw status | sed -n '1,120p'
journalctl --user -u colony-watchdog.service -n 80 --no-pager
```
Decision threshold:
- no new repeated recover-fail loop for at least 2 timer intervals
- no new Sev-1/Sev-2 from recovery controls

---

## Escalation and communications

If rollback triggered:
1. Create incident with severity at least `warning` (or higher by impact)
2. Post status update in ops channel with:
   - trigger condition
   - rollback start time
   - rollback completion time
   - residual risk
3. Keep rollout frozen until postmortem + remediation approval

---

## Exit criteria to resume canary

Resume canary only when:
1. Root cause documented
2. Fix validated in dry-run and one limited simulation case
3. Reviewer signs go-ahead for next gate
