# WEBREDO-M2-17 — Mobile UX Hardening Spec (Core Governance Flows)

Date: 2026-03-03  
Task: T655  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define mobile-first hardening requirements for Townhall governance flows so proposal creation, voting, verification, and lifecycle review remain reliable, accessible, and low-error on small touch devices.

---

## 1) Core governance flows in scope

Critical paths:

1. Browse proposals list and open detail
2. Create/edit proposal draft
3. Review lifecycle timeline/evidence
4. Vote / bond-bid submit flow
5. Snapshot link verification review
6. Wallet connect + chain switch + signing confirmation

Hardening applies to phones first, then tablet breakpoints.

---

## 2) Breakpoint behavior and interaction constraints

## 2.1 Breakpoint classes

- `xs` (<= 359px)
- `sm` (360–479px)
- `md` (480–767px)
- `lg-mobile/tablet` (768–1023px)

Design contract:
- all core governance flows must be explicitly tested at `xs` and `sm`; desktop-responsive assumptions are not accepted as proxy coverage,
- if viewport width cannot satisfy minimum safe layout for a control group, the flow must degrade to stepwise/fullscreen mode rather than clipping controls.

## 2.2 Layout rules by breakpoint

- `xs/sm`: single-column only; no side-by-side forms/tables
- `md`: optional two-pane only for non-critical read-only sections
- timeline/evidence panels become stacked cards with expandable rows
- sticky bottom action bar for primary actions (`Continue`, `Submit`, `Vote`, `Retry`)

## 2.3 Interaction constraints

- no hover-dependent interactions in mobile layouts
- avoid nested scroll regions where possible
- modal height constrained with internal scrolling + fixed action footer
- prevent accidental destructive actions with secondary confirm step

---

## 3) Critical-path usability criteria

## 3.1 Proposal creation wizard

- all required fields reachable without hidden overflow traps
- step transitions must keep context (auto-scroll to first error)
- autosave status visible and non-blocking
- preview must be readable without horizontal scrolling

## 3.2 Vote/bid flow

- side/amount/risk summary visible before final submit
- simulation and warnings shown inline, not behind tiny icon-only controls
- submit disabled until prerequisites satisfied (wallet, chain, simulation freshness)

## 3.3 Proposal detail lifecycle

- timeline nodes tappable with >=44px touch targets
- evidence panel readable in full-screen sheet mode
- status badges remain visible near key milestones

## 3.4 Snapshot/oracle/status surfaces

- degraded/mismatch alerts persist in top stack area
- status tables collapse to key-value cards with explicit labels

Usability SLO targets (mobile):
- first actionable paint <= 2.5s on baseline mobile profile
- core action completion (create step save / vote submit start) <= 3 taps from visible context where feasible
- no horizontal scrolling on critical forms/tables

Critical-path pass criteria (release gate):
- proposal create step progression must complete with one hand/thumb-only usage on `sm` profile,
- vote/bid pre-submit review must keep side, amount, and risk summary simultaneously visible without extra navigation,
- any blocked CTA must present plain-language unblock reason and direct remediation action.

---

## 4) Touch requirements

- minimum touch target: 44x44px (48x48 preferred for primary actions)
- min spacing between adjacent tappables: 8px
- destructive/primary buttons separated to reduce mis-taps
- gesture conflicts avoided (no swipe-to-dismiss on high-risk confirmation modals by default)

Input ergonomics:
- numeric fields use numeric keypad where possible
- long text fields support clear cursor visibility + toolbar-safe padding
- avoid auto-capitalize/autocorrect in hash/address fields

---

## 5) Keyboard and accessibility requirements

Mobile keyboard handling:
- focused inputs must remain visible above virtual keyboard
- sticky action bars reposition or collapse safely while keyboard open
- no hidden submit buttons behind keyboard

Accessibility baseline:
- WCAG 2.2 AA target for mobile views
- focus order must follow visual order
- all controls have accessible names and state labels
- status/risk alerts announced in live region
- color is not sole indicator for risk/degraded states

Fail-closed accessibility rule:
- critical flow has unlabeled controls, missing state announcements, or unreadable error recovery => release gate fails for affected flow.

Screen reader requirements:
- step indicators read as progress (`Step 2 of 5`)
- timeline nodes expose role + state + timestamp summary
- modal/drawer traps and restores focus correctly

---

## 6) State resilience and recovery on mobile

- preserve in-progress form state on app background/resume
- auto-recover pending tx tracking after tab/app switch
- detect offline/poor network and show explicit degraded guidance
- avoid silent failures when reconnecting after suspension

Recovery UX:
- “Resume draft” prompts
- “Resume pending submission” banner with tx/reference info
- retry actions placed in thumb-reachable bottom area

---

## 7) Performance hardening constraints

- lazy-load non-critical panels (evidence history/details)
- cap heavy chart/table rendering in mobile mode (progressive disclosure)
- reduce animation complexity for low-power devices
- respect `prefers-reduced-motion`

Budget guidance:
- avoid long main-thread tasks > 50ms on critical interactions
- keep bundle chunks for core governance routes within agreed mobile budget envelope

---

## 8) QA matrix for mobile hardening

Minimum matrix:
- iOS Safari (recent + previous major)
- Android Chrome (recent + previous major)
- small-width Android device profile
- iPhone mini/SE width profile

Scenario checks:
- create proposal end-to-end
- vote/bid with simulation warning path
- wallet connect/switch/signing flow
- lifecycle timeline and evidence drawer interaction
- network loss/resume mid-flow

---

## 9) Telemetry hooks for mobile quality

Events:
- `mobile.flow.step_completed`
- `mobile.validation.error_shown`
- `mobile.keyboard.occlusion_detected`
- `mobile.retry.action_used`
- `mobile.degraded.banner_shown`

KPIs:
- mobile funnel completion rates per critical flow
- mobile validation error rate by field
- abandoned flow rate after keyboard open
- retry success rate after network degradation

---

## 10) Acceptance mapping

This spec satisfies T655 acceptance by defining:

- **Breakpoint behavior + interaction constraints**: explicit breakpoint classes, layout rules, and mobile interaction guardrails.
- **Critical-path usability criteria**: measurable criteria for proposal creation, voting/bid, lifecycle, and verification/status flows.
- **Touch/keyboard/accessibility requirements**: concrete touch target, keyboard-safe layout, and WCAG-oriented mobile accessibility requirements.
