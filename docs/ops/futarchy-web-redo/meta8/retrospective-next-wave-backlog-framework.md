# T734 — Retrospective + Next-Wave Backlog Framework

Date: 2026-02-28 UTC  
Task: T734  
Parent: T603 (META-8)

## Objective

Define a structured retrospective framework and next-wave backlog capture process after launch, with evidence-driven reflection, explicit action ownership/tracking, and consistent prioritization rubric for follow-on work.

---

## 1) Scope and operating principles

In scope:
- post-launch retrospective sessions for each rollout wave,
- evidence collection and analysis inputs,
- action-item definition, ownership, and tracking,
- next-wave backlog prioritization and handoff.

Principles:
1. evidence before opinion,
2. focus on systems and decisions, not blame,
3. every learning must map to owner + due date or explicit defer decision,
4. backlog priorities must be transparent and reproducible.

---

## 2) Retrospective question set and evidence inputs

## 2.1 Required evidence inputs

Minimum evidence packet before retrospective:
- launch readiness decision record and gate outcomes,
- incident log (severity, timeline, MTTA/MTTR),
- bug bash/hotfix outcomes and rollback events,
- performance/reliability metrics (latency, error, conversion deltas),
- support/escalation ticket themes,
- known-issues register at close of wave.

Evidence freshness rule:
- data sources should reflect full observation window for the wave (including immediate post-launch period).

## 2.2 Core retrospective question set

### Outcome and impact
1. What worked better than expected?
2. What user-impact signals changed positively/negatively?
3. Which goals were met, partially met, or missed?

### Process and execution
4. Which readiness gates were most predictive of outcomes?
5. Where did decision latency cause preventable risk?
6. Which runbooks/checklists were effective or insufficient?

### Reliability and quality
7. What were top failure modes by severity and frequency?
8. Which issues escaped pre-launch validation and why?
9. Did rollback/hotfix protocols operate as designed?

### Security/compliance/legal
10. Were any controls bypassed, ambiguous, or late?
11. Did legal/jurisdiction warnings and policy triggers behave correctly?

### Communication and support
12. Were internal/external updates timely and clear?
13. What user confusion themes appeared repeatedly?

### Forward-looking
14. Which changes will most reduce risk in next wave?
15. Which known debt is acceptable to defer, and under what guardrails?

## 2.3 Evidence-to-question mapping requirement

For each major conclusion, include:
- supporting artifact(s),
- confidence level (`high|medium|low`),
- unresolved uncertainty note (if any).

---

## 3) Action item ownership and tracking rules

## 3.1 Action item schema

Every action item must include:
- action ID,
- concise problem statement,
- expected outcome/metric,
- owner (single accountable person),
- collaborators,
- priority,
- due date,
- dependency links,
- verification criteria,
- status (`open|in_progress|blocked|done|deferred`).

## 3.2 Ownership rules

- no action without an explicit accountable owner,
- owner must acknowledge within 1 business day,
- unowned actions are not accepted into execution backlog,
- blocked actions require blocker reason + escalation target.

## 3.3 Tracking cadence

- weekly review until all P0/P1 retrospective actions resolved or re-baselined,
- overdue actions auto-escalate to reviewer/governance channel,
- status updates must include evidence of progress (not only narrative).

## 3.4 Closure criteria

Action item closes only when:
- verification criteria met,
- evidence link attached,
- reviewer/owner confirms intended outcome achieved.

If outcome not achieved, action reopens or is replaced with revised scoped item.

---

## 4) Backlog prioritization rubric

## 4.1 Priority dimensions

Score each candidate item on 1–5 scale:
- **User impact reduction**
- **Risk reduction** (security/compliance/reliability)
- **Execution urgency** (time sensitivity, next-wave dependency)
- **Effort/complexity** (inverse weight)
- **Confidence** (evidence certainty)

## 4.2 Weighted scoring model

Suggested weighted score:

`PriorityScore = (UserImpact*0.30) + (RiskReduction*0.30) + (Urgency*0.20) + (Confidence*0.10) + ((6-Effort)*0.10)`

Priority bands:
- `>=4.0`: P0 (must include in next wave)
- `3.0–3.9`: P1 (high-value next wave candidates)
- `2.0–2.9`: P2 (scheduled when capacity allows)
- `<2.0`: P3 (defer/park with rationale)

## 4.3 Prioritization guardrails

- any security/compliance action with unresolved high risk cannot be deprioritized below P1 without explicit waiver,
- actions linked to recurring Sev-1/Sev-2 patterns default to P0/P1,
- low-confidence but high-risk items require investigation spike before deferment.

## 4.4 Tie-break policy

If scores tie:
1. choose item with stronger risk reduction,
2. then choose item with stronger next-wave dependency impact,
3. then choose lower effort for faster risk burn-down.

---

## 5) Retrospective ceremony and governance flow

## 5.1 Session flow

1. pre-read evidence packet distribution
2. facilitated review of outcomes and failures
3. root-cause/theme clustering
4. action drafting with owners and verification criteria
5. scoring/prioritization for next-wave backlog
6. reviewer sign-off on final action/backlog set

## 5.2 Required participants

- product owner
- engineering owner
- SRE/platform owner
- QA representative
- security/compliance representative (when applicable)
- reviewer (hermes)

## 5.3 Deliverables after session

- retrospective summary document,
- action register,
- prioritized next-wave backlog slice,
- unresolved questions list with owners.

---

## 6) QA checklist

1. verify retrospective question set covered with evidence references
2. verify all action items have owner/due date/verification criteria
3. verify tracking statuses and escalation rules configured
4. verify prioritization rubric applied consistently to backlog candidates
5. verify final outputs include summary, actions, and scored next-wave backlog

---

## 7) Acceptance mapping (T734)

Literal acceptance strings:
- retrospective question set and evidence inputs
- action item ownership/tracking rules
- backlog prioritization rubric

- **Retrospective question set and evidence inputs**
  - Covered in section 2

- **Action item ownership/tracking rules**
  - Covered in section 3

- **Backlog prioritization rubric**
  - Covered in section 4
