# PLAN_lane-runtime-migration.md

Date: 2026-02-18

## Objective
Migrate from current cron-driven worker behavior to a lane-runtime architecture continuously, with reversible and useful increments.

## Phase 0 — Baseline + Safety Rails (no authority change)

### P0.1 Runtime baseline dashboard and ownership telemetry
- Show active task, ownerSessionKey, runId, last worker run timestamp, last meaningful delta timestamp.
- Add stale cadence alert if Task worker has no successful run for >12 minutes.
- Output is observability-only; no task execution behavior changes.

### P0.2 TASK_LOG schema upgrade
- Include run-level evidence fields in logs:
  - runId
  - ownerSessionKey
  - reasonCode
  - phaseMarker (legacy/shadow)
- Keep full compatibility with existing Taskmaster log parsing and scripts.

### P0.3 Worker cadence health checks
- Add deterministic checks for:
  - missed cadence windows
  - overlapping run suspicion
  - run-level no-progress anomalies
- Alerts/report only; no execution lock enforcement yet.

## Phase 1 — Shadow Lane Model (read-only)

### P1.1 Shadow lane state persistence
- Create a read-only lane state store derived from current task state:
  - buckets: active, runnable, blocked/waiting
  - timestamps: heartbeatAt, lastProgressAt
  - ownership markers
- No write authority over task statuses in this phase.

### P1.2 Shadow queue classifier + invariants
- Enforce and report invariants in shadow mode:
  - one owner per task lane
  - blocked/waiting lanes excluded from active count
  - queue eligibility checks based on dependencies

### P1.3 Shadow lane observability endpoint/UI
- Expose shadow lane model in dashboard/API.
- Include task->lane mapping and health indicators.

### P1.4 Legacy picker vs shadow dispatcher reconciliation
- Periodically diff current worker picks vs shadow queue recommendations.
- Emit reconciliation report with mismatch reasons.

## Phase 2 — Controlled Activation (authority still guarded)

### P2.1 Activation gates + kill-switch contract
- Define explicit activation gates for shadow->active recommendation usage:
  - gate A: shadow invariants healthy for N consecutive runs
  - gate B: reconciliation mismatch rate below threshold
  - gate C: worker cadence diagnostics healthy
- Add emergency kill-switch behavior:
  - instant fallback to legacy picker path
  - clear operator-visible reason code in logs/dashboard

### P2.2 Candidate lifecycle contract (done-candidate / parent acceptance)
- Implement candidate lifecycle markers without changing final authority semantics:
  - child emits `done_candidate`
  - parent explicit `accept` / `reject`
- Add canonical evidence fields in TASK_LOG for review decisions and rationale.

### P2.3 Nonblocking question routing + parent-first escalation
- Implement parent-first question routing behavior for child lanes:
  - child question recorded and routed to parent lane first
  - only unresolved/critical questions escalate to human
- Default behavior remains nonblocking for non-critical questions.

### P2.4 Controlled canary dispatcher mode
- Add canary mode where shadow recommendation can be selected only when all gates pass.
- Enforce hard fallback to legacy picker on any gate failure.
- Emit drift and fallback metrics to dashboard.

### P2.5 Readiness report + go/no-go checklist
- Produce a deterministic readiness snapshot:
  - gate health, mismatch trend, fallback frequency
  - known risks + rollback instructions
- Output should support operator go/no-go decision in one view.

## Phase 3 — Authority Transition + Recursive Lanes (guarded)

### P3.1 Parent/child contract hardening
- Finalize state transitions for recursive lanes:
  - `in_progress -> done_candidate -> accepted|rejected`
  - enforce parent acceptance as mandatory for child completion.
- Define deterministic rejection/redo flows:
  - reject with `reasonCode`
  - child re-opens with bounded retry counter.

### P3.2 Recursive lane metadata model
- Standardize lane metadata for depth `1..N`:
  - lanePath (e.g., `T420/1/2`)
  - parentLanePath
  - ownerSessionKey
  - runId
  - contractRef (acceptance criteria/artifacts)
- Persist as projection-first model before write authority migration.

### P3.3 Context bundle contract (cold-by-default)
- Define minimal context package per lane run:
  - task summary, dependency snapshot, acceptance contract, artifact links.
- Ban implicit warm-transcript reliance for child lanes.
- Add context-completeness checks + reason codes for missing inputs.

