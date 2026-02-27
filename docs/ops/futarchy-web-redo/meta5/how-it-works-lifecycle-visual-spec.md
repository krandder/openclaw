# T695 — How-it-works Governance Lifecycle Visual Spec

Date: 2026-02-27 UTC  
Task: T695  
Parent: T600 (META-5)

## Objective

Define the “How it works” section for `futarchy.ai` with a governance lifecycle visual that is:
- aligned to Townhall lifecycle states,
- understandable in under 10 seconds,
- maintainable when governance mechanics evolve.

---

## 1) Scope and UX role

This section appears on the landing page as a concise explanatory bridge between:
- destination cards (Townhall / FAO / Markets), and
- deeper product workflows.

Primary UX purpose:
1. orient first-time users to governance flow,
2. reduce uncertainty before route selection,
3. improve conversion to Townhall and related destinations.

Out of scope:
- full governance policy docs,
- protocol parameter deep dives,
- legal disclosures (linked separately).

---

## 2) Lifecycle model aligned with Townhall states

## 2.1 Canonical step sequence

Lifecycle visual must map directly to Townhall proposal states:

1. **Draft**
   - proposal is being prepared and not yet in active vote/evaluation.

2. **Review / Discussion**
   - community feedback and refinement window.

3. **Active Evaluation**
   - formal evaluation period; key metrics/signals visible.

4. **Decision Window**
   - final decision/voting resolution period.

5. **Approved / Rejected**
   - proposal outcome recorded.

6. **Execution / Archive**
   - approved proposals move toward execution tracking; rejected proposals archived.

## 2.2 State alignment rules

- Each visual step must map 1:1 to canonical Townhall state groupings.
- If Townhall has sub-states, the landing visual should aggregate them into one user-readable step.
- Step labels on landing must not introduce state names absent from Townhall taxonomy.
- Any mismatch between landing step labels and Townhall state mapping is a release blocker.

---

## 3) Copy constraints for clarity

## 3.1 Microcopy rules

For each lifecycle step:
- headline <= 3 words preferred (max 4)
- description <= 90 characters
- plain language, no internal jargon
- active voice, outcome-oriented phrasing

Examples:
- `Draft` — “Idea is prepared for community review.”
- `Active Evaluation` — “Signals and criteria are measured.”
- `Approved / Rejected` — “Outcome is finalized and recorded.”

## 3.2 Clarity guardrails

- Never mix two different tenses across step labels.
- Avoid overloaded terms like “finalization” without user-facing meaning.
- If technical terms are required (e.g., evaluation), include a one-line plain-language clarification.

## 3.3 Accessibility + readability

- copy must remain understandable at Grade 8–10 reading level.
- support localization expansion (no brittle idioms).
- text must fit within card/step container at standard breakpoints without truncating critical terms.

---

## 4) Visual constraints

## 4.1 Structure

Allowed visual patterns:
- horizontal stepper (desktop),
- vertical stacked timeline (mobile),
- optional progressive highlight for “current example step.”

Required:
- numbered sequence indicator,
- directional continuity (left-to-right or top-to-bottom),
- explicit end states (Approved/Rejected + Execution/Archive).

## 4.2 State semantics

Use consistent visual semantics:
- upcoming step: neutral,
- active/current example: emphasized,
- completed: de-emphasized but legible,
- terminal outcomes: distinct but not alarmist.

Do not use color as sole meaning carrier; include icon/label/state text redundancy.

## 4.3 Motion/interaction limits

- animations optional; if used, duration <= 300ms and non-blocking.
- no autoplay sequence that steals focus.
- hover/expand interactions must degrade gracefully on touch devices.

---

## 5) Update process when governance mechanics change

## 5.1 Change triggers

This spec/section must be reviewed when any of the following change:
- Townhall lifecycle state names,
- state transition rules,
- evaluation or decision mechanics,
- execution/archival semantics.

## 5.2 Ownership and workflow

Owners:
- Product owner (source-of-truth lifecycle UX)
- Townhall domain owner (state taxonomy authority)
- Content/Design owner (copy + visual implementation)

Update workflow:
1. Townhall owner proposes taxonomy/mechanics change.
2. Product maps new/changed states to landing lifecycle steps.
3. Design/content update labels + descriptions + visual semantics.
4. QA validates mapping against Townhall current states.
5. Release gate requires sign-off from Townhall + Product owners.

## 5.3 Versioning and audit

For each lifecycle update, record:
- change date,
- previous -> new mapping,
- affected copy/visual components,
- approving owners.

Maintain mapping table in source control and link this spec in PR description.

---

## 6) QA checklist

1. verify each lifecycle step maps to Townhall canonical state groups
2. verify step labels/descriptions pass length and readability constraints
3. verify desktop/mobile visual ordering and semantics
4. verify non-color redundancy for state meaning
5. verify update workflow documented in PR when lifecycle changes are introduced

---

## 7) Acceptance mapping (T695)

- **Lifecycle steps align with Townhall states**
  - Covered in section 2

- **Copy + visual constraints for clarity**
  - Covered in sections 3 and 4

- **Update process when governance mechanics change**
  - Covered in section 5
