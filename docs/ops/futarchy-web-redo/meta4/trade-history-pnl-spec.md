# WEBREDO-M4-14 — Trade History + Position PnL Views Spec

Task: T684  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Specify deterministic trade history and position PnL views with drill-down behavior that is explainable, auditable, and performant for large user histories.

Scope:
- canonical calculation formulas,
- realized vs unrealized PnL split and reconciliation,
- drill-down behavior from aggregate to trade-level records,
- performance constraints and scaling strategy.

Non-goals:
- tax-lot jurisdictional reporting,
- replacing source-of-truth ledger systems,
- introducing non-deterministic smoothing of PnL.

---

## 2) Calculation formula definitions (required)

### 2.1 Canonical data inputs

Required normalized inputs per fill/event:
- `tradeId`
- `txHash`
- `marketId`
- `side` (`YES|NO|COLLATERAL` as applicable)
- `quantity`
- `price`
- `feePaid`
- `timestamp`
- `eventType` (`buy|sell|split|merge|redeem|transfer_in|transfer_out|adjustment`)

Valuation inputs:
- `markPrice`
- `oraclePrice` (if configured)
- `valuationTimestamp`

### 2.2 Cost basis model

Default inventory accounting policy:
- FIFO for realized PnL matching (configurable to average cost only via explicit policy version).

Cost basis per lot:
- `lotCost = quantity * executionPrice + allocatedFees`

### 2.3 Realized PnL formula

For a closing quantity `qClose` matched against opening lots:
1. `proceeds = qClose * closePrice - closeFeesAllocated`
2. `basisClosed = sum(matchedLotUnitCost * matchedQty)`
3. `realizedPnl = proceeds - basisClosed`

Sign convention:
- positive = gain,
- negative = loss.

### 2.4 Unrealized PnL formula

For open position quantity `qOpen`:
1. `markValue = qOpen * markPrice`
2. `openBasis = sum(openLotUnitCost * openLotQty)`
3. `unrealizedPnl = markValue - openBasis`

If multiple valuation sources exist:
- select valuation source by deterministic priority (`markPrice` > `oraclePrice` > last executable quote),
- expose selected source in metadata.

### 2.5 Total PnL formula

- `totalPnl = realizedPnl + unrealizedPnl`
- `netPnlAfterFees` must include all trading and settlement fees already allocated.

### 2.6 Return metrics

- `pnlPct = totalPnl / max(totalInvestedCapital, epsilon)`
- `realizedPnlPct = realizedPnl / max(realizedCostBasis, epsilon)`

Where `epsilon` prevents divide-by-zero and is documented constant.

### 2.7 Rounding and precision rules

- internal math precision: fixed-point 18 decimals,
- displayed PnL amount rounds to currency display precision,
- displayed percentage rounds to 2 decimals,
- safety rule: do not round intermediate lot calculations.

---

## 3) Realized/unrealized split and reconciliation rules (required)

### 3.1 Split rules by event type

- `buy` / `split` / `transfer_in`: generally increase open inventory (unrealized domain).
- `sell` / `merge` / `redeem` / `transfer_out`: consume inventory; matched portion contributes realized domain.
- `adjustment`: requires explicit reason code and deterministic allocation policy.

### 3.2 Inventory matching rules

- each closing event consumes prior opening lots according to active basis policy,
- partial lot consumption allowed,
- unmatched close quantity is invalid and must trigger reconciliation error state.

### 3.3 Reconciliation equation

For each market/side at valuation snapshot:
- `openingInventory + inflows - outflows = closingInventory`

And PnL consistency check:
- `sum(realizedByEvents) + unrealized(openLotsAtMark) = totalPnlSnapshot`

### 3.4 Drift and mismatch handling

Mismatch classes:
- `MINOR_ROUNDING_DRIFT`
- `MISSING_EVENT`
- `ORDERING_CONFLICT`
- `NEGATIVE_INVENTORY`
- `VALUATION_SOURCE_MISSING`

On mismatch:
1. mark view `reconciliationWarning=true`,
2. show deterministic warning key,
3. disable export-as-final report actions for affected scope,
4. emit discrepancy event for operator review.

### 3.5 Rebuild and replay policy

- trade history + PnL must be reproducible from raw event log replay,
- replay with same policy version and event ordering must produce byte-equivalent aggregates,
- policy version changes require explicit migration/recompute marker.

### 3.6 Drill-down reconciliation behavior

When user opens drill-down from aggregate row:
- show contributing lots/events and per-event PnL contribution,
- include event ordering and matching links,
- provide “why this number” trace fields (`matchedTradeIds`, `valuationSource`, `policyVersion`).

---

## 4) Performance constraints for large histories (required)

### 4.1 Dataset envelopes

Target support envelope:
- up to 100k trade events per user,
- up to 2k markets with sparse positions,
- drill-down on any row within interactive latency budget.

### 4.2 Latency budgets

- initial history view load (paged): <= 1200ms p95
- aggregate PnL summary compute from cached index: <= 400ms p95
- drill-down expansion for a single row: <= 300ms p95
- incremental update after new event: <= 150ms p95

### 4.3 Query and compute strategy

- use cursor-based pagination for history tables,
- precompute per-market rolling aggregates with deterministic invalidation,
- compute-heavy reconciliation runs asynchronously with cached snapshots,
- use background compaction for old immutable ranges.

### 4.4 Rendering constraints

- virtualized table rows required beyond 500 visible rows,
- chart/list updates batched by animation frame,
- avoid full-table rerender on single-row update.

### 4.5 Memory and cache policy

- client cache bounded by LRU policy and max object budget,
- server-side aggregate caches keyed by `userId + policyVersion + snapshotId`,
- invalidate cache on late-arriving events impacting prior periods.

### 4.6 Degraded performance behavior

When budgets exceeded:
- show partial results with explicit “calculating” status,
- prioritize aggregate correctness over deep drill latency,
- allow user to request full recompute job and notify on completion.

---

## 5) Auditability and traceability

For each aggregate and row:
- `calculationRunId`
- `policyVersion`
- `snapshotId`
- `eventRange`
- `valuationSource`
- `generatedAt`

Required events:
- `pnl_calculation_started`
- `pnl_calculation_completed`
- `pnl_reconciliation_warning`
- `pnl_drilldown_opened`
- `pnl_recompute_requested`

---

## 6) Validation scenarios

1. Mixed buys/sells partial closes:
   - realized lot matching and unrealized remainder correct under FIFO.
2. Redeem/merge events:
   - inventory and realized contributions reconcile.
3. Late event arrival:
   - recompute invalidates affected snapshots and updates drill-down trace.
4. Missing valuation source:
   - unrealized flagged with deterministic warning.
5. Large history user (100k events):
   - meets p95 budgets with paging + precompute strategy.

---

## 7) Acceptance mapping

- **Calculation formula definitions** → Section 2 defines canonical formulas, basis policy, total/return metrics, and precision rules.
- **Realized/unrealized split and reconciliation rules** → Section 3 defines event-domain split, matching, reconciliation equations, and mismatch policy.
- **Performance constraints for large histories** → Section 4 defines dataset envelopes, p95 budgets, compute/render strategy, and degraded behavior.