### P3.4 Dispatcher authority transition (incremental)
- Move from legacy picker authority to lane dispatcher in controlled steps:
  1) read-only recommendation (already done)
  2) canary pick for bounded subset
  3) default dispatch with automatic rollback on gate failure.
- Require stable health windows before each authority promotion.

### P3.5 Parallelism + backpressure policy
- Enforce global active-lane cap with explicit reservation logic.
- Block new child dispatch when cap reached unless priority override rule matches.
- Add fairness policy to prevent starvation (age + priority blend).

### P3.6 Failure recovery + idempotency
- Implement lease/heartbeat semantics for active lanes.
- Auto-reclaim stale lanes safely (no duplicate execution side effects).
- Require idempotent replay contract for retryable actions.

### P3.7 Operator controls + runbooks
- Add explicit operator controls:
  - pause/resume dispatcher
  - lane quarantine
  - force fallback to legacy mode
- Publish runbook for incidents, rollback, and forensic evidence collection.

### P3.8 Exit criteria for Phase 3
- Shadow/canary mismatch rate below target for sustained window.
- No unresolved critical invariant violations.
- Documented rollback drills executed successfully.
- Parent acceptance + recursive lane contracts validated in production-like runs.

## Phase 4 — Production Hardening + Session-Claim Authority

### P4.1 Session-claim gate for status transitions
- Enforce `pending -> in-progress` only when lane claim exists:
  - required: `lanePath`, `ownerSessionKey`, active lease heartbeat
- If claim missing:
  - keep task in `pending`
  - emit `reasonCode=session_claim_missing`
  - include evidence in TASK_LOG + dashboard activity feed

### P4.2 Claim lifecycle + lock semantics
- Define deterministic claim states:
  - `claim_requested`, `claim_acquired`, `claim_released`, `claim_expired`
- Add lock conflict behavior:
  - reject second claim while active
  - support explicit takeover policy with operator-only override

### P4.3 Active lane accounting correctness
- Active count derives from claim+lease state, not only task status string.
- Ensure dashboard and picker use same active source of truth.
- Add consistency checks:
  - task says in-progress but no lease
  - lease active but task not in-progress

### P4.4 Review-before-done contract
- Formalize lifecycle:
  - `in-progress -> review -> done`
- Enforce completion gate:
  - only move to `done` from `review` (or explicit override with reasonCode)
- Add acceptance evidence fields required in review:
  - validation summary
  - artifacts
  - parent acceptance/decision marker when applicable

### P4.5 Reliability SLOs + alerting
- Define phase4 SLOs:
  - claim success rate
  - claim-to-start latency
  - stale lease reclaim MTTR
  - fallback frequency
- Add alerts and runbook links for threshold breaches.

### P4.6 Operator controls hardening
- Expand controls:
  - lane pause/resume by lanePath
  - quarantine with TTL and reason
  - forced claim release (audited)
- Ensure all control actions are audit-logged with actor + reason.

### P4.7 Rollout strategy
- Stage A: audit-only (detect violations, no enforcement)
- Stage B: soft-enforce (warn + auto-correct where safe)
- Stage C: hard-enforce (block invalid transitions)
- Rollback always available via forced legacy/fallback control.

### P4.8 Exit criteria
- Zero invalid `pending -> in-progress` transitions for sustained window.
- Active-lane accounting mismatch near-zero.
- Review-before-done path used by default with explicit exceptions.
- No critical incidents from claim/lease enforcement over target window.

## Rollout constraints
- Continuous migration only (no big-bang).
- Every step must be reversible.
- During Phase 0/1, current worker remains execution authority.
- During Phase 2, authority changes are canary-gated with immediate rollback path.
- During Phase 3, authority transition must be staged with hard rollback at every stage.
- During Phase 4, session-claim gating becomes authoritative in staged enforcement mode.

## Current Taskmaster mapping
- New tasks created for this plan decomposition:
  - T447, T448, T449 (Phase 0)
  - T450, T451, T452, T453 (Phase 1)
  - T454, T455, T456, T457, T458 (Phase 2)
- Phase 3/4 planning is defined here; task creation is intentionally deferred unless explicitly requested.

## Scheduling note (current scheme)
- Current picker prioritizes in-progress tasks first.
- Therefore, newly created pending tasks will be executed naturally once active in-progress lane pressure is resolved in the current scheme.
