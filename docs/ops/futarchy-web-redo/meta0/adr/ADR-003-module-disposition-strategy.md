# ADR-003: Module Disposition Strategy (Keep / Replace / Deprecate)

- **Status:** Accepted
- **Date:** 2026-02-26
- **Deciders:** META-0 discovery/review group (pending reviewer confirmation)
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
META-0 identified overlapping frontends, unresolved correctness backlog, and dependency reliability risks. A disposition strategy is required to avoid uncontrolled rewrite scope.

Evidence:
- `../module-disposition-matrix.md`
- `../unresolved-issues-migration-backlog.md`
- `../v1-v1_1-scope-freeze.md`

## Decision
Adopt disposition strategy as baseline:

- **Deprecate**: `interface` as primary market frontend (keep only for migration bridge)
- **Keep + harden**: `FAO` contracts, checkpoint indexers, recovery watchdog baseline
- **Replace (incremental or targeted)**:
  - markets terminal UX path
  - townhall product surface
  - deployment control-plane safeguards
  - charts internals behind stable API contract

## Alternatives considered
1. **Full rewrite of all modules**
   - Rejected: excessive migration risk and schedule risk.
2. **Keep all modules, patch-only**
   - Rejected: preserves known structural reliability issues.
3. **Deprecate futarchy-web instead of interface**
   - Rejected: futarchy-web carries active route lineage and explicit carry-over backlog.

## Consequences
### Positive
- Controls rewrite scope while addressing highest-risk components.
- Preserves critical working infrastructure where replacement is unnecessary.

### Negative
- Requires careful migration layer management during overlap period.
- Some technical debt remains in kept modules until hardening milestones complete.

## Rollback / Exit Criteria
- **Rollback trigger:** replacement modules fail MVP reliability gates repeatedly.
- **Rollback action:** temporarily route traffic back to stabilized predecessor module with user messaging.
- **Exit criteria:**
  1. Deprecation path for interface has redirect and support plan.
  2. Replacement modules pass MVP acceptance + NFR gates.
  3. Keep/harden modules meet owner + SLO requirements.
