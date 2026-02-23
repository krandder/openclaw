# Proposal 22 Deep Study — Workplan & Evidence Ledger

Parent task: T360
Date: 2026-02-18 (UTC)

## Objective
Build a defensible recommendation for Proposal 22 by combining:
1. Current proposal mechanics and assumptions
2. Alternative designs
3. Trade-off/risk analysis
4. Concrete next-step implementation plan

## Child slice breakdown
- T369 — Build analysis scaffold + evidence ledger (this file)
- T370 — Capture Proposal 22 current-state facts and constraints
- T371 — Generate alternatives + scorecard (security, governance, execution complexity, UX)
- T372 — Final recommendation + migration/implementation checklist

## Evidence ledger
### E1 — Access-path check (current run)
- `web_fetch` against `http://100.71.71.17:3001/proposals?proposalId=22` is blocked by private/internal IP policy.
- Browser control service is currently unreachable from worker context (timeout), so live UI extraction is deferred.

### E2 — Analysis structure defined
- Decision axes locked for comparison:
  - Safety / exploitability
  - Incentive alignment
  - Governance clarity
  - Engineering complexity
  - Operational burden
  - Reversibility / migration risk

## Immediate next actions
1. Restore a working retrieval path for Proposal 22 source state (browser control or exported payload).
2. Fill current-state section with verbatim facts + assumptions.
3. Produce at least 3 alternatives with explicit non-goals.
4. Recommend one path with a phased rollout and rollback triggers.
