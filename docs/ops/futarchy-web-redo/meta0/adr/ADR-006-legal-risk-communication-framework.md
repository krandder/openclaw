# ADR-006: Legal/Risk Communication Framework Before Final Counsel Text

- **Status:** Proposed (Pending legal counsel + reviewer)
- **Date:** 2026-02-26
- **Deciders:** Pending hermes + counsel
- **Impacted subdomains:** futarchy.ai, townhall.futarchy.ai, fao.futarchy.ai, markets.futarchy.ai

## Context
META-0 requires legal/risk communication requirements now, but final legal wording is not yet counsel-approved. We need a structural implementation decision.

Evidence:
- `../legal-risk-copy-requirements.md`
- `../subdomain-acceptance-criteria.md`

## Decision (Proposed)
Ship a versioned legal-copy framework in v1 with:

1. Contextual disclaimer slots by flow (not footer-only)
2. Versioned policy IDs attached to all high-risk acknowledgements
3. Eligibility/jurisdiction touchpoints at first high-risk action gates
4. Counsel-managed text replacement process without UI architecture changes

## Alternatives considered
1. **Wait for final legal text before implementation**
   - Rejected (proposed): introduces late-stage launch risk.
2. **Generic single disclaimer globally**
   - Rejected (proposed): insufficient for risk/eligibility flow contexts.
3. **Hardcode legal copy in each app independently**
   - Rejected (proposed): high inconsistency and update risk.

## Consequences
### Positive
- Enables compliant-by-structure implementation before final wording is settled.
- Reduces rework when counsel final text arrives.

### Negative
- Requires governance over copy versioning and acknowledgment event retention.
- Potentially more upfront product/legal coordination.

## Rollback / Exit Criteria
- **Rollback trigger:** counsel rejects structural model (e.g., additional mandatory checkpoints required).
- **Rollback action:** switch to revised policy-gate schema while keeping event compatibility adapters.
- **Exit criteria:**
  1. Counsel approves taxonomy + placement model.
  2. High-risk flow acknowledgements are recorded with version IDs.
  3. All four subdomains pass legal/risk placement acceptance checks.
