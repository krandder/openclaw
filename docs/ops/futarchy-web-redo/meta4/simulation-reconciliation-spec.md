# WEBREDO-M4-07 — Pre-Trade Simulation + Post-Trade Reconciliation Spec

Task: T677  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Define deterministic pre-trade simulation and post-trade reconciliation flows for market operations, with explicit mismatch policy and escalation paths.

Scope includes:
- buy/sell/split/merge/redeem pre-trade simulation,
- post-trade expected-vs-actual reconciliation,
- retry/escalation behavior when discrepancies are detected.

Non-goals:
- changing settlement execution logic,
- replacing chain index infrastructure,
- introducing non-deterministic fallback pricing.

---

## 2) Simulation input/output contract (required)

### 2.1 Simulation request contract

Required request fields:
- `simulationId`
- `requestIdempotencyKey`
- `operation` (`buy|sell|split|merge|redeem`)
- `marketId`
- `userAddress`
- `stateSnapshotId`
- `chainId`
- `inputs` (operation-specific normalized quantities)
- `constraints`:
  - `slippageBps`
  - `deadlineTs`
  - `maxFeeBps` (if applicable)
- `engineVersion`
- `roundingPolicyVersion`

Request requirements:
- must reference an explicit `stateSnapshotId`,
- all numeric fields normalized to canonical decimal scale,
- missing/invalid fields return deterministic validation errors.

### 2.2 Simulation response contract

Required response fields:
- `simulationId`
- `requestHash`
- `operation`
- `marketId`
- `stateSnapshotId`
- `status` (`ok|blocked|invalid`)
- `computed`:
  - `expectedInput`
  - `expectedOutput`
  - `minOutput` / `maxInput` (operation-dependent)
  - `feeAmount`
  - `priceImpactBps`
  - `gasEstimate`
- `checks`:
  - `liquidityCheck`
  - `slippageCheck`
  - `constraintCheck`
  - `policyCheck`
- `executable` (bool)
- `expiresAt`
- `warnings[]`
- `errorCode` (if non-`ok`)

### 2.3 Determinism contract

For identical normalized request + identical snapshot:
- `requestHash` must be identical,
- `computed` object must be byte-equivalent,
- only transport metadata may differ (`servedAt`, trace headers).

### 2.4 Operation-specific checks

- BUY/SELL: quote drift and slippage tolerance checks.
- SPLIT/MERGE: token-balance symmetry and unit-ratio checks.
- REDEEM: resolution snapshot finalized and payout-vector validity checks.

### 2.5 Pre-trade UX gating

- `status=ok && executable=true` required to enable submit CTA.
- `status=blocked` must display deterministic reason and remediation.
- expired simulation (`now > expiresAt`) requires mandatory re-simulate.

---

## 3) Post-trade compare + discrepancy policy (required)

### 3.1 Reconciliation trigger points

Run reconciliation when:
- transaction confirms on-chain,
- transaction is replaced/repriced,
- transaction fails after simulation accepted,
- delayed indexer update arrives.

### 3.2 Comparison inputs

Compare these datasets:
1. simulation snapshot (`simulationId`, `requestHash`, expected computed fields),
2. execution receipt (actual input/output, paid fee, gas used, status),
3. post-trade indexed state (balances/positions after settlement window).

### 3.3 Core comparison fields

Required field-level comparison:
- `actualInput` vs `expectedInput`
- `actualOutput` vs `expectedOutput`
- `actualFee` vs `feeAmount`
- `actualPriceImpact` vs `priceImpactBps`
- post-balance delta vs expected balance delta

### 3.4 Discrepancy classification

- `NONE`: all fields within tolerance.
- `MINOR`: within non-economic tolerance (display precision/rounding-only).
- `MATERIAL`: economic difference beyond tolerance but non-critical.
- `CRITICAL`: policy breach, impossible state, or safety threshold violation.

Tolerance baseline:
- quantity tolerance: `<= 1` base unit where expected,
- fee tolerance: `<= 1` base unit,
- price impact tolerance: `<= 2 bps` unless operation-specific override.

### 3.5 Discrepancy policy actions

