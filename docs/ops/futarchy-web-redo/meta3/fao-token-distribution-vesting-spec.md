# WEBREDO-M3-08 — FAO Token Distribution & Vesting Visualization Spec

Date: 2026-02-26 UTC  
Task: T664  
Parent: T598 (META-3)

## Objective

Define FAO treasury visuals that clearly explain how tokens are distributed and vested, ensuring data model correctness, transparent calculations, edge-case handling for cliffs/early exits, and approachable language for non-technical users.

---

## 1) Data model & calculation rules

- The visualization relies on a single `TokenDistributionRecord` per grant/airdrop with fields: `grantId`, `recipient`, `tokenSymbol`, `totalTokens`, `vestedTokens`, `lockedTokens`, `cliffStart`, `cliffDuration`, `vestingDuration`, `vestingFrequency` (`monthly|quarterly|linear`), `startDate`, `endDate`, `manualAdjustments[]` (`reason`, `delta`, `timestamp`), `status` (`active|paused|completed`).
- **Vesting math:** calculate vested percentage as `min(1, max(0, (now - startDate) / vestingDuration))` for linear schedules; for cliff-based grants, zero vesting occurs until `cliffStart + cliffDuration`, after which linear rules apply. All decimals follow `tokenPrecision` and round toward zero with any leftover recorded in `lockedTokens`.
- **Distribution ledger:** aggregate `airdrops`, `streamed disbursements`, and `buffed` tokens into `distributedToDate`. Show `remainingAllowance = totalTokens - distributedToDate`. `distributedToDate` includes both vested releases and manual top-ups; maintain audit trail via `manualAdjustments` references.
- **Refresh contract:** backend API returns `snapshotId`, `timestampUtc`, and `source` (`scripted-run`, `manual-edit`). Clients compare `snapshotId` to avoid stale UI states; changes to the same grant produce new snapshots instead of mutating old ones.

---

## 2) Cliff & vesting edge cases

- **Delayed cliff:** if a cliff start slips (timestamp > expected), display `Cliff delayed by X days` badge and recalculate projected vesting curve dynamically, shifting future milestones. The badge links to the incident/approval log for the delay.
- **Acceleration / early release:** highlight when an override increases vesting speed (e.g., `accelerationFactor=2`). Show both original schedule and accelerated forecast lines; annotate with `Override reason (operatorId + ticketLink)` per audit requirements.
- **Termination / clawback:** when a grant is terminated mid-vesting, lock future releases and show `clawback pending` indicator. Provide explicit calculations: `clawedTokens = totalTokens - vestedTokens` and `refundRecipient`. Show how clawed tokens re-enter the `available pool` (with timestamped audit note).
- **Multiple cliffs or pauses:** support consecutive cliffs (e.g., `Initial cliff 3 months`, `Performance cliff 1 year`). Visual structure shows stacked barrier lines so viewers see exactly when each phase unlocks. Pauses (status=`paused`) freeze the `vestedTokens` counter and overlay a `Paused at {timestamp}` badge.

---

## 3) Visualization UX for non-technical users

### 3.1 Overview panel
- Show key metrics: `Total allocated`, `Vested today`, `Locked`, `Next milestone`. Use large numbers + short explanations (e.g., `Locked = chưa đến hạn`).
- Provide a `confidence ribbon` (green/yellow/red) summarizing data freshness and verification status (sources match ledger). Tooltip explains `green = snapshot freshed within 5m + audited` etc.

### 3.2 Vesting timeline
- Horizontal timeline with shaded bands representing cliffs/vesting phases; use simple text like `Cliff ends in 3 days` and `Vesting line steady (3%/month)`.
- Overlay current `vestedTokens` pointer and `remaining tokens` area; animate the area gently when updates arrive.
- Hover details: show calculated values (e.g., `Vested so far: 1,250 tokens`, `Projected end: 2027-02-26`). Provide `Explain this number` link expanding a mini FAQ (cliff, frequency, rounding).

### 3.3 Distribution breakdown cards
- Cards for `Grant`, `Schedule`, `Adjustments`, `Next action`. Each card uses plain language (avoid jargon). Example: `Grant: Immediate team incentive – 1,000 tokens allocated; 750 unlocked, 250 still locked`. Include optional `Why this matters` note (e.g., `Locked tokens become available after cliff so contributors stay motivated`).
- `Adjustments` card lists manual overrides with `reason` and `operatorId`, showing how each change impacted totals (delta displayed with ± indicator). Provide `View audit log` link.
- `Next action` card suggests things like `Approve acceleration`, `Notify recipient`, `Plan clawback`, depending on statuses and thresholds (e.g., if `remainingAllowance < 5%`, suggest replenishing pool). Buttons call relevant FAO workflows.

### 3.4 Explanation modal
- Non-technical users can open `How vesting works` modal summarizing concepts: `Total tokens`, `Cliff`, `Minting schedule`, `What happens if you leave early`. Use analogies (e.g., `Think of the cliff as a probation period where nothing vests until you pass it`). Include a deterministic example (with sample numbers) that mirrors the actual grant so values match what they see on screen.

---

## 4) Acceptance mapping

- **Data model & calculation rules:** Section 1 defines `TokenDistributionRecord`, vesting math, rounding rules, and snapshot contract.  
- **Cliff/vesting edge-case handling:** Section 2 handles delayed cliffs, acceleration, clawbacks, pauses, and stacked cliffs with deterministic visual cues.  
- **Explanatory UX for non-technical users:** Section 3 describes the overview cards, timeline, explanation modal, and plain-language text + tooltip guidance to keep the experience readable.

---

## 5) Next steps

1. Implement API (`/fao/distribution/{grantId}`) returning the data model above with snapshot metadata.  
2. Build the visualization components (timeline + cards) using the explanation copy above; tie actions to FAO workflows (approval dialogs, incident links).  
3. Validate rounding/cliff calculations against actual ledger data and include the example explanation in the QA checklists.

Once live, every FAO user can verify token health (who owns what, when it unlocks) without needing to understand vesting math.