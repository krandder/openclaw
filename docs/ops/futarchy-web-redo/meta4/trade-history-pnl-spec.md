# WEBREDO-M4-14 Trade History + Position PnL Views Spec

Date: 2026-03-03  
Task: T684  
Status: Execution-ready  
Owner: META-4 execution correctness + participant accounting trust  
Depends on: WEBREDO-M4-05 deterministic quote engine spec, WEBREDO-M4-07 pre-trade simulation + post-trade reconciliation spec, WEBREDO-M2-11 participant positions + exposure panel spec  
Scope: deterministic trade history ledger, position-level realized/unrealized PnL computation, drill-down interaction model, large-history performance constraints

## 1) Purpose

Define deterministic rules for trade history and position PnL views so users, operators, and auditors can reconstruct the same numbers from the same inputs.

This spec answers:
- What is the canonical event model for trade history rows?
- How are realized and unrealized PnL computed and split?
- How do position-level totals reconcile to trade-level history and settlement events?
- What drill-down behavior is required for explainability?
- What performance guarantees are required for very large account histories?

This spec defines view and calculation contracts. It does not define tax reporting, generalized portfolio analytics, or non-futarchy derivatives accounting.

## 2) In scope and non-goals

In scope:
- canonical history event schema for `buy|sell|split|merge|redeem|fee|funding|adjustment`
- deterministic ordering and lot-accounting method for realized PnL
- mark-to-market unrealized PnL formulas and valuation timestamps
- realized/unrealized reconciliation equations and mismatch policy
- drill-down contracts from aggregate positions to event-level evidence
- performance constraints and query/index contracts for high-cardinality histories

Out of scope:
- jurisdiction-specific tax-lot methods beyond the selected canonical method
- fiat accounting standards compliance (GAAP/IFRS policy layer)
- strategy recommendations or attribution beyond specified fields

## 3) Determinism principles

1. **Event-ledger first**: all displayed PnL must derive from immutable normalized events.
2. **Same inputs, same outputs**: identical event set + mark snapshot + policy version must produce identical PnL numbers.
3. **Integer execution economics**: execution-critical math is performed in raw integer token units; display conversion is separate.
4. **Versioned policy**: accounting method, mark source, and fee handling are explicit in `pnlPolicyVersion`.
5. **Fail closed on uncertainty**: unresolved event integrity or mark ambiguity forces degraded/unknown confidence, not silent approximation.

## 4) Canonical data model

## 4.1 History event entity (`TradeHistoryEvent`)

Each row in history and each PnL input record maps to:

- `eventId` (stable unique id)
- `accountId`
- `marketId`
- `proposalId`
- `outcomeId` (e.g., `YES`, `NO`)
- `eventType` (`buy|sell|split|merge|redeem|fee|funding|adjustment`)
- `side` (`long|short|neutral`) where applicable
- `quantityRaw` (signed; positive increases position inventory, negative decreases)
- `priceRaw` (nullable for non-price events)
- `notionalRaw`
- `feeRaw` (signed from account perspective; cost is negative)
- `fundingRaw` (signed from account perspective)
- `collateralDeltaRaw` (signed balance impact from this event)
- `blockNumber` (nullable for non-chain events)
- `txIndex` (nullable for non-chain events)
- `txHash` / `logIndex` / `traceIndex` (nullable for off-chain adjustments)
- `executedAtMs`
- `ingestedAtMs`
- `sourceRef` (`chain`, `indexer`, `manual_adjustment`, etc.)
- `policyRefs`:
  - `quoteRef` (if originating from quote/submit path)
  - `reconciliationRef` (if tied to M4-07 result)
  - `pnlPolicyVersion`

## 4.2 Normalized replay leg (`PnlReplayLeg`)

Before replay, each `TradeHistoryEvent` MUST normalize into one or more deterministic legs scoped to one `positionKey`:

