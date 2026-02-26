# ADR-002: Canonical Data Contract and Freshness Budget

- **Status:** Accepted
- **Date:** 2026-02-26
- **Deciders:** META-0 discovery/review group (pending reviewer confirmation)
- **Impacted subdomains:** townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
Current dependency inventory indicates registry/candles data paths are mission-critical, with candles confidence marked red and limited fallback quality.

Evidence:
- `../prod-dependency-inventory.md`
- `../non-functional-requirements.md`
- `../../recovery/failure-taxonomy.md`

## Decision
Use Checkpoint-backed registry/candles GraphQL as canonical runtime data contract for v1, with explicit freshness budgets:

- Registry freshness p95 <= 60s (max 180s)
- Candles freshness p95 <= 90s (max 240s)

All consuming surfaces must treat stale/unknown freshness as first-class state and render degraded-mode UX accordingly.

## Alternatives considered
1. **Direct RPC-first reads for all views**
   - Rejected: high complexity and inconsistent UX latency.
2. **Dual canonical sources (subgraph + checkpoint) without primary**
   - Rejected: increases semantic drift and reconciliation complexity.
3. **Postpone freshness budgets until post-MVP**
   - Rejected: v1 trading reliability needs explicit freshness guarantees.

## Consequences
### Positive
- Unified data expectations for all surfaces.
- Measurable SLO/SLI enforcement for critical user flows.

### Negative
- Strong dependence on data-plane reliability and ownership discipline.
- Requires synthetic probes and degraded-mode UX implementation effort.

## Rollback / Exit Criteria
- **Rollback trigger:** sustained inability to meet freshness budgets with canonical source.
- **Rollback action:** temporary dual-read fallback for affected views with explicit “degraded data” banner.
- **Exit criteria:**
  1. Synthetic probes for `/registry/graphql` and `/candles/graphql` are active.
  2. Freshness SLI reported continuously for 14 days.
  3. No unresolved Sev-1 incident caused by stale index data in a rolling 14-day window.
