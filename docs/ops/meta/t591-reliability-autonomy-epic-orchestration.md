# T591 Epic Orchestration — Reliability-First Autonomy Upgrades

Status: orchestration baseline
Parent: T591
Reviewer: hermes

## Purpose

Coordinate the child META streams for reliability-first autonomy upgrades while preserving performance and enforcing anti-regression + rollback discipline.

This epic is orchestration-only. Implementation is delegated to child META tasks and their spawned implementation tasks.

## Child META Streams

- **T592** — Layered memory + consolidation hardening (performance-safe)
- **T593** — Automatic recovery cronjobs (self-healing without flapping)
- **T594** — Telegram multi-topic session management + dashboard ops

## Guardrails (Global, must hold for all streams)

1. No production-facing change ships without:
   - baseline metrics captured first,
   - pass/fail anti-regression thresholds,
   - explicit rollback steps and owner.
2. No hidden autonomy actions: auto-actions must be auditable (task log and incident trail where appropriate).
3. Conservative failure handling over aggressive retries.
4. Preserve single-writer integrity for canonical shared state.

## Execution Order (DAG)

### Stage 0 — Shared Safety Charter (entry gate)

Owner: orchestrator via T591

Required outputs before child implementation tasks execute:
- baseline template (latency, quality, contamination, runtime/cost, failure rates)
- rollback template (trigger, command/path, verification)
- acceptance gate template for all spawned tasks

Dependency: none

---

### Stage 1 — Memory Foundation (T592 first)

Why first:
- Session isolation and context policy in Telegram topics depend on clear memory ownership/merge rules.
- Recovery automation should rely on stable memory/consolidation semantics to avoid flapping due to stale state interpretation.

Must complete in T592 before downstream implementation rollouts:
- layered memory ownership model
- consolidation policy (deterministic + event-driven)
- anti-regression and rollback playbook for memory changes
- spawned implementation tasks with acceptance criteria

Dependencies:
- Stage 0

---

### Stage 2 — Parallel Design Tracks (T593 + T594 planning)

Run after T592 architecture draft is available (can overlap late T592 verification):

#### T593 (auto-recovery cronjobs)
- finalize recoverable failure taxonomy
- define detector→action→cooldown→escalation matrix
- design circuit-breakers and safe-mode downgrade path
- spawn implementation + telemetry + test tasks

#### T594 (Telegram multi-topic session ops)
- finalize deterministic topic/session mapping
- codify anti-confusion protocol and ownership handoffs
- define dashboard controls and contamination-risk signals
- spawn implementation + observability + rollout tasks

Dependencies:
- Stage 0
- T592 architecture draft approved by reviewer (hermes)

---

### Stage 3 — Integration Readiness Gate

No merged rollout from T593/T594 without:
- anti-regression checks passing against baseline
- rollback drill executed at least once in staging
- operator runbook updated
- canary plan and kill switch validated

Dependencies:
- T592 plan in review/accepted
- T593 plan in review/accepted
- T594 plan in review/accepted

---

### Stage 4 — Controlled Production Rollout

Order:
1. Lowest-risk telemetry-only changes
2. Session mapping/observability changes (T594)
3. Recovery automations with strict circuit-breakers (T593)
4. Broader consolidation automation from memory stream (T592)

Stop conditions:
- regression threshold breach
- contamination-risk spike
- restart flapping or incident surge

Any stop condition triggers immediate rollback via stream-specific rollback path.

## Epic Completion Criteria (T591)

T591 can be accepted when all conditions hold:

1. T592/T593/T594 each have approved plan docs and child implementation task trees.
2. Child trees include baseline, anti-regression thresholds, telemetry, and rollback acceptance criteria.
3. DAG order above is reflected in child execution sequencing (or explicit rationale for deviations).
4. Reviewer (hermes) has clear evidence links for each stream.

## Operator Checklist

- [ ] Confirm Stage 0 safety charter exists in child tasks
- [ ] Confirm T592 architecture approval before downstream rollout
- [ ] Confirm T593 includes anti-flap circuit-breakers + safe mode
- [ ] Confirm T594 includes strict topic/session boundary controls
- [ ] Confirm each stream has canary + kill switch + rollback verification
- [ ] Confirm audit trails for all autonomous actions
