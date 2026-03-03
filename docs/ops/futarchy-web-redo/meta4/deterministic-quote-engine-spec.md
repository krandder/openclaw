# WEBREDO-M4-05 — Deterministic Quote Engine Spec (buy/sell/split/merge/redeem)

Task: T675  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define deterministic quote contracts for:
- buy
- sell
- split
- merge
- redeem

The quote engine MUST produce reproducible outputs for the same normalized input, across retries and across nodes with identical market state snapshots.

Goals:
- ensure operation-level formula and rounding consistency,
- enforce idempotent quote behavior and replay guarantees,
- provide verifiable fixtures and mismatch-handling procedures.

Non-goals:
- changing on-chain settlement logic,
- replacing market math primitives,
- defining UI copy beyond required error semantics.

---

## 2) Formula and rounding contracts per operation (required)

### 2.1 Global numeric rules

- Internal math precision: fixed-point decimal with 18-decimal canonical scale.
- Inputs normalized before calculation:
  - amount fields clamped to `>= 0`
  - token decimals converted to canonical scale
  - fee/slippage basis points validated in range.
- Rounding policy is operation-aware and safety-biased:
  - values representing user receive amounts round **down**,
  - values representing user pay amounts round **up**,
  - fees round **up** to avoid under-collection.

Deterministic arithmetic requirements:
- all divide operations must specify integer strategy explicitly (`floor_div`, `ceil_div`) and never rely on language default floating behavior,
- overflow/underflow or out-of-range intermediate values must return deterministic `INPUT_INVALID`/`ROUNDING_POLICY_UNSUPPORTED` and never produce partial quote outputs,
- zero-denominator conditions (e.g., invalid price/ratio) are hard errors and non-executable.

### 2.2 BUY quote contract

Given:
- `inputAmount` (quote token in)
- `priceYes`, `priceNo`
- `feeBps`, `slippageBps`

Formula (canonical):
1. `grossOutcome = inputAmount / selectedSidePrice`
2. `feeAmount = ceil(grossOutcome * feeRate)`
3. `netOutcome = floor(grossOutcome - feeAmount)`
4. `minOutcome = floor(netOutcome * (1 - slippageRate))`

Required rounded fields:
- `estimatedOutcome` = `netOutcome` (round down)
- `maxInput` = inputAmount (round up if derived)
- `feeAmount` (round up)
- `minOutcome` (round down)

### 2.3 SELL quote contract

Given:
- `outcomeAmount` (YES/NO units in)
- side price + fee/slippage

Formula (canonical):
1. `grossProceeds = outcomeAmount * selectedSidePrice`
2. `feeAmount = ceil(grossProceeds * feeRate)`
3. `netProceeds = floor(grossProceeds - feeAmount)`
4. `minProceeds = floor(netProceeds * (1 - slippageRate))`

Required rounded fields:
- `estimatedProceeds` (round down)
- `feeAmount` (round up)
- `minProceeds` (round down)

### 2.4 SPLIT quote contract

Split converts collateral to paired outcome tokens.

Formula:
1. `splitUnitsGross = collateralIn / unitCollateralRatio`
2. `feeAmount = ceil(splitUnitsGross * feeRate)` when split fee applies
3. `splitUnitsNet = floor(splitUnitsGross - feeAmount)`

Output constraints:
- YES output and NO output MUST be equal to `splitUnitsNet`.
- Any imbalance is invalid and must fail quote generation.

### 2.5 MERGE quote contract

Merge converts equal YES+NO amounts back to collateral.

Formula:
1. `mergeableUnits = min(yesIn, noIn)`
2. `grossCollateral = mergeableUnits * unitCollateralRatio`
3. `feeAmount = ceil(grossCollateral * feeRate)` when merge fee applies
4. `netCollateral = floor(grossCollateral - feeAmount)`

Output constraints:
- Remainder outcome on either side returned as `unmergedRemainder`.
- `mergeableUnits` must be integer in canonical base units.

### 2.6 REDEEM quote contract

Redeem settles outcome units against resolved payout vector.

Given payout weights:
- `payoutYes`, `payoutNo` in `[0,1]`
- `payoutYes + payoutNo = 1` unless explicit exceptional market mode.

Formula:
1. `grossRedeem = yesIn * payoutYes + noIn * payoutNo`
2. `feeAmount = ceil(grossRedeem * feeRate)` when redeem fee applies
3. `netRedeem = floor(grossRedeem - feeAmount)`

Output constraints:
- Redeem quote requires finalized resolution snapshot ID.
- If market unresolved, return deterministic `REDEEM_UNAVAILABLE_UNRESOLVED` error.

### 2.7 Canonical output envelope

Every operation returns:
- `operation`
- `quoteId`
- `requestHash`
- `marketId`
- `stateSnapshotId`
- `inputsNormalized`
- `computedFields`
- `roundingPolicyVersion`
- `expiresAt`

