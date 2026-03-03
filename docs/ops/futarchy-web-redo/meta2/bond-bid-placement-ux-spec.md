# WEBREDO-M2-07 Bond/Bid Placement UX Spec (Yes/No) with Pre-Submit Simulation

Date: 2026-03-03  
Task: T645  
Parent: T597 (META-2)  
Status: Execution-ready  
Owner: META-2 market participation UX  
Scope: `apps/townhall` Yes/No bond and bid placement flow (entry panel, simulation, submit, reconciliation)

## 1) Purpose

Define one consistent UX contract for placing **bond** and **bid** intents on **Yes/No** markets so participants can:
- understand likely execution before signing,
- understand slippage/impact/risk in plain language,
- reconcile expected vs actual outcomes after submission.

This spec defines product and data contracts. It does **not** define matching engine/AMM internals.

## 2) UX goals

A participant should be able to:
1. Choose side (`Yes`/`No`) and action (`Bond`/`Bid`) confidently.
2. See a fresh simulation for the exact intent they are about to submit.
3. Understand tradeoffs (price impact, slippage risk, liquidity depth, gas/fees).
4. Submit with explicit protections (max slippage and optional min-out guard).
5. Track post-submit states until execution is reconciled with indexed truth.

## 3) Placement panel UX requirements

## 3.1 Panel structure (required)

The placement panel must include:
1. **Side selector**: `Yes` / `No` (single-select, explicit active state).
2. **Action selector**: `Bond` / `Bid`.
3. **Amount input**:
   - token amount,
   - quick chips (`25%`, `50%`, `75%`, `Max`).
4. **Protection controls**:
   - max slippage tolerance presets + custom,
   - optional min-out/min-fill guard derived from simulation.
5. **Simulation summary card**:
   - expected output/fill,
   - average execution price,
   - estimated fees + gas,
   - price impact,
   - worst-case output at current slippage tolerance.
6. **Risk stack** (severity-sorted with mitigation text).
7. **Submit section**:
   - clear CTA label (`Place bond` / `Place bid`),
   - disabled reason text,
   - preflight checklist status.

## 3.2 Defaults and persistence

- Side defaults to last explicit user choice **per market**.
- Action defaults to product-configured recommendation; preserve user override per market.
- Slippage defaults to policy baseline (e.g., 50 bps) and persists per wallet + device.
- Amount resets when side/action changes unless user confirms carry-over.

## 3.3 Submit gating checks

Submit remains disabled unless all pass:
- wallet connected,
- correct chain/network,
- amount > 0 and <= spendable balance,
- simulation status is `fresh_ok`,
- no active `critical_block` risk,
- protection values valid and policy-compliant,
- allowance/approval path resolvable.

Disabled state must always render plain-text reason.

## 3.4 Yes/No × Bond/Bid parity requirements

The same interaction contract applies to all four placement modes:
- `Yes + Bond`
- `No + Bond`
- `Yes + Bid`
- `No + Bid`

Parity requirements:
- same simulation freshness rules,
- same risk severity model and submit gates,
- same post-submit state machine and reconciliation logic,
- side/action-specific labels in all user-facing copy (no generic "position" wording in final confirmation views).

Any side/action-specific policy differences (fees, min size, liquidity floor, or eligibility) must be surfaced in-panel before submit and included in simulation metadata.

## 4) Pre-submit simulation

## 4.1 Trigger policy

Simulation runs on:
- side/action/amount/slippage change (debounced),
- liquidity or market snapshot updates,
- wallet balance/allowance changes,
- explicit `Refresh simulation`,
- immediate pre-submit validation (authoritative re-sim).

## 4.2 Freshness policy

Simulation is stale when:
- market snapshot/version changes,
- TTL expires (default 20s, configurable 15-30s),
- any execution-affecting input changes.

If stale at submit time, rerun simulation before opening wallet signature.

Fail-closed rules:
- if authoritative pre-submit simulation cannot be produced, submit must remain blocked,
- if simulation response is missing required fields, state becomes `simulation_invalid` and submit is blocked,
- if model marks `submitPolicyDecision=block`, CTA remains disabled regardless of user override controls.

## 4.3 Required simulation request fields

Minimum request payload:
- identity/context:
  - `marketId`, `chainId`, `snapshotId|marketVersion`,
  - `walletAddress`,
  - `intentHash` (normalized input hash),
  - `idempotencyKey`.
- intent:
  - `side` (`yes|no`),
  - `actionType` (`bond|bid`),
  - `amountIn`, `tokenIn`.
- protections:
  - `maxSlippageBps`,
  - optional `minOut`/`minFill` guard.
- execution assumptions:
  - liquidity/depth snapshot used,
  - fee parameters (protocol/relayer),
  - gas assumptions (base fee, priority fee, quote currency),
  - timestamp.

## 4.4 Required simulation response fields

Simulation response must include:
- metadata:
  - `simulationId`, `simulatedAt`, `ttlMs`, `marketVersionUsed`, `intentHash`.