- `legId` (stable, deterministic derivation from `eventId` + leg ordinal)
- `eventId`
- `positionKey = (accountId, marketId, outcomeId, side)`
- `legType` (`open|close|non_inventory`)
- `dqRaw` (absolute quantity for `open|close`, else `0`)
- `cashFlowRaw` (signed collateral cash-flow attributable to this leg, excluding funding/fee)
- `feeLegRaw` (signed)
- `fundingLegRaw` (signed)
- `adjustmentLegRaw` (signed; `0` unless `eventType=adjustment`)

Normalization invariants:
- For `open|close`, `dqRaw > 0`.
- A single leg never both opens and closes.
- Any over-close is split into two legs (close existing inventory, then open opposite side/outcome).
- Replay never allows negative open inventory.

Deterministic event-type normalization (must be versioned with `pnlPolicyVersion`):
- `buy`: one `open` leg for the purchased `positionKey`; `cashFlowRaw < 0`.
- `sell`: one `close` leg for the sold `positionKey`; `cashFlowRaw > 0`.
- `split`: two or more legs emitted in fixed lexical order by resulting `outcomeId`; net `cashFlowRaw = 0` unless explicit fee/funding legs exist.
- `merge`: inverse of split; consume source inventory in lexical `outcomeId` order, then emit merged target leg.
- `redeem`: inventory-reducing `close` leg(s) plus optional `non_inventory` fee/funding legs.
- `fee`: single `non_inventory` leg with `feeLegRaw != 0` and `dqRaw = 0`.
- `funding`: single `non_inventory` leg with `fundingLegRaw != 0` and `dqRaw = 0`.
- `adjustment`: single `non_inventory` leg with `adjustmentLegRaw != 0` and a required operator/audit reason.

Leg conservation checks:
- `sum(leg.cashFlowRaw + leg.feeLegRaw + leg.fundingLegRaw + leg.adjustmentLegRaw)` over all legs of one `eventId` MUST equal `collateralDeltaRaw` for that event.
- Any conservation failure is `PNL_EVENT_GAP` or `PNL_RECONCILIATION_BREAK` (policy-classified by root cause).

## 4.3 Position snapshot entity (`PositionPnlSnapshot`)

At any requested `valuationAsOfMs`, each position row must expose:

- `positionKey`
- `openQuantityRaw`
- `costBasisOpenRaw`
- `avgEntryPriceRaw = costBasisOpenRaw / openQuantityRaw` (defined only when quantity non-zero)
- `markPriceRaw`
- `markAsOfMs`
- `markSourceRef`
- `realizedPnlRaw`
- `unrealizedPnlRaw`
- `realizedFeesRaw`
- `feesUnrealizedCarryRaw`
- `fundingRealizedRaw`
- `fundingUnrealizedCarryRaw`
- `roundingResidualRaw`
- `totalPnlRaw`
- `reconciliationStatus` (`reconciled|pending_reconcile|mismatch|unknown`)
- `confidence` (`verified|estimated|degraded|unknown`)
- `asOfMs`
- `replayAnchorEventId`

## 4.4 Deterministic event ordering

Canonical replay sort key for each event is:
`orderKey = (executedAtMs, blockOrder, txOrder, logOrder, traceOrder, eventId)`

Where:
- `blockOrder = blockNumber` when non-null, otherwise `MAX_U64`
- `txOrder = txIndex` when non-null, otherwise `MAX_U32`
- `logOrder = logIndex` when non-null, otherwise `MAX_U32`
- `traceOrder = traceIndex` when non-null, otherwise `MAX_U32`
- `eventId` is a stable lexical tie-breaker (byte-order compare)

Replay order is ascending tuple order. This MUST be used for lot matching and all cumulative calculations.

Ordering integrity rules:
- Duplicate `eventId` is invalid (`PNL_ORDER_CONFLICT`).
- Duplicate full `orderKey` is valid only when `eventId` differs; lexical `eventId` resolves tie deterministically.
- Missing ordering fields for on-chain events (known `txHash` but null `blockNumber|txIndex`) force `reconciliationStatus=unknown` until repaired.
- Late-arriving backfills may append new events, but persisted historical rows MUST never mutate prior `orderKey` for an existing `eventId`.

## 5) Calculation contracts (`pnlPolicyVersion = PNL-v1`)

