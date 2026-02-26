# Recovery Matrix — Deterministic Self-Healing Policy

Owner: T617 (Parent: T593)
Status: draft for implementation

> Reconciliation note: Baseline detector inventory from T616 is now available (`failure-taxonomy.md`, `detector-inventory.csv`, `t616-baseline-metrics.json`). Keep this matrix aligned with those artifacts before implementation freeze.

## Global Policy (applies to all detectors)

1. **Conservative-first:** max 1 automated action per detector cycle unless explicitly allowed.
2. **Auditability required:** every detector fire and recovery action must append to `team/TASK_LOG.md` and emit `incident.py` entry (severity based on impact).
3. **No hidden loops:** retries are bounded by per-path retry budgets and circuit-breaker state.
4. **Rollback-ready:** each action path has explicit rollback trigger and command class.
5. **Escalation over churn:** once retry budget is exhausted, system escalates; no silent background retries.

## Severity Model

- **SEV-1:** user-facing outage or core automation unavailable.
- **SEV-2:** degraded operation with fallback still available.
- **SEV-3:** partial degradation/non-critical lag.

## Recovery Matrix

| Detector | Trigger condition | Automated action | Cooldown | Retry budget (rolling 30m) | Escalation | Incident policy | Rollback criteria |
|---|---|---|---|---|---|---|---|
| Gateway down | `openclaw status` or health probe fails 2 consecutive checks (>=60s apart) | `gateway restart` once | 10 min | max 2 restarts | Freeze auto-restarts; escalate SEV-1 to hermes | incident `error` on first fail, `critical` on exhausted budget | If restart causes repeated crash (<3 min uptime twice), rollback to previous known-good config/service state |
| Task executor stall | No task state transitions + stale executor heartbeat >5 min while queue non-empty | restart task-executor process once | 15 min | max 2 restarts | Escalate SEV-2; switch scheduler to safe mode (no auto-dispatch bursts) | incident `warning` then `error` if repeated | If restart correlates with queue corruption/duplicates, disable auto-dispatch and restore from last consistent state export |
| Stale lane/session | session lock stale >10 min and no active process | run lock cleanup + session rebind once | 20 min | max 2 actions | Escalate SEV-3 for manual inspection | incident `warning`; include affected session keys | If cleanup causes cross-session contamination signals, revert rebind and quarantine session |
| Cron miss (critical jobs) | expected run missed by >2x interval | one forced `cron run` for affected job | 30 min | max 1 forced run | Escalate SEV-2; disable job if still failing | incident `warning`; `error` if failed forced run | If forced run induces timeout loop, disable job and restore known-good payload |
| Ingestion lag (data feeds) | lag exceeds SLO threshold for 10 min | switch to fallback provider chain once | 30 min | max 2 provider switches | Escalate SEV-2; hold user-facing freshness-dependent actions | incident `warning`; include lag metrics and provider | If fallback reduces data integrity (schema mismatch), rollback to previous provider + stale-data banner |
| Dashboard exporter stale | exporter age >10 min | restart exporter worker once | 15 min | max 2 restarts | Escalate SEV-3 to operator | incident `info` first, `warning` on repeat | If restart spikes resource usage or causes dashboard errors, disable exporter and use last stable snapshot |

## Cross-Detector Collision Rules

1. If **2+ detectors** fire within 15 minutes, suppress non-SEV-1 auto-actions and escalate coordinated incident.
2. If any detector enters **breaker OPEN**, no additional auto-action of same class until half-open criteria are met.
3. During **safe mode**, only telemetry repair actions are allowed automatically; execution-affecting actions require operator override.

## Action Logging Contract (required fields)

Each auto-action log entry must include:
- timestamp (UTC)
- detector id + trigger evidence
- action id + command class
- breaker state before/after
- cooldown expiry
- retry budget counters
- operator override flag
- rollback trigger flag (true/false)

## Verification Checklist

- [ ] Simulate each detector trigger and verify a single bounded action occurs.
- [ ] Verify cooldown enforcement blocks repeated actions.
- [ ] Verify retry budget exhaustion transitions to escalation with no further auto-retry.
- [ ] Verify TASK_LOG + incident entries are emitted for every auto-action.
- [ ] Verify rollback criteria are testable and documented in runbooks.
