# ADR-005: v1/v1.1 Scope Freeze Governance

- **Status:** Accepted
- **Date:** 2026-02-26
- **Deciders:** META-0 discovery/review group (pending reviewer confirmation)
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
Scope drift risk is high due to broad backlog and multi-surface migration demands. A governance model is required to prevent launch-date erosion.

Evidence:
- `../v1-v1_1-scope-freeze.md`
- `../unresolved-issues-migration-backlog.md`
- `../non-functional-requirements.md`

## Decision
Adopt strict freeze governance:

1. **v1 includes MUST-HAVE only** (migration-critical functionality + reliability/legal gates)
2. **v1.1 includes SHOULD-HAVE stabilization/expansion items**
3. **Deferred bucket remains out of v1/v1.1 unless reviewer explicitly promotes**
4. Any post-freeze scope addition requires displacement of equal delivery weight and reviewer approval

## Alternatives considered
1. **No formal freeze; backlog-priority only**
   - Rejected: encourages uncontrolled expansion.
2. **Hard freeze with zero exception path**
   - Rejected: no mechanism for urgent risk-driven insertions.
3. **Feature-team self-governed scope changes**
   - Rejected: weak global coordination across subdomains.

## Consequences
### Positive
- Predictable release boundaries and lower delivery volatility.
- Better alignment between NFR gates and launch readiness.

### Negative
- Requires active backlog curation and explicit trade-off decisions.
- Can defer useful but non-critical improvements to later waves.

## Rollback / Exit Criteria
- **Rollback trigger:** freeze process blocks urgent risk remediation.
- **Rollback action:** temporary “risk-only override” channel with 24h reviewer decision SLA.
- **Exit criteria:**
  1. v1 launches with zero unresolved MUST-HAVE scope items.
  2. v1.1 backlog starts with approved SHOULD-HAVE list only.
  3. Scope change log exists for all exceptions post-freeze.
