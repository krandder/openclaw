# T683 — Closed-Market Behavior Redesign Spec (`markets.futarchy.ai`)

Status: Draft for review  
Owner: Markets product + design  
Parent: T599 META-4

## 1) Purpose

Define closed-market UI behavior that removes nonsensical probability presentation after trading is no longer active, while preserving user trust, settlement clarity, and historical continuity.

This spec applies to closed-like states across list, detail, and positions surfaces.

---

## 2) Closed-state model

Canonical closed-like states:
- `CLOSED_PENDING_RESOLUTION` (trading halted, awaiting final resolution)
- `RESOLVED_PENDING_PAYOUT` (final outcome known, payout not yet finalized)
- `SETTLED` (outcome and payouts finalized)
- `VOIDED` (market invalidated/canceled)

State source must be canonical backend status; UI must not infer closure from stale client heuristics.

---

## 3) No invalid probability presentation in closed states

### 3.1 Hard prohibition

When market state is any closed-like state, UI must **not** present a live probability value as if tradable.

Disallowed examples in closed-like states:
- primary hero value labeled as "Probability" with percent formatting
- buy/sell implied probability chips
- live odds movement badges implying active price discovery

### 3.2 Allowed residual values

Closed-state surfaces may show historical values only when clearly marked:
- `Last traded probability (historical)`
- `Final resolved outcome` (when resolved/settled)
- `Settlement ratio` (if applicable)

Historical values must include a timestamp and non-tradable label.

---

## 4) Replacement UI elements and rationale

### 4.1 Market list replacements

Replace closed-row probability cell with:
- `Status badge` (`Closed`, `Resolved`, `Settled`, `Voided`)
- `Outcome summary` (if available)
- `Last traded (historical)` small-text value with timestamp (optional)

Rationale: preserve scanability without implying active price.

### 4.2 Market detail replacements

Replace hero probability block with:
- `Current state card` (status + explanatory copy)
- `Outcome/Resolution card` (if resolved)
- `Settlement progress card` (if pending payout)
- `Audit trail link` (resolution event / dispute / void reason)

Rationale: users need closure semantics and settlement certainty, not pseudo-live price.

### 4.3 Positions view replacements

For closed market positions:
- show `position outcome status` (`pending`, `won`, `lost`, `voided`)
- show `estimated/final payout` with confidence label
- show `next action` CTA (e.g., "View settlement details")

Rationale: position holders care about payout state and actions, not obsolete probability.

---

## 5) Copy and labeling rules

Required copy constraints:
- never use present-tense tradable language in closed states (e.g., "is trading at")
- use explicit historical qualifier for pre-close value ("Last traded")
- include state-specific explanation:
  - closed pending resolution: "Trading is closed; final resolution pending"
  - resolved pending payout: "Outcome resolved; payout processing in progress"
  - settled: "Market settled"
  - voided: "Market voided"

---

## 6) Migration impact on existing user expectations

### 6.1 Expected behavior changes

Users accustomed to seeing a probability in all states will now see:
- status/outcome-first cards in closed-like states
- historical value demoted and clearly labeled
- payout and resolution details elevated

### 6.2 Change management

- release note callout in product updates
- in-product tooltip for first exposure to redesigned closed cards
- support FAQ update: "Why probability is hidden after closure"

### 6.3 Backward-compatibility safeguards

- analytics event to track confusion signals (rapid reopen/close loops, help-click spikes)
- temporary educational hint (time-boxed) for 1–2 release cycles

---

## 7) Telemetry and quality checks

Track:
- `% closed-state renders with forbidden probability field` (must be 0)
- click-through on resolution/settlement cards
- support tickets tagged "closed-market probability"
- mismatch incidents between UI state and backend state

Release guard:
- any non-zero forbidden probability render in closed states is release-blocking.

---

## 8) Acceptance mapping (T683)

- **No invalid probability presentation in closed states**
  - Covered in section 3

- **Replacement UI elements and rationale**
  - Covered in section 4

- **Migration impact on existing user expectations**
  - Covered in section 6
