# META-0 ADR Index — Futarchy Web Redo

Date: 2026-02-28  
Task: T615

## ADR status legend
- **Accepted**: decision baseline is approved for execution (pending normal review confirmation where noted).
- **Proposed (Pending)**: unresolved decision; requires explicit reviewer/counsel arbitration before treated as final.

## Foundational decision coverage (META-0)
- **Ownership boundaries:** ADR-001
- **Canonical data contracts:** ADR-002
- **Module disposition strategy:** ADR-003
- **Rollout assumptions / cutover policy:** ADR-004

## ADR set

- [ADR-001: Ownership Boundaries and DRI Model](./ADR-001-ownership-boundaries-and-dri-model.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-002: Canonical Data Contract and Freshness Budget](./ADR-002-canonical-data-contract-and-freshness-budget.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-003: Module Disposition Strategy (Keep / Replace / Deprecate)](./ADR-003-module-disposition-strategy.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-004: Rollout Assumptions and Subdomain Cutover Sequencing](./ADR-004-subdomain-cutover-sequencing.md)  
  - Status: **Proposed (Pending reviewer arbitration)**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-005: v1/v1.1 Scope Freeze Governance](./ADR-005-v1-v1_1-scope-freeze-governance.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-006: Legal/Risk Communication Framework Before Final Counsel Text](./ADR-006-legal-risk-communication-framework.md)  
  - Status: **Proposed (Pending legal + reviewer arbitration)**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

## Summary of unresolved ADRs

Unresolved/pending ADRs requiring arbitration before full lock:
1. **ADR-004** (rollout assumptions + cutover sequencing): pending final reviewer decision on phased cutover policy.
2. **ADR-006** (legal/risk framework): pending legal counsel approval of structure and gating assumptions.

## ADR template compliance check

Each ADR in this set contains:
- context
- decision
- alternatives considered
- consequences
- rollback/exit criteria