All formulas in this section are normative.

## 5.1 Sign conventions

- Positive PnL = gain to account.
- All cash-flow components (`cashFlowRaw`, `feeLegRaw`, `fundingLegRaw`, `adjustmentLegRaw`) are signed from account perspective.
- Fee paid by account is negative.
- Funding paid by account is negative; funding received is positive.

## 5.2 Per-position replay state

For each `positionKey`, ordered replay keeps:

- `Q_open` (integer, `>= 0`)
- `CB_open` (integer, cost basis tied to currently open quantity, `>= 0`)
- `RP_trade` (realized trade component)
- `RP_fee` (realized fee component)
- `RP_funding` (realized funding component)
- `RP_adjust` (realized adjustment component)
- `F_carry` (unrealized fee carry; signed)
- `U_carry` (unrealized funding carry; signed)
- `roundingResidualRaw`

Initialization is all zero.

## 5.3 Open leg update (`legType=open`)

Inputs: `dqRaw`, `cashFlowRaw`, `feeLegRaw`, `fundingLegRaw`

Definitions:
- `openCostRaw = -cashFlowRaw` (must be `>= 0` for canonical open legs)

Updates:
- `Q_open' = Q_open + dqRaw`
- `CB_open' = CB_open + openCostRaw`
- Fee/funding attribution policy for open legs:
  - carry mode (default for PNL-v1):
    - `F_carry' = F_carry + feeLegRaw`
    - `U_carry' = U_carry + fundingLegRaw`
  - realized mode (policy override):
    - `RP_fee' = RP_fee + feeLegRaw`
    - `RP_funding' = RP_funding + fundingLegRaw`
- `RP_trade`, `RP_adjust`, `roundingResidualRaw` unchanged

## 5.4 Close leg update (`legType=close`)

Inputs: `dqRaw`, `cashFlowRaw`, `feeLegRaw`, `fundingLegRaw`

Preconditions:
- `Q_open > 0`
- `q_close = min(dqRaw, Q_open)`

Deterministic release:
- `costReleasedRaw = floor((CB_open * q_close) / Q_open)`
- `closeProceedsRaw = cashFlowRaw` (signed; canonical close proceeds are typically `>= 0`)
- `realizedTradeDeltaRaw = closeProceedsRaw - costReleasedRaw`

Carry release (if carry mode enabled):
- `feeCarryReleasedRaw = floor((F_carry * q_close) / Q_open)`
- `fundingCarryReleasedRaw = floor((U_carry * q_close) / Q_open)`

Updates:
- `RP_trade' = RP_trade + realizedTradeDeltaRaw`
- `RP_fee' = RP_fee + feeCarryReleasedRaw + feeLegRaw`
- `RP_funding' = RP_funding + fundingCarryReleasedRaw + fundingLegRaw`
- `F_carry' = F_carry - feeCarryReleasedRaw`
- `U_carry' = U_carry - fundingCarryReleasedRaw`
- `Q_open' = Q_open - q_close`
- `CB_open' = CB_open - costReleasedRaw`

If `Q_open' = 0`, force:
- `CB_open' = 0`
- any residual in `CB_open`/carry release arithmetic is accumulated into `roundingResidualRaw`
- remaining carry is realized:
  - `RP_fee' = RP_fee' + F_carry'`, then `F_carry' = 0`
  - `RP_funding' = RP_funding' + U_carry'`, then `U_carry' = 0`

Over-close normalization:
- If `dqRaw > Q_open`, canonical normalization MUST split into:
  1) close leg with `dqRaw = Q_open`
  2) deterministic open leg on opposite side/outcome with remaining quantity
- Replay never persists `Q_open < 0`.

## 5.5 Non-inventory update (`legType=non_inventory`)

For fee/funding/adjustment events that do not change inventory:

- `RP_fee += feeLegRaw`
- `RP_funding += fundingLegRaw`
- `RP_adjust += adjustmentLegRaw`

No change to `Q_open` or `CB_open`.

## 5.6 Realized, unrealized, total

At valuation time `t`:

