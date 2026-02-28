# ADR-004: Rollout Assumptions and Subdomain Cutover Sequencing

- **Status:** Proposed (Pending reviewer arbitration)
- **Date:** 2026-02-28
- **Deciders:** Pending hermes review
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
Current state includes unresolved DNS for some target subdomains and mixed production lineage (`app.futarchy.fi`, auth redirect behavior on townhall). Migration order materially affects blast radius and rollback complexity.

Evidence:
- `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- `../v1-v1_1-scope-freeze.md`
- `../subdomain-acceptance-criteria.md`

## Decision (Proposed)
Adopt a phased rollout policy with explicit assumptions:

### Rollout assumptions
1. Each subdomain can be validated and rolled back independently.
2. Landing (`futarchy.ai`) should not become the canonical router until destination surfaces are stable.
3. MVP gate criteria are authoritative for cutover eligibility (not date pressure).
4. DNS/edge changes are reversible within the same release window.

### Cutover sequence
1. `markets.futarchy.ai` readiness and controlled traffic enablement.
2. `townhall.futarchy.ai` readiness and controlled traffic enablement.
3. `fao.futarchy.ai` readiness and controlled traffic enablement.
4. `futarchy.ai` promoted to canonical router only after all three destination surfaces hold stability windows.

No global “big-bang” DNS switch.

## Alternatives considered
1. **Big-bang multi-subdomain cutover**
   - Rejected (proposed): too much concurrent failure blast radius.
2. **Landing-first cutover before destination stability**
   - Rejected (proposed): may route users into unstable/placeholder flows.
3. **Keep app.futarchy.fi primary indefinitely**
   - Rejected (proposed): blocks intended architecture split and migration closure.

## Consequences
### Positive
- Lower migration risk through staged validation and smaller rollback scope.
- Better attribution of incidents to a specific surface during rollout.

### Negative
- Longer overlap period and temporary routing complexity.
- Requires strict release governance and migration messaging discipline.

## Rollback / Exit Criteria
- **Rollback trigger:** any subdomain fails MVP gates after cutover with unresolved Sev-1/Sev-2 regressions.
- **Rollback action:** DNS/edge routing returns traffic to previous stable entrypoint for that subdomain.
- **Exit criteria:**
  1. Each destination passes `G-MVP-*` and surface-specific `*-MVP-*` criteria.
  2. Cutover checklist is signed for each subdomain.
  3. Post-cutover 72h stability window completes for each surface with no unresolved critical incidents.
