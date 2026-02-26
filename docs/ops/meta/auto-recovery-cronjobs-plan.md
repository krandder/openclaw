# T593 — Automatic Recovery Cronjobs Plan (Self-Healing Without Flapping)

Date: 2026-02-26
Parent epic: T591
Owner task: T593

## Goal

Design and stage automatic recovery for core runtime failures with conservative-first behavior, explicit anti-flap controls, deterministic rollback paths, and auditable actions.

## Required Output Mapping

### 1) Failure taxonomy (recoverable incidents)
Delivered via:
- `docs/ops/recovery/failure-taxonomy.md`
- `docs/ops/recovery/detector-inventory.csv`
- `docs/ops/recovery/t616-baseline-metrics.json`

Covered detector families:
- gateway down
- executor stall / orphaning
- stale lane/session
- cron miss / stale jobs
- ingestion lag
- dashboard exporter stale

### 2) Recovery matrix (detector -> action -> cooldown -> escalation -> incident)
Delivered via:
- `docs/ops/recovery/recovery-matrix.md`

Includes:
- trigger conditions
- bounded action per class
- cooldown and retry budgets
- escalation paths
- incident/TASK_LOG expectations
- rollback trigger criteria

### 3) Circuit-breaker design + safe-mode + manual override
Delivered via:
- `docs/ops/recovery/circuit-breaker-policy.md`
- `docs/ops/recovery/operator-overrides.md`

Includes:
- CLOSED / OPEN / HALF_OPEN logic
- threshold windows and open duration
- safe-mode entry/exit criteria
- manual pause/resume/force-recover controls
- authorization and audit requirements

### 4) Verification plan (deterministic simulation + canary + rollback)
Delivered via:
- `docs/ops/recovery/recovery-matrix.md` (verification checklist)
- `docs/ops/recovery/t618-rollback-plan.md`
- Child execution tasks listed below (T620, T638)

Verification stages:
1. policy simulation (no live side effects)
2. guarded canary on one action class at a time
3. rollback drill execution and evidence capture
4. expand scope only after stable windows pass

### 5) Implementation child tasks (high/critical only)
Delivered via child task tree below.

## Child Task Tree and Acceptance Checks

### Core T593 child tasks
- **T616 (critical, review)** — failure taxonomy + detector baseline
  - acceptance: detector inventory, 7-day baseline metrics, recoverable vs non-recoverable classes
- **T617 (critical, review)** — recovery matrix + breaker + override policies
  - acceptance: deterministic matrix, breaker thresholds, safe-mode + operator path
- **T618 (critical, review)** — guarded auto-recovery runner + cooldown controls
  - acceptance: bounded restart logic, state tracking, rollback plan artifact
- **T619 (high, pending)** — telemetry + dashboard visualization
  - acceptance: operator-facing metrics, breaker state visibility, stale detector surfaces
- **T620 (high, pending)** — canary simulation + rollback readiness
  - acceptance: deterministic simulation suite, canary gates, rollback verification report

### Additional implementation splits required by T617 policy
- **T635 (critical, review)** — breaker state engine (per action class)
  - acceptance: state transitions and threshold behavior validated by tests
- **T636 (critical, in-progress)** — audit sink fail-closed enforcement
  - acceptance: no auto/manual action can complete without TASK_LOG + incident write
- **T637 (high, pending)** — operator override command surface + authorization checks
  - acceptance: pause/resume/force-recover with mandatory actor identity + reason
- **T638 (high, pending)** — rollback-trigger automation + integration tests
  - acceptance: rollback triggers deterministic and idempotent under fault scenarios

## Operational Constraints (must remain true)

1. Conservative-first: no aggressive retries.
2. Every automated action must be audited in TASK_LOG + incident stream.
3. No destructive automated actions.
4. Circuit-breaker and safe-mode protections take precedence over throughput.
5. Rollback paths must be executable before broader rollout.

## Rollout Sequence

1. Approve policy artifacts (T616/T617) ✅
2. Merge guarded runner and breaker engine (T618/T635) ✅ pending reviewer acceptance
3. Complete audit fail-closed + override controls (T636/T637)
4. Complete telemetry + canary validation (T619/T620/T638)
5. Enable phased production auto-recovery by action class with monitoring gates

## T593 Completion Criteria

T593 can move to done when:
- all required artifacts above are present and reviewer-approved,
- child tasks T616–T620 and T635–T638 are accepted,
- canary + rollback evidence confirms no flapping loops,
- and audit trail guarantees are validated in integration tests.