- `realizedPnlRaw = RP_trade + RP_fee + RP_funding + RP_adjust`
- `markValueOpenRaw = Q_open * markPriceRaw`
- `unrealizedPnlRaw = (markValueOpenRaw - CB_open) + U_carry + F_carry`
- `totalPnlRaw = realizedPnlRaw + unrealizedPnlRaw`

Notes:
- `F_carry` is signed; with fee-cost-negative convention, open fees reduce unrealized until realized on close.
- `U_carry` is signed and treated identically.

## 5.7 Mark selection (deterministic)

For each `positionKey` at `valuationAsOfMs`, choose mark using:
1. candidate marks with `markTs <= valuationAsOfMs`
2. highest `markTs`
3. tie-break by source priority list in policy (`oracle_primary > oracle_secondary > amm_mid > fallback`)
4. final tie-break lexical `markId`

Expose `markSourceRef`, `markAsOfMs`, and `markLagMs`.

If no candidate mark exists or `markLagMs > maxMarkLagMs(policy)`, set:
- `confidence = degraded|unknown`
- mismatch class `PNL_MARK_STALENESS`

## 5.8 Precision and rounding policy

- Internal compute precision: integer raw units.
- No float arithmetic in canonical replay.
- Division uses deterministic `floor` unless stated otherwise.
- All floor-induced dust is accumulated in `roundingResidualRaw`.
- `abs(roundingResidualRaw)` must stay `<= roundingResidualLimitRaw(policy)`.
- UI decimal formatting is display-only and MUST NOT feed back into compute.

## 6) Realized/unrealized split and reconciliation rules

## 6.1 Lifecycle split

- **Open state**: trade PnL on open quantity is unrealized; explicit realized fees/funding/adjustments remain realized.
- **Partial close**: proportional cost basis and carry are released; realized and unrealized coexist.
- **Full close**: `openQuantityRaw=0`, `costBasisOpenRaw=0`, carry components moved to realized.
- **Settlement/redeem complete**: payout delta is realized, no unrealized remains on redeemed units.

## 6.2 Required UI decomposition

Every position and aggregate view must expose all of:
- `realizedPnlRaw`
- `unrealizedPnlRaw`
- `totalPnlRaw`
- `realizedFeesRaw`
- `feesUnrealizedCarryRaw`
- `fundingRealizedRaw`
- `fundingUnrealizedCarryRaw`
- `roundingResidualRaw`

No surface may present only `totalPnl` without visible realized/unrealized decomposition.

## 6.3 Position-level reconciliation identities (must hold)

For each `positionKey` at `asOfMs`:

1. **Arithmetic identity**
   - `totalPnlRaw = realizedPnlRaw + unrealizedPnlRaw`

2. **Realized decomposition identity**
   - `realizedPnlRaw = tradeRealizedRaw + realizedFeesRaw + fundingRealizedRaw + realizedAdjustmentsRaw`

3. **Carry decomposition identity**
   - `unrealizedPnlRaw = unrealizedTradeRaw + feesUnrealizedCarryRaw + fundingUnrealizedCarryRaw`

If any identity fails by more than `pnlToleranceRaw`, `reconciliationStatus = mismatch`.

Fail-closed reconciliation rule:
- when `reconciliationStatus` is `mismatch|unknown`, UI must suppress high-confidence labels (e.g., "final", "fully reconciled") and keep totals marked non-authoritative until resolved.

## 6.4 Account-level reconciliation identity

For same `(accountId, filter, asOfMs)`:

- `sumPositionTotalPnlRaw = Σ_positions(totalPnlRaw)`

Define account equity:
- `equityRaw = cashBalanceRaw + Σ_positions(markValueOpenRaw)`

Define baseline:
- `baselineEquityRaw = initialEquityRaw + Σ(externalTransferRaw)`

Required:
- `sumPositionTotalPnlRaw = equityRaw - baselineEquityRaw - Σ(unappliedAdjustmentRaw)`

Tolerance:
- strict default `pnlToleranceRaw = 0`
- non-zero tolerance allowed only via explicit policy metadata in response

