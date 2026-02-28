# WEBREDO-M2-07 — Bond/Bid Placement UX Spec (Yes/No) with Simulation

Date: 2026-02-26  
Task: T645  
Parent: T597 (META-2)

## Objective

Specify a consistent UX for placing YES/NO bond bids that is simulation-first, risk-transparent, and resilient through post-submit reconciliation.

---

## 1) User flow overview

Primary flow:

1. Select side (`YES` or `NO`)
2. Enter bid/bond amount
3. Run pre-submit simulation
4. Review execution preview + risk panel
5. Confirm and submit transaction
6. Track submit/confirm/reconcile lifecycle

Secondary flows:
- approve allowance if needed
- adjust slippage settings
- retry from recoverable failure states

---

## 2) Form model and guardrails

Inputs:
- `side`: required enum (`yes|no`)
- `amount`: required positive numeric
- `maxSlippageBps`: optional (default from profile)
- `advanced.maxGas` (optional)

Field-level validations:
- amount > 0
- amount <= available balance
- amount >= min protocol amount
- side required
- slippage within allowed bounds (`min <= value <= max`)

Guardrails:
- disable submit until simulation succeeds and is fresh
- if wallet/chain mismatch, block with explicit resolution CTA
- prevent duplicate submits using intent idempotency key

---

## 3) Simulation data requirements

Simulation payload must include:

- estimated output position size (`yes/no shares` or equivalent)
- effective execution price
- expected price impact (%)
- min received / worst-case outcome under slippage
- fee breakdown (protocol + routing + gas estimate)
- post-trade position projection
- post-trade balance projection
- risk indicators:
  - high impact threshold exceeded
  - thin liquidity warning
  - stale quote warning
- simulation metadata:
  - simulation timestamp
  - source block / quote version
  - validity window (TTL)

Simulation freshness policy:
- simulation considered stale after configurable TTL (e.g., 20–30s)
- stale simulation requires automatic re-simulate before submit

Failure cases from simulation:
- revert/insufficient liquidity
- allowance shortfall
- balance shortfall
- unsupported market state

UI handling:
- show structured failure reason and recovery action (`reduce amount`, `switch side`, `approve`, `refresh quote`)

---

## 4) Slippage / impact / risk communication

## 4.1 Risk panel (always visible post-simulation)

Display:
- `Expected execution price`
- `Worst-case execution price`
- `Price impact %`
- `Slippage tolerance`
- `Estimated fees`
- `Net position change`

## 4.2 Severity thresholds

- Low impact: <= 1%
- Medium: >1% and <=3%
- High: >3% and <=7%
- Critical: >7%

Behavior:
- medium/high: warning banner
- critical: require explicit confirmation checkbox (`I understand high impact risk`)

## 4.3 Slippage messaging

- if expected impact near tolerance, show “High chance of execution failure at current tolerance”
- offer quick actions:
  - increase tolerance (within safe caps)
  - reduce amount
  - split order suggestion

## 4.4 Stale market warning

If quote/simulation is stale:
- block submit button
- CTA: `Recalculate`
- explain stale timestamp and possible mismatch risk

---

## 5) Submit/confirm/reconcile lifecycle states

Canonical states:
- `idle`
- `simulating`
- `simulation_failed`
- `ready_to_submit`
- `submitting`
- `submitted`
- `confirming_onchain`
- `confirmed`
- `reconciling`
- `reconciled`
- `recoverable_error`
- `terminal_error`

Safe path extension:
- `safe_pending_execution` between `submitted` and `confirming_onchain`

UI requirements:
- progress stepper visible through lifecycle
- transaction references shown (`txHash` or `safeTxHash`)
- allow leaving page while preserving lifecycle tracking state

---

## 6) Post-submit reconciliation states (required)

Post-confirmation reconciliation outcomes:

1. `reconcile_ok`
   - balances + positions + activity feed aligned
2. `reconcile_pending_index`
   - onchain confirmed, indexer not yet caught up
3. `reconcile_partial`
   - some views updated, others delayed
4. `reconcile_mismatch`
   - conflicting amounts/prices across sources
5. `reconcile_failed`
   - reconciliation could not complete

UI behavior:
- `pending_index/partial` -> non-terminal amber state with background retry
- `mismatch` -> red state + operator/report CTA + evidence links
- never mark “final success” until at least `reconcile_ok` OR explicit `pending_index` label is shown

---

## 7) Failure and recovery UX

Failure classes:
- user rejected signature
- approval required/failed
- simulation revert
- submit RPC error
- confirmation timeout
- reconciliation mismatch

Recovery actions:
- `retry_simulation`
- `approve_then_retry`
- `retry_submit`
- `resume_tracking`
- `open_explorer`
- `report_issue`

Retry policy UX:
- show retry count and next retry ETA for auto-retry phases
- avoid silent looping retries for submit/sign phases

---

## 8) Accessibility requirements

- side selector keyboard accessible with clear selected state
- risk severity not color-only (icon + text)
- simulation status announced via live region
- progress timeline and errors screen-reader navigable

---

## 9) Telemetry hooks

Events:
- `bond_bid.side_selected`
- `bond_bid.amount_changed`
- `bond_bid.simulation.started|success|failed`
- `bond_bid.risk.warning_shown`
- `bond_bid.submit.started|success|failed`
- `bond_bid.reconcile.ok|pending|mismatch|failed`

KPIs:
- simulation success rate
- submit success rate
- high-impact warning incidence
- slippage-failure rate
- reconciliation mismatch rate

---

## 10) Acceptance mapping

This spec satisfies T645 acceptance by defining:

- **Simulation data requirements**: full required simulation outputs, metadata, freshness policy, and failure handling.
- **Slippage/impact/risk communication**: standardized risk panel, severity thresholds, guardrails, and explicit user acknowledgments.
- **Post-submit reconciliation states**: canonical reconciliation outcome states and corresponding UX behavior/recovery actions.
