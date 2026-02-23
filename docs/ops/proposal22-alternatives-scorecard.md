# Proposal 22 — Alternatives & Trade-off Scorecard

Date: 2026-02-18 (UTC)
Task: T371
Context sources: `docs/proposal22-current-state.md`, `docs/proposal22-deep-study-workplan.md`

## Scope and assumptions
- Proposal 22 is `closed`, `unsettled`, and already in `futarchy-ready` mode.
- Current bond totals are FOR=300 / AGAINST=120 (net +180).
- Goal here is to compare practical policy/implementation alternatives for what to do next with this proposal state.

## Alternatives considered

### A) Keep current manual settlement flow (operator-triggered)
- Keep proposal lifecycle as-is.
- Settlement remains explicit operator action with documented checks.
- Minimal engineering changes.

### B) Add deterministic guardrails + automation wrapper (recommended candidate)
- Keep manual final authorization, but add deterministic preflight checks and one-command execution wrapper.
- Preconditions (state, totals, required links) validated before any settle/action step.
- Produces auditable logs and rollback-safe dry-run mode.

### C) Move to fully automated state-triggered settlement
- System auto-settles based on state and threshold rules.
- Very low manual overhead once configured.
- Requires stronger safety controls and high confidence in invariants.

## Non-ideas (explicitly rejected for now)
1. **Ad-hoc one-off scripts per proposal** (high ops risk, low repeatability).
2. **Bypassing governance checkpoints because proposal is “just demo”** (creates bad precedent).
3. **Hard-coding proposal-specific overrides in production path** (future maintenance and audit burden).

## Scoring model
Scale: 1 (worst) to 5 (best)

Weights:
- Safety: 30%
- Incentive alignment: 20%
- Governance clarity: 20%
- Complexity (lower implementation risk): 15%
- Ops burden (lower ongoing burden): 15%

| Alternative | Safety | Incentives | Governance | Complexity | Ops burden | Weighted score |
|---|---:|---:|---:|---:|---:|---:|
| A) Manual settlement | 3 | 3 | 4 | 5 | 2 | **3.35 / 5** |
| B) Guardrails + wrapper | 5 | 4 | 5 | 4 | 4 | **4.50 / 5** |
| C) Full automation | 2 | 4 | 3 | 2 | 5 | **3.05 / 5** |

## Rationale (condensed)
- **A** is low engineering effort but is fragile operationally; human steps remain the reliability bottleneck.
- **B** improves safety/governance materially while preserving explicit human authorization for high-stakes transitions.
- **C** can eventually reduce ops load, but right now increases failure blast radius and needs more mature controls/testing.

## Decision signal for T372
Best near-term path: **Alternative B**.

Hand-off inputs for T372:
1. Define deterministic preflight checklist fields and fail-fast behavior.
2. Define the manual authorization gate (who/when/how recorded).
3. Define phase rollout: dry-run -> shadow -> guarded live.
4. Define rollback triggers: invariant break, missing evidence, inconsistent state snapshot.
