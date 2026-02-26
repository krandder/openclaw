# T683 — Closed-Market Behavior Redesign Spec

Date: 2026-02-26 UTC  
Parent: T599 (META-4)

## Objective
Redesign closed-market UX so no invalid or misleading probability is shown once a market is no longer actively tradable.

This spec defines:
- prohibited probability presentation for closed states
- replacement UI elements with rationale
- migration expectations for users familiar with prior behavior

Surface:
- `markets.futarchy.ai`

---

## 1) Problem statement

Legacy behavior exposed probability-like values in states where those numbers are no longer actionable or can be semantically invalid (e.g., closed/settled contexts where outcome is fixed or trading halted).

Risks created by legacy behavior:
1. implied live confidence after market closure
2. confusion between final outcome and pre-close probability snapshot
3. mistaken trade expectations on non-tradable markets

---

## 2) Market state taxonomy for display rules

Canonical states:
- `open` (tradable)
- `paused` (temporarily non-tradable)
- `closed` (trading ended, awaiting or completing resolution)
- `settled` (final outcome resolved)
- `voided/cancelled` (invalidated market)

Probability display policy:
- `open`: probability may be shown as primary signal
- `paused`: probability may be shown only with paused qualifier
- `closed`: **probability must NOT be shown as current/live**
- `settled`: **probability must NOT be shown as current/live**
- `voided/cancelled`: **probability must NOT be shown**

---

## 3) No-invalid-probability requirements (hard rules)

1. In `closed`, `settled`, `voided/cancelled` states, remove any UI element labeled or implied as:
- `Current probability`
- `Live odds`
- `Chance now`

2. If historical probability context is needed, it must be explicitly labeled:
- `Final pre-close market-implied probability (historical)`

3. Historical values must be visually secondary to final state/outcome and never styled as actionable.

4. Trade widgets must not render probability-dependent affordances when trading unavailable.

5. API payloads to closed-state UI should expose explicit semantic fields to prevent misuse:
- `tradingStatus`
- `outcomeStatus`
- `finalOutcome` (nullable pre-settlement)
- `finalPreCloseProbability` (optional historical field)

---

## 4) Replacement UI elements and rationale

## 4.1 For `closed` (awaiting final resolution)

Replace probability module with:
1. **Trading Closed status card**
- text: trading ended at timestamp
- rationale: establishes non-tradable state clearly

2. **Resolution Pending card**
- expected resolution window
- latest status update timestamp
- rationale: answers “what happens next?”

3. **Historical Snapshot (optional collapsed section)**
- “Final pre-close market-implied probability”
- clearly marked historical
- rationale: preserves analyst context without implying current value

## 4.2 For `settled`

Replace probability module with:
1. **Final Outcome card (primary)**
- winning outcome
- settlement timestamp
- settlement reference link

2. **Payout/Result summary**
- position impact summary for connected users

3. **Settlement audit link**
- directs to settlement event trace

Rationale: post-settlement users need definitive result and settlement proof, not probabilistic signals.

## 4.3 For `voided/cancelled`

Replace probability module with:
1. **Market Invalidated card**
- void reason code and short explanation
- effective timestamp

2. **Compensation/next-step guidance**
- refund or settlement policy link

Rationale: invalid markets require procedural clarity, not probability context.

---

## 5) Copy framework for closed-state replacements

Required copy principles:
- state-first language (`Closed`, `Settled`, `Invalidated`)
- action clarity (`No trading available`)
- historical qualifiers explicit (`historical snapshot`, `pre-close`)
- no ambiguous confidence framing

Required copy keys (examples):
- `markets.closed.status.headline`
- `markets.closed.status.detail`
- `markets.closed.historicalProbability.label`
- `markets.settled.finalOutcome.headline`
- `markets.voided.reason.label`

---

## 6) Migration impact on existing user expectations

## 6.1 Expected user confusion vectors

1. Users accustomed to seeing a single % may think information was removed.
2. Advanced users may want pre-close probability for analysis.
3. Some users may conflate “closed” with “settled.”

## 6.2 Mitigation plan

1. **Release note + tooltip education**
- announce that closed-state percentage was replaced by status/outcome modules for correctness.

2. **Historical snapshot opt-in**
- keep historical pre-close probability in an explicitly labeled secondary section.

3. **State explanation chips**
- add short definitions for `closed`, `settled`, `voided` in UI help.

4. **Consistency across list/detail/positions**
- closed markets show status badge and never show live probability in all views.

## 6.3 Backward-compatibility guideline

If legacy clients still request `probability` for closed markets:
- API should return null or historical-only field with explicit metadata:
  - `probabilityContext: historical_pre_close`
- avoid silently mapping to live-looking fields.

---

## 7) Route-level behavior requirements

On `/markets` list:
- closed/settled/voided rows show state badge and outcome/next-step summary
- no live probability column value for non-open states

On `/markets/:marketId` detail:
- switch header widget by state per section 4
- hide/disable trade panel when non-tradable
- show risk/status links and settlement/incident references where applicable

On `/positions`:
- for positions tied to closed/settled markets, show lifecycle/result status not probability value

---

## 8) Telemetry and success metrics

Track:
- closed-market detail dwell time
- clicks on historical snapshot section
- support inquiries tagged “closed probability confusion”
- mistaken trade attempts on closed markets (should decrease)

Success criteria:
- significant reduction in closed-state trade attempt errors
- reduced user confusion incidents in support/feedback

---

## 9) QA validation checklist

1. verify no current probability labels render in closed/settled/voided states
2. verify historical snapshot labels include explicit historical qualifier
3. verify list/detail/positions all follow same state semantics
4. verify settlement and invalidation links resolve correctly
5. verify legacy API compatibility path returns non-live semantics

---

## 10) Acceptance check for T683

- No invalid probability presentation in closed states: **Yes** (sections 2–3)
- Replacement UI elements and rationale: **Yes** (section 4)
- Migration impact on existing user expectations: **Yes** (section 6)