- expected execution:
  - `expectedOutput`,
  - `expectedAvgPrice`,
  - `expectedFillRatio` (partial fill support),
  - `expectedPositionDelta` (`yes`, `no`, and net).
- quality metrics:
  - `priceImpactBps`,
  - `slippageToMidBps`,
  - `depthConsumedPct`,
  - `worstCaseOutputAtMaxSlippage`.
- cost breakdown:
  - `protocolFee`, `relayerFee` (if present),
  - `estimatedGasNative`, `estimatedGasFiat` (if available),
  - `totalEstimatedCost`.
- risk output:
  - array of `{code, severity, message, mitigation}` warnings,
  - `submitPolicyDecision` (`allow|confirm|block`).
- diagnostics:
  - assumption flags,
  - `approximateModelUsed` boolean.

## 4.5 Pre-submit simulation reconciliation rule

The preview simulation and pre-submit authoritative simulation must share `intentHash`.

If pre-submit result differs materially from preview (threshold policy-configured), UI must:
1. show `Simulation changed` interstitial,
2. show old vs new expected/worst-case values,
3. require explicit user reconfirmation before signature.

Default material-change thresholds (configurable per deployment):
- `expectedOutput` delta > `0.50%` (absolute),
- `worstCaseOutputAtMaxSlippage` delta > `1.00%` (absolute),
- `priceImpactBps` increase > `25 bps`,
- `totalEstimatedCost` increase > `20%`.

When thresholds are not crossed, the UI may continue without interstitial but must keep the latest pre-submit simulation values.

## 4.6 Simulation data integrity requirements

To prevent ambiguous previews, simulation payloads must satisfy:
- all numeric fields include canonical units/decimals in schema (token units vs display units are explicit),
- fee/gas estimates include `confidence` or `estimateClass` (`low|medium|high`),
- each response carries `sourceSnapshots` (liquidity snapshot id, oracle round id if used, and quote timestamp),
- unknown or omitted fields are represented with explicit null + reason code, never silently dropped,
- simulation errors are typed (`market_data_unavailable`, `policy_reject`, `insufficient_balance`, `internal_error`) so UI can render deterministic guidance.

## 5) Slippage, impact, and risk communication

## 5.1 Terminology contract (must remain distinct)

- **Slippage**: movement between quoted/simulated outcome and actual execution.
- **Price impact**: movement caused by this order consuming depth/liquidity.
- **Fees/Gas**: explicit transaction costs.

Do not merge these into one unlabeled number.

## 5.2 Severity model

Risk entries use one severity:
- `info`: advisory only.
- `warning`: elevated risk; submit allowed.
- `critical_confirm`: high risk; extra acknowledgement required.
- `critical_block`: submit blocked.

## 5.3 Required warning codes

Minimum required code set:
- `LOW_LIQUIDITY`
- `HIGH_PRICE_IMPACT`
- `SLIPPAGE_NEAR_LIMIT`
- `SIMULATION_STALE`
- `VOLATILITY_SPIKE`
- `PARTIAL_FILL_LIKELY`
- `GAS_ABNORMALLY_HIGH`
- `ORACLE_OR_INDEX_LAG`

Each warning must contain:
- concise plain-language statement,
- why it matters,
- concrete mitigation suggestion.

## 5.4 Submit-time communication requirements

Immediately above CTA, show:
- expected outcome,
- worst-case at user slippage tolerance,
- top one or two active risk items.

Display contract for execution values:
- show token-denominated values as canonical source of truth,
- show fiat conversion as secondary hint when available,
- if fiat is unavailable, render explicit fallback copy (`Fiat estimate unavailable`) rather than hiding the row.

If any `critical_confirm` is present:
- require explicit checkbox,
- reset acknowledgement if risk severity increases after acknowledgement.

## 6) Submission + post-submit reconciliation

## 6.1 Required submission state machine

Placement state machine must expose:
- `idle`
- `simulating`
- `simulation_ready`
- `pre_submit_validating`
- `awaiting_signature`
- `broadcasting`
- `pending_onchain`
- `confirmed_onchain`
- `indexing_pending`
- `reconciled`
- `reconciliation_warning`
- `reconciliation_mismatch`
- `failed_retriable`
- `failed_terminal`

Success must not be declared at signature capture. Success requires chain confirmation + indexed reconciliation.

### 6.1.1 State UX contract (required)

For each post-submit state, UI must define copy + actionability:
- `pending_onchain`: show tx hash + explorer link; allow "speed up/cancel" if wallet supports replacement.
- `confirmed_onchain`: lock duplicate submit; show "waiting for indexer" progress.
- `indexing_pending`: show expected delay window and last index heartbeat age.
- `reconciled`: show final filled output, avg price, and position delta as authoritative.
- `reconciliation_warning`: show variance summary with threshold crossed and a "view details" action.
- `reconciliation_mismatch`: show support diagnostics and retry action; keep duplicate-submit locked by default.
- `failed_retriable`: allow retry with same idempotency key when outcome unknown.
- `failed_terminal`: show terminal reason and clear next step (edit inputs or exit).

## 6.2 Reconciliation comparison contract