---

## 3) Idempotency and replay expectations (required)

### 3.1 Idempotency keying

Quote request idempotency key:
- `idempotencyKey = hash(operation + normalizedInputs + marketId + stateSnapshotId + roundingPolicyVersion)`

Rules:
- Repeated request with same key MUST return byte-equivalent `computedFields`.
- Quote may differ only in metadata fields (`servedAt`, trace IDs) if configured outside signed payload.

### 3.2 Replay guarantees

- Replay of a request against the same `stateSnapshotId` MUST yield identical economic outputs.
- Replay against a newer state snapshot may change outputs and must set `replayedAgainstNewSnapshot=true`.
- Expired quotes are replayable for audit but must be marked `nonExecutable=true`.

Fail-closed replay rule:
- if request normalization version or rounding policy version cannot be resolved exactly, replay must fail with `ROUNDING_POLICY_UNSUPPORTED` (no best-effort recomputation).

### 3.3 Deterministic ordering and serialization

- All numeric fields serialized as canonical decimal strings (no locale variance).
- Object field order in signed payload is canonicalized.
- Hashing algorithm and normalization rules versioned; version included in response.

### 3.4 Retry behavior

- Network retry with same idempotency key must be safe.
- Server-side dedup window minimum: 15 minutes.
- Duplicate in-flight requests should collapse to one computation path where feasible.

### 3.5 Cross-node determinism

- Nodes using identical snapshot and policy version must produce equal `requestHash` and `computedFields`.
- Any cross-node mismatch is a severity-high incident and triggers mismatch handling in Section 4.

---

## 4) Verification fixtures and mismatch handling (required)

### 4.1 Fixture suite requirements

Provide deterministic fixtures per operation class:
- nominal case
- boundary precision case
- min amount case
- large amount case
- high fee/slippage case
- unavailable/unresolved case (where applicable)

Each fixture must include:
- full normalized input payload
- snapshot metadata (`stateSnapshotId`, timestamp)
- expected computed output fields
- expected request hash
- expected operation status/error code

### 4.2 Golden fixtures and regression policy

- Store fixtures as versioned golden files.
- Any change in formula/rounding policy requires:
  - policy version bump,
  - golden fixture refresh,
  - explicit changelog entry describing economic impact.

### 4.3 Mismatch detection

Mismatch triggers:
- computed field differs from expected fixture,
- request hash differs for identical normalized inputs,
- cross-node result divergence under same snapshot.

On mismatch:
1. mark quote result `verificationFailed=true`,
2. block executability for affected quote,
3. emit incident event `quote_determinism_mismatch`,
4. attach mismatch diff payload (field-by-field),
5. route to operator diagnostics.

### 4.4 User-facing mismatch behavior

- Return deterministic error code: `QUOTE_VERIFICATION_FAILED`.
- Avoid silent fallback to unverified quote.
- Prompt re-quote against latest snapshot.

### 4.5 Operator mismatch workflow

Operator panel must expose:
- failing quote IDs
- snapshot and policy versions
- fixture key used for verification
- first-seen/last-seen timestamps
- ack + suppression controls with TTL and audit reason

---

## 5) Error taxonomy

Canonical error codes:
- `INPUT_INVALID`
- `STATE_SNAPSHOT_MISSING`
- `QUOTE_EXPIRED`
- `REDEEM_UNAVAILABLE_UNRESOLVED`
- `IDEMPOTENCY_CONFLICT`
- `QUOTE_VERIFICATION_FAILED`
- `ROUNDING_POLICY_UNSUPPORTED`

All errors must include:
- `errorCode`
- `messageKey`
- `operation`
- `requestHash` (if derivable)
- `stateSnapshotId` (if known)

---

## 6) Telemetry and audit

Required events:
- `quote_generated`
- `quote_replayed`
- `quote_expired`
- `quote_verification_passed`
- `quote_determinism_mismatch`

Required audit fields:
- operation
- marketId
- stateSnapshotId
- roundingPolicyVersion
- requestHash
- quoteId
- idempotencyKey

---

## 7) Validation scenarios

1. BUY deterministic replay:
   - same snapshot + same input => identical output and hash.
2. SELL boundary rounding:
   - fee rounding up and proceeds rounding down enforced.
3. SPLIT/MERGE parity:
   - split produces symmetric YES/NO; merge consumes min side deterministically.
4. REDEEM unresolved:
   - deterministic unavailable error returned.
5. Cross-node verification:
   - mismatch triggers verification-failed path and operator incident payload.

---

## 8) Acceptance mapping

- **Formula and rounding contracts per operation** → Section 2 defines operation formulas, rounding direction, and output envelope.
- **Idempotency and replay expectations** → Section 3 defines keying, replay semantics, canonical serialization, and retry safety.
- **Verification fixtures and mismatch handling** → Section 4 defines fixture design, golden policy, mismatch triggers, user handling, and operator workflow.