#### NONE
- mark reconciliation `pass`.

#### MINOR
- mark `pass_with_note` + telemetry only.

#### MATERIAL
- mark `needs_review`,
- disable automation-dependent follow-up actions,
- surface user-visible discrepancy notice.

#### CRITICAL
- mark `hard_fail`,
- block related new submits for affected market/user path until cleared,
- open operator incident with attached evidence payload.

### 3.6 Deterministic mismatch payload

Mismatch record must include:
- `simulationId`, `requestHash`, `txHash`, `marketId`, `operation`
- expected vs actual field map
- tolerance thresholds used
- discrepancy class
- firstSeenAt / lastSeenAt
- policy version and reconciliation engine version

---

## 4) Retry/escalation behavior (required)

### 4.1 Pre-trade simulation retry

Retry conditions:
- transient dependency errors,
- stale snapshot,
- timeout before deterministic response.

Retry policy:
- max 3 immediate retries,
- backoff: 1s -> 2s -> 4s + jitter,
- preserve identical idempotency key for true retry,
- if snapshot changes, regenerate request and note snapshot drift.

### 4.2 Post-trade reconciliation retry

Retry reconciliation when:
- receipt unavailable,
- indexer lag exceeds threshold,
- chain reorg risk window not elapsed.

Retry policy:
- periodic retry up to 10 minutes,
- then every 5 minutes until SLA ceiling (60 minutes),
- unresolved after SLA triggers escalation.

### 4.3 Escalation tiers

- Tier 1 (auto): repeated MATERIAL mismatches for same market in 15m window.
- Tier 2 (operator): any CRITICAL mismatch.
- Tier 3 (incident): cross-market systemic mismatch or policy checksum mismatch.

### 4.4 Escalation payload and actions

Escalation payload must include:
- mismatch record,
- recent simulation/reconciliation attempts,
- dependency health snapshot,
- impacted users/markets count.

Operator actions:
- acknowledge incident,
- place market/path in guarded mode,
- request forced re-simulation,
- clear block with audit reason after remediation.

### 4.5 User-facing behavior under escalation

- show deterministic status banner (`Simulation issue`, `Reconciliation delay`, `Execution mismatch`).
- prohibit silent retries that change economics.
- require explicit user refresh after escalated mismatch resolution.

---

## 5) Error taxonomy

Canonical error codes:
- `SIMULATION_INPUT_INVALID`
- `SIMULATION_SNAPSHOT_STALE`
- `SIMULATION_TIMEOUT`
- `SIMULATION_BLOCKED_POLICY`
- `RECONCILIATION_DATA_MISSING`
- `RECONCILIATION_MISMATCH_MATERIAL`
- `RECONCILIATION_MISMATCH_CRITICAL`

All errors must include:
- `errorCode`
- `messageKey`
- `simulationId` (if available)
- `requestHash` (if available)
- `marketId`
- `operation`

---

## 6) Telemetry and audit

Required events:
- `simulation_requested`
- `simulation_completed`
- `simulation_retry`
- `reconciliation_started`
- `reconciliation_passed`
- `reconciliation_mismatch_detected`
- `reconciliation_escalated`

Required audit fields:
- simulationId
- requestHash
- txHash
- discrepancyClass
- retryCount
- escalationTier
- policyVersion

---

## 7) Validation scenarios

1. Deterministic simulation replay:
   - same snapshot + same request => identical outputs/hash.
2. Expired simulation:
   - execute blocked until re-simulated.
3. Material mismatch:
   - flagged with `needs_review`, user notified.
4. Critical mismatch:
   - guarded mode + incident escalation.
5. Indexer lag:
   - reconciliation retries until data available or SLA escalation.

---

## 8) Acceptance mapping

- **Simulation input/output contract** → Section 2 defines required request/response fields, determinism guarantees, and gating behavior.
- **Post-trade compare + discrepancy policy** → Section 3 defines comparison fields, discrepancy classes, tolerance baselines, and policy actions.
- **Retry/escalation behavior** → Section 4 defines retry algorithms, escalation tiers, payloads, and user/operator behavior.