After confirmation, compare:
- original intent (`intentHash`, `simulationId`, side/action/amount/protections),
- executed outcome (`actualOutput`, `actualAvgPrice`, `actualFillRatio`, actual fees),
- resulting position deltas,
- tx metadata (`txHash`, `blockNumber`, log refs),
- indexer status (`indexedAt`, `indexVersion`, lag flags).

Derived reconciliation fields:
- `executionDeltaBps` (actual vs expected),
- `feeDelta`,
- `fillDelta`,
- `statusReasonCode`.

## 6.3 Reconciliation outcome definitions

- `reconciled`: completed and within tolerance.
- `reconciliation_warning`: completed but outside soft threshold; explain variance.
- `reconciliation_mismatch`: missing/inconsistent critical fields or unresolved divergence.

Default reconciliation tolerances (configurable by policy):
- `executionDeltaBps` <= 50 bps => reconciled,
- 50 bps < `executionDeltaBps` <= 150 bps => reconciliation_warning,
- `executionDeltaBps` > 150 bps => reconciliation_mismatch,
- any missing critical field (`actualOutput`, `actualAvgPrice`, `txHash`, `blockNumber`) => reconciliation_mismatch.

For mismatch, UI must show:
- immutable attempt id,
- tx hash,
- `Retry reconciliation` action,
- copyable diagnostic payload,
- no duplicate-submit prompt until mismatch is resolved or terminally explained.

## 6.4 Uncertain/edge outcomes

Must explicitly support:
- partial fill + residual unfilled amount,
- chain confirmed but indexer delayed,
- replaced tx/nonce conflict,
- reverted tx after optimistic pending state,
- dropped transaction rebroadcast failure.

Indexer-delay escalation policy:
- while below `indexingSoftTimeoutMs` (default 120s), remain in `indexing_pending` with heartbeat messaging,
- once above soft timeout, transition to `reconciliation_warning` with reason `INDEXER_DELAYED`,
- once above `indexingHardTimeoutMs` (default 600s), surface `reconciliation_mismatch` with retry + diagnostics affordances.

Each maps to explicit user-facing copy + next action.

## 7) Retry and idempotency safety

- Every submit attempt uses idempotency key bound to `intentHash`.
- Retries for unknown outcome must reuse same key.
- Any economic input change (amount/side/action/slippage/min-out) requires new key + new simulation.
- `Try again` appears only on `failed_retriable`.

## 8) Accessibility + trust requirements

- ARIA live announcements for simulation/risk/state changes.
- Keyboard-focusable warning cards linked to mitigation controls.
- Relative and absolute timestamps for simulation freshness and reconciliation timestamps.
- No color-only risk signaling (icon + label + text required).

## 9) Telemetry requirements

Emit:
- `bond_bid_simulation_started`
- `bond_bid_simulation_completed`
- `bond_bid_simulation_stale`
- `bond_bid_submit_attempted`
- `bond_bid_submit_confirmed`
- `bond_bid_reconciliation_completed`
- `bond_bid_reconciliation_mismatch`
- `bond_bid_submit_blocked_by_risk`

Required dimensions:
- `marketId`, `side`, `actionType`,
- `slippageBps`, `priceImpactBps`, `depthConsumedPct`,
- `maxWarningSeverity`,
- `simLatencyMs`, `submitToConfirmMs`, `confirmToReconcileMs`,
- `reconciliationStatus`.

## 10) Acceptance mapping (WEBREDO-M2-07)

- **Simulation data requirements**
  - Satisfied by sections 4.3-4.5 and 6.2 (request/response schema, freshness, preview-vs-authoritative checks, post-confirm comparison).
- **Slippage/impact/risk communication**
  - Satisfied by section 5 (terminology separation, severity model, required warning set, submit-time summary requirements).
- **Post-submit reconciliation states**
  - Satisfied by section 6 (state machine, outcome definitions, mismatch handling, uncertain outcomes).

## 11) QA acceptance checklist (release gate)

The flow is not release-ready unless all checks pass in staging for each mode (`Yes/No × Bond/Bid`):

1. **Simulation data requirements**
   - request includes required identity + intent + protection fields (section 4.3),
   - response includes required execution/quality/cost/risk/diagnostics fields (section 4.4),
   - stale/invalid simulations block submit with deterministic reason text.
2. **Slippage/impact/risk communication**
   - UI simultaneously displays expected outcome, worst-case outcome, and explicit price-impact metric,
   - warning cards render severity, why-it-matters text, and mitigation,
   - `critical_confirm` requires acknowledgement; `critical_block` prevents submit.
3. **Post-submit reconciliation states**
   - state transitions are observable through `pending_onchain -> confirmed_onchain -> indexing_pending -> reconciled|reconciliation_warning|reconciliation_mismatch`,
   - reconciliation views show expected vs actual deltas,
   - mismatch path exposes retry + diagnostics without permitting duplicate order placement.

## 12) Out of scope

- AMM curve/matching solver internals,
- visual token/component-level UI implementation,
- chain-specific wallet connector internals,
- legal/compliance disclosure authoring.
