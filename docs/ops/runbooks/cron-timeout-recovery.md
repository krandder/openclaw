# Cron Timeout Recovery & Post-Incident Verification Runbook

## Purpose
Use this runbook after cron job timeout incidents (e.g., progress ping / host safety monitor) to verify scheduler health, validate payload behavior, and safely rollback job payloads if needed.

## Scope
- Scheduler state verification (`cron status`, `cron list`)
- Job-level timeout diagnostics
- Payload rollback procedure
- Post-fix validation checklist

---

## 1) Quick triage (first 5 minutes)

1. Check scheduler health:
   - `cron status`
   - Confirm scheduler is online and heartbeats are current.
2. List jobs with enabled/disabled flags:
   - `cron list`
3. Identify affected jobs and inspect recent runs:
   - `cron runs` for each impacted job id
4. Capture:
   - timeout window
   - run duration
   - whether failure is deterministic or intermittent

If failures are still active, switch to containment mode (Section 4).

---

## 2) Interpreting `cron list` state

Use these signals to classify status quickly:

- `enabled=true` + recent successful run
  - Normal state.
- `enabled=true` + repeated timeout failures
  - Active incident; payload/runtime likely too heavy for current limits.
- `enabled=false` + intentional from incident response
  - Controlled containment state; confirm owner and re-enable criteria.
- Missing expected job
  - Drift/config risk; recover from known-good definition before changes.

State transitions to watch:
- `enabled -> disabled` without incident note = governance gap.
- Frequent run attempts with no successful completion = capacity or payload design issue.

---

## 3) Timeout verification checklist

For each affected job:

- [ ] Latest run status not `timeout`
- [ ] Two consecutive successful runs
- [ ] Runtime comfortably below timeout threshold (target < 60% of limit)
- [ ] No backlog buildup or delayed trigger chain
- [ ] Output payload remains concise and deterministic

Evidence to record in TASK_LOG:
- run ids checked
- observed durations
- final verification result

---

## 4) Containment and rollback

Use when production behavior is degraded or timeout repeats.

### 4.1 Immediate containment
- Disable only the failing job(s), keep unaffected jobs running.
- If job is user-facing, reduce payload complexity before re-enable.

### 4.2 Payload rollback (safe)
1. Retrieve known-good payload from previous stable config/commit.
2. Compare current vs known-good payload (focus on heavy loops, broad scans, large outputs).
3. Apply rollback payload only (avoid unrelated edits).
4. Keep conservative timeout values that already proved stable.
5. Re-enable job after one manual `cron run` sanity check.

### 4.3 Anti-regression guardrails
- Prefer short, single-purpose cron payloads.
- Split expensive checks into isolated jobs.
- Announce only on state change (avoid noisy full snapshots).

---

## 5) Post-incident closeout

Close incident only when all are true:

- [ ] Incident cause documented in `5WHY.md`
- [ ] Durable decision (if any) appended to `DECISIONS.md`
- [ ] Recovery actions logged in `TASK_LOG.md`
- [ ] Follow-on hardening tasks created/tracked in Taskmaster
- [ ] No timeout recurrences across validation window

Suggested validation window:
- Minimum: 24h or 2 successful scheduled cycles (whichever is longer)

---

## 6) Known incident pattern reference

For timeout incidents involving progress ping / safety monitor:
- Typical fix pattern:
  - increase timeout budgets moderately
  - simplify payload work per run
  - disable announce delivery for non-user-facing checks
- Verification must still prove:
  - run stability
  - no hidden queueing/backpressure
  - no silent failure after temporary recovery

---

## 7) Escalation criteria

Escalate immediately if any condition occurs:
- Timeout persists after rollback to known-good payload
- Scheduler unhealthy globally (not single-job scope)
- More than one critical cron in timeout within same window
- Unknown config drift detected

Escalation packet should include:
- impacted job ids
- first/last failure timestamps (UTC)
- current timeout thresholds
- rollback attempted (yes/no)
- current blocker/dependency required
