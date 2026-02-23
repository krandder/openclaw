# 5-Whys Incident lifecycle workflow

This document defines the lifecycle states for incidents in `5WHY.md`, and the rules for moving between them.

## Lifecycle states

Use one of these states for every incident:

- **open**: Problem is active or recurrence is still possible; controls not yet implemented.
- **mitigated**: Controls implemented, but **verification period/metrics have not yet passed**.
- **verified**: Verification metrics met over the defined window; no recurrence observed.
- **closed**: Verified and no longer needs active tracking.

Optional:
- **reopened**: Use when an incident previously in verified/closed recurs.

## State transition rules

- `open → mitigated`
  - Allowed when prevention/detection/recovery controls are implemented (or at least one is implemented and the others have a concrete plan + owner + deadline).

- `mitigated → verified`
  - Allowed only when the incident’s **Verification metrics** are satisfied over the stated observation window.

- `verified → closed`
  - Allowed only after **verified**. Closing is an administrative step: it should not happen before verification.

- `verified/closed → reopened`
  - If the same problem signature recurs (same failure class/evidence pattern), reopen and update evidence + 5 whys if needed.
  - Link the recurrence to the previous incident id and reference the new evidence timestamp(s).

## Required fields in each incident

In addition to the template requirements enforced by `scripts/incident_lint.py`, each incident should include:

- **Current status** (at the end):
  - `State: <open|mitigated|verified|closed|reopened>`
  - `Last updated: <UTC timestamp>`
  - `Verification window: <e.g. 7 days or 10 runs>`

## Verification guidance

- Define metrics that are measurable via logs/state, e.g.:
  - “No more than 1 duplicate outbound message per 6h window.”
  - “No more than 2 consecutive identical blockers for a task.”
- If verification depends on a human observation (client UX), treat it as an external dependency and keep state at **mitigated** until confirmed.
