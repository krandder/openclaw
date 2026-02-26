# ADR-001: Ownership Boundaries and DRI Model for Futarchy Web Redo

- **Status:** Accepted
- **Date:** 2026-02-26
- **Deciders:** META-0 discovery/review group (pending reviewer confirmation)
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
META-0 repo and dependency audits found ownership gaps across critical repos and detector surfaces, especially in data/deploy control paths.

Evidence:
- `../repo-ownership-map.md`
- `../prod-dependency-inventory.md`
- `../../recovery/detector-inventory.csv`

Without explicit ownership boundaries, incident MTTR and migration sequencing are unstable.

## Decision
Adopt explicit module ownership boundaries and assign Primary/Backup DRI per boundary:

1. **Markets DRI boundary**: market UI + execution UX + trade correctness
2. **Townhall DRI boundary**: governance lifecycle UX and proposal-state semantics
3. **FAO DRI boundary**: treasury/sale UX and transaction workflows
4. **Data-plane DRI boundary**: checkpoint/subgraphs/charts freshness and correctness
5. **Deploy-control DRI boundary**: orchestrator/deployment gating and rollback

All critical detectors and dependencies must reference a Primary + Backup owner in source-of-truth docs.

## Alternatives considered
1. **Keep informal ownership by repo activity**
   - Rejected: existing gaps are already causing operational ambiguity.
2. **Single owner for all surfaces**
   - Rejected: too much blast radius and low scalability.
3. **Ownership only at repo level**
   - Rejected: cross-repo operational domains (e.g., data plane) require boundary-level ownership.

## Consequences
### Positive
- Clear escalation and accountability chain for incidents and delivery blockers.
- Better execution discipline for v1 scope freeze and migration cutovers.

### Negative
- Initial coordination overhead to define DRIs and backups.
- Requires ongoing maintenance when team composition changes.

## Rollback / Exit Criteria
- **Rollback trigger:** If boundary model materially slows delivery due to over-fragmentation.
- **Rollback action:** Temporarily consolidate to repo-level ownership while preserving critical data/deploy DRIs.
- **Exit criteria:**
  1. Every critical dependency in `prod-dependency-inventory.md` has Primary+Backup owner.
  2. Every detector in `detector-inventory.csv` has owner fields populated.
  3. Incident reports show no “unknown owner” on critical incidents for 14 consecutive days.
