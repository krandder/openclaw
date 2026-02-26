# ADR-004: Subdomain Cutover Sequencing and Traffic Migration

- **Status:** Proposed (Pending reviewer arbitration)
- **Date:** 2026-02-26
- **Deciders:** Pending hermes review
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
Current state includes unresolved DNS for some target subdomains and mixed production lineage (`app.futarchy.fi`, auth redirect behavior on townhall). Migration order materially affects risk.

Evidence:
- `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- `../v1-v1_1-scope-freeze.md`
- `../subdomain-acceptance-criteria.md`

## Decision (Proposed)
Use phased cutover sequence:

1. Markets core cutover readiness
2. Townhall flow cutover readiness
3. FAO portal cutover readiness
4. Landing (`futarchy.ai`) as canonical router only after all three destinations pass MVP gates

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
- Lower migration risk through staged validation.
- Easier rollback containment by subdomain.

### Negative
- Longer overlap period and temporary routing complexity.
- Requires strict release governance and messaging discipline.

## Rollback / Exit Criteria
- **Rollback trigger:** any subdomain fails MVP gate after cutover with unresolved Sev-1/Sev-2 regressions.
- **Rollback action:** DNS/edge routing returns traffic to previous stable entrypoint for that subdomain.
- **Exit criteria:**
  1. Each destination passes `G-MVP-*` and surface-specific `*-MVP-*` criteria.
  2. Cutover checklist signed for each subdomain.
  3. Post-cutover 72h stability window without unresolved critical incidents.
