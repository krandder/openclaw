# Circuit Breaker Policy — Recovery Automation

Owner: T617 (Parent: T593)
Status: draft for implementation

## Purpose

Prevent flapping and hidden retry loops by enforcing deterministic breaker states for each recovery action class.

Action classes:
- `gateway-restart`
- `executor-restart`
- `session-rebind-cleanup`
- `cron-force-run`
- `provider-fallback-switch`
- `exporter-restart`

## State Machine

### CLOSED
Normal operation. Auto-actions allowed if detector criteria pass.

### OPEN
Auto-actions blocked for that action class. Only escalation + telemetry allowed.

### HALF_OPEN
Controlled probe mode after open window expires. Exactly one probe action allowed.

State transitions are independent per action class.

## Thresholds

For each action class, track over rolling windows:
- `attempt_count_15m`
- `success_count_15m`
- `failure_count_15m`
- `mean_time_to_recovery_15m`

Default thresholds:
1. **Open breaker** when either condition is met:
   - failures >= 2 in 15 minutes, OR
   - attempts >= 3 in 30 minutes with success rate < 50%
2. **Open duration:** 20 minutes (no auto-action)
3. **Half-open probe:** one action attempt only
4. **Close breaker** if half-open probe succeeds and no detector retrigger for 10 minutes
5. **Re-open breaker** immediately if half-open probe fails

## Safe Mode Interaction

Safe mode is global and has priority over breaker CLOSED state.

Safe mode entry criteria (any):
- 2+ breakers OPEN simultaneously for 10+ minutes
- 1 critical action class re-opened twice within 60 minutes
- manual operator activation

When safe mode is ON:
- block all execution-affecting auto-actions (gateway, executor, cron-force-run, provider-switch)
- allow telemetry/observability-only recovery actions
- require operator override token for blocked actions

Safe mode exit criteria:
- all critical detectors stable for 20 minutes
- no breaker transitions to OPEN in last 20 minutes
- explicit operator resume

## Audit Requirements

Each state transition must emit:
1. TASK_LOG entry
2. incident event (`info` for CLOSED<->HALF_OPEN, `warning` for OPEN, `error` for repeated OPEN loops)

Mandatory transition payload:
- action class
- previous state / next state
- threshold evidence (counters + window)
- safe mode state
- actor (`auto` or operator id)

## Rollback Hooks

Every action class must define rollback command class and trigger:
- trigger: breaker OPEN + repeated failures indicate action path harms stability
- result: disable action class automation and fallback to manual runbook

## Acceptance Tests (policy-level)

- [ ] CLOSED -> OPEN occurs when threshold reached and blocks further auto-actions.
- [ ] OPEN -> HALF_OPEN only after open duration elapsed.
- [ ] HALF_OPEN allows exactly one probe.
- [ ] Probe success closes; probe failure re-opens.
- [ ] Safe mode blocks execution-affecting actions even when class breaker is CLOSED.
- [ ] All transitions generate TASK_LOG and incident records.