## 6.5 Reconciliation statuses

Each position row gets one status:
- `reconciled`: all identities pass and upstream M4-07 status is terminal/verified
- `pending_reconcile`: execution complete but reconciliation retry window still open
- `mismatch`: deterministic accounting mismatch detected
- `unknown`: missing/contradictory evidence

`mismatch` and `unknown` force caution banner and block high-confidence labels.

## 7) Mismatch taxonomy and deterministic handling

Mismatch classes:
- `PNL_EVENT_GAP`: expected event sequence has missing ids
- `PNL_ORDER_CONFLICT`: non-deterministic order keys or duplicates
- `PNL_COST_BASIS_DRIFT`: replayed cost basis differs from stored snapshot
- `PNL_MARK_STALENESS`: mark missing/stale beyond policy
- `PNL_RECONCILIATION_BREAK`: identities fail
- `PNL_ROUNDING_RESIDUAL_OVERFLOW`: residual exceeds bounded threshold

Handling:
- `EVENT_GAP`, `ORDER_CONFLICT`, `RECONCILIATION_BREAK` → severity `error|critical`, status `mismatch`, operator escalation
- `MARK_STALENESS` → status `degraded` or `unknown` depending lag
- `ROUNDING_RESIDUAL_OVERFLOW` → block `reconciled` until explicit adjustment event

No silent auto-correction of canonical history rows is allowed; corrections require explicit `adjustment` events.

## 8) Drill-down behavior

## 8.1 Required drill-down path

From any aggregate PnL number, user must be able to navigate deterministically:
1. Portfolio/market aggregate row
2. Position row (`positionKey`)
3. Event ledger slice contributing to selected metric
4. Event detail panel with formula components and references

## 8.2 Event detail contract

For each selected event, detail panel must show:
- raw inputs (`quantityRaw`, `priceRaw`, `cashFlowRaw`, `feeLegRaw`, `fundingLegRaw`, mark at compute time)
- derived components (`costReleasedRaw`, `realizedTradeDeltaRaw`, carry release, `roundingResidualRaw` impact)
- previous state → next state (`Q_open`, `CB_open`, realized components, carry components)
- source evidence links (`txHash`, `blockNumber`, `txIndex`, `logIndex`, `reconciliationRef`, `pnlPolicyVersion`)

## 8.3 Slice-and-recompute behavior

When user filters by date/market/outcome:
- preserve canonical ordering rules
- recompute over filtered slice using deterministic carry-in
- required fields:
  - `sliceRealizedPnlRaw` (exact for events in range)
  - `sliceUnrealizedPnlRaw` (depends on carry-in)
  - `openingStateRef` (anchor state id used as carry-in)

## 8.4 Deterministic drill-down reproducibility contract

Each drill-down response MUST include reproducibility metadata:
- `replayWindow`: `{fromEventId, toEventId}`
- `orderingKeySpecVersion` (e.g., `ORDER-v1`)
- `pnlPolicyVersion`
- `formulaHash` (hash of ordered formulas + policy toggles used in computation)
- `inputDigest` (hash of ordered `eventId`s + mark refs + opening state hash)

If a user reopens the same drill-down with identical `formulaHash` and `inputDigest`, all derived totals MUST be byte-identical.

## 9) Performance constraints (large histories)

Target scale per active account:
- up to 1,000,000 history events
- up to 10,000 open+closed position keys
- up to 120 months retention window

Required SLOs (P95):
- initial history page (default 100 rows): `<= 400 ms` server compute, `<= 1.2 s` interactive render
- next page fetch: `<= 250 ms` server compute
- position summary computation (all open positions): `<= 500 ms`
- drill-down event detail open: `<= 150 ms` from cached page state
- filtered recompute with anchor distance <= 50k events: `<= 900 ms` server compute

## 9.1 Query and storage requirements

- Cursor pagination only; deep offset pagination is invalid.
- Required cursor key: `(executedAtMs, blockNumber, txIndex, logIndex, traceIndex, eventId)`.
- Required indexes:
  - `(accountId, executedAtMs DESC, eventId DESC)`
  - `(accountId, marketId, outcomeId, side, executedAtMs DESC)`
  - `(accountId, marketId, outcomeId, side, replayAnchorEventId)`
