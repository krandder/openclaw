# Operator Overrides — Manual Recovery Control

Owner: T617 (Parent: T593)
Status: draft for implementation

## Goals

Provide deterministic manual controls for pause/resume/force-recover without bypassing audit trails.

## Override Modes

1. **PAUSE_AUTOMATION**
   - effect: disables all auto recovery actions globally
   - use when: active incident investigation or suspected bad automation behavior

2. **RESUME_AUTOMATION**
   - effect: re-enables auto recovery if breaker/safe-mode conditions permit
   - use when: incident stabilized and guardrails validated

3. **FORCE_RECOVER(action_class)**
   - effect: executes one recovery action regardless of breaker OPEN state
   - use when: operator has verified action safety and urgency justifies manual intervention

## Required Preconditions

Before any override:
- incident ticket/reference exists
- current detector evidence captured
- operator identity recorded
- expected outcome + rollback plan stated

## Procedure

### A) Pause Automation
1. Set global recovery mode to paused.
2. Emit TASK_LOG + incident (`warning`) with reason and expected pause window.
3. Verify no scheduler loop continues invoking auto actions.

### B) Resume Automation
1. Confirm no critical detector currently breaching threshold.
2. Confirm safe mode exit criteria satisfied (or explicitly overridden).
3. Resume automation and keep enhanced monitoring for 20 minutes.
4. Emit TASK_LOG + incident (`info`) with resume rationale.

### C) Force Recover
1. Capture pre-state: breaker state, retry counters, detector evidence.
2. Execute exactly one manual action.
3. Observe for 10 minutes for re-trigger or collateral failure.
4. If unsuccessful or unstable, invoke rollback path immediately.
5. Emit TASK_LOG + incident (`error` if failed, `warning` if risky success, `info` if clean success).

## Authorization

- Default authorized operators: hermes, orchestrator.
- Any other actor requires explicit temporary authorization in incident notes.
- Overrides must never be anonymous.

## Rollback Rules

Trigger immediate rollback when any occurs post-override:
- same detector retriggers within 5 minutes
- new detector class fires as side effect
- breaker transitions OPEN twice within 20 minutes

Rollback actions:
- set PAUSE_AUTOMATION
- revert changed runtime settings to last known-good
- escalate to hermes for manual coordination

## Backlog (HIGH/CRITICAL only) with acceptance tests

### Existing linked implementation tasks
- **T618 (critical):** guarded auto-recovery runner + cooldown controls
- **T619 (high):** recovery telemetry + dashboard visualization
- **T620 (high):** canary simulation + rollback readiness

### Additional tasks required from this policy
1. **T635 (critical): Recovery breaker state engine implementation**
   - acceptance:
     - per-action-class CLOSED/OPEN/HALF_OPEN transitions validated by tests
     - safe mode precedence enforced
     - threshold windows configurable and validated
2. **T636 (critical): Recovery audit sink enforcement**
   - acceptance:
     - every automated/manual recovery action writes TASK_LOG + incident event
     - missing audit write causes action failure (fail-closed)
3. **T637 (high): Operator override command surface + RBAC checks**
   - acceptance:
     - pause/resume/force-recover commands implemented
     - operator identity and reason mandatory
     - unauthorized override attempts rejected + audited
4. **T638 (high): Rollback trigger automation tests**
   - acceptance:
     - rollback triggers fire under defined conditions
     - rollback paths are deterministic and idempotent
     - integration tests show no hidden auto-retry after rollback
