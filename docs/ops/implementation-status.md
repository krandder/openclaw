# Implementation Status (Current Stable View)

_Last updated: 2026-02-18 (UTC)_

This document captures the **current implemented state** of FAO arbitration integration, including what is production-relevant vs what remains explicitly dependency-blocked.

## 1) On-chain components implemented

### 1.1 `FutarchyArbitration.sol`
Path: `repos/futarchy-fi/FAO/src/FutarchyArbitration.sol`

Implemented and stable:
- Bond-based state machine (`INACTIVE`, `YES`, `NO`, `SETTLED`)
- Flip-only bid updates with replacement bond accounting (`withdrawable` pull-payments)
- Timeout settlement (`72 hours`) with safety guard
- Queue graduation and evaluation lifecycle (`QUEUED`, `EVALUATING`)
- Evaluator wiring (`setEvaluator`, evaluator-only resolution)
- Safety accounting (`totalActiveNoBonds`, `safetyModeActive`)
- Snapshot X deterministic binding via `arbIdByExecutionPayloadHash`
- Optional futarchy payout binding via `payoutConditionIdOf`
- `isYesWinner` alias for payout semantics clarity

### 1.2 Evaluators

#### Manual mode: `ManualEvaluator.sol`
Path: `repos/futarchy-fi/FAO/src/ManualEvaluator.sol`
- Owner-controlled acceptance/rejection path for active evaluation.
- Useful for local/dev and governance-controlled manual operations.

#### Futarchy mode: `FutarchyEvaluator.sol`
Path: `repos/futarchy-fi/FAO/src/FutarchyEvaluator.sol`
- Reads CTF payout numerators/denominator for bound `conditionId`.
- Requires resolved condition (`payoutDenominator > 0`).
- Enforces strict binary payout consistency (`yes + no == denom`, no tie).
- Calls `resolveActiveEvaluation(accepted)` on arbitration contract.

### 1.3 Snapshot X strategy wrapper

`SXArbitrationExecutionStrategy.sol`
Path: `repos/futarchy-fi/FAO/src/SXArbitrationExecutionStrategy.sol`

Stable behavior:
- Snapshot X proposal approval/executability remains canonical in inner strategy.
- Wrapper enforces deterministic **binding consistency** between proposal payload hash and arbitration id when binding exists.
- Wrapper does **not** gate execution on payout winner outcome.

## 2) ID mapping and binding model

Current canonical mapping:
- `executionPayloadHash (bytes32)` -> `arbId (uint256)` stored in arbitration contract.
- Wrapper decodes payload `(arbId, innerPayload)` and checks against mapping when present.

Why this model:
- Snapshot X `getProposalStatus` does not receive raw execution payload bytes, so payload-hash keyed binding is the robust deterministic anchor.

## 3) Evaluator modes (operational)

### Manual evaluator mode
- Governance/operator decides acceptance explicitly.
- Best for controlled testing and fallback operations.

### Futarchy evaluator mode
- Acceptance derived from CTF resolved payouts for bound `conditionId`.
- Requires on-chain proposal resolution availability.

## 4) Test matrix (implemented suites)

Primary suites present under `repos/futarchy-fi/FAO/test`:
- `FutarchyArbitration.t.sol`
- `FutarchyArbitration.invariants.t.sol`
- `FutarchyEvaluator.t.sol`
- `FutarchyEvaluatorIntegration.t.sol`
- `ManualEvaluatorMode.t.sol`
- `SXArbitrationExecutionStrategy.t.sol`
- Fork suites under `test/fork/*` for env-gated chain-dependent verification

Scope covered by tests:
- Bond flip semantics and replacement accounting
- Timeout/finalization + idempotence + withdraw safety
- Queue/evaluation transitions
- Safety mode predicates and guards
- Strategy binding consistency and execution path behavior
- Evaluator integration (manual + futarchy/CTF)

## 5) Explicitly blocked dependency

`T101` remains blocked by external dependency:
- Need a resolved futarchy proposal on Gnosis where `payoutDenominator(conditionId) > 0` to complete full fork E2E proof path.

This is dependency-bound, not implementation-unknown.

## 6) What is considered stable now

Stable (implemented + tested):
- Arbitration contract core mechanics
- Queue/evaluator lifecycle
- Snapshot X binding wrapper behavior
- Manual/futarchy evaluator paths

Not yet claimable as complete due to external state:
- Final dependency-bound fork E2E evidence against a resolved real-world proposal condition.