- Pre-aggregated snapshots are allowed but MUST include:
  - `replayAnchorEventId`
  - `anchorStateHash`
  - `pnlPolicyVersion`

## 9.2 Compute strategy constraints

- Incremental recompute required: replay from nearest verified anchor.
- Full replay fallback required for audit and mismatch recovery.
- Mark cache must be versioned by source + timestamp.
- Client list virtualization required for histories > 2,000 rows.
- Replay work must be cancellable on client disconnect.

## 9.3 Degraded-mode behavior

When SLOs cannot be met or data sources are delayed:
- show explicit `degraded` state and last verified `asOfMs`
- freeze confidence to `estimated|unknown`
- keep last verified snapshot visible
- emit telemetry for SLO breach and fallback path

## 9.4 Large-history guardrails (normative)

For accounts over 250k events, implementations MUST:
- cap event payload to max 1,000 rows/request
- enforce cursor-only pagination; reject offset mode with `400 invalid_pagination_mode`
- stream replay in bounded chunks (2k-10k events/chunk)
- keep per-request peak replay memory < 256 MB (excluding shared caches)
- enforce query timeout <= 10s for interactive endpoints; return degradable partial metadata

For accounts over 1M events, implementations SHOULD:
- precompute monthly replay anchors per `positionKey`
- persist anchor verification hashes to detect drift without full scan

## 10) API response contracts (normative)

## 10.1 `GET /trade-history`

Required response fields:
- `events[]` (canonical schema)
- `nextCursor`
- `asOfMs`
- `pnlPolicyVersion`
- `integrityStatus` (`ok|degraded|mismatch|unknown`)

## 10.2 `GET /positions/pnl`

Required response fields per position:
- `positionKey`
- `openQuantityRaw`
- `costBasisOpenRaw`
- `markPriceRaw`, `markAsOfMs`, `markSourceRef`
- `realizedPnlRaw`, `unrealizedPnlRaw`, `totalPnlRaw`
- split fee/funding fields
- `roundingResidualRaw`
- `reconciliationStatus`
- `replayAnchorEventId`, `anchorStateHash`

## 10.3 `GET /positions/pnl/:positionKey/drilldown`

Required response fields:
- `openingState`
- `events[]` with per-event formula components
- `stateTransitions[]`
- `derivedTotals`
- `sourceEvidenceRefs[]`
- `replayWindow`
- `orderingKeySpecVersion`
- `formulaHash`
- `inputDigest`

## 11) Telemetry and audit requirements

Emit minimum events:
- `pnl_history_view_loaded`
- `pnl_positions_snapshot_computed`
- `pnl_drilldown_opened`
- `pnl_reconciliation_mismatch_detected`
- `pnl_compute_slo_breached`

Required dimensions:
- `accountScope`, `marketId`, `positionKey` (where applicable)
- `eventCountScanned`, `anchorDistance`, `computeMs`
- `reconciliationStatus`, `mismatchClass`
- `pnlPolicyVersion`, `markSourceRef`, `markLagMs`

Audit retention:
- retain formula components and state transitions for all mismatch cases
- retain compact replay anchors + hashes for reconciled cases

## 12) Acceptance mapping for WEBREDO-M4-14

- **Calculation formula definitions**  
  Covered in section 5 with explicit replay legs, state variables, update formulas, deterministic mark selection, and rounding rules.

- **Realized/unrealized split and reconciliation rules**  
  Covered in section 6 with lifecycle split, mandatory decomposition fields, position/account identities, and mismatch/tolerance behavior.

- **Performance constraints for large histories**  
  Covered in section 9 with target scale, SLOs, query/index contracts, guardrails, and degraded-mode behavior.

## 13) Out of scope

- Tax statement generation and jurisdiction-specific tax-lot exports
- Portfolio attribution beyond defined realized/unrealized decomposition
- Non-futarchy product lines or cross-custody omnibus accounting
