# FAO Arbitration + SnapshotX Architecture (Current)

_Last updated: 2026-02-18 (UTC)_

## 1) High-level architecture

```text
Snapshot X Space
  -> calls Execution Strategy (wrapper)
       SXArbitrationExecutionStrategy
         -> validates payload-hash binding consistency (if bound)
         -> delegates approval/execution semantics to inner strategy

FutarchyArbitration
  - owns payout-oriented arbitration state machine
  - tracks arbId bindings by executionPayloadHash
  - controls queue/evaluation lifecycle
  - delegates decision finalization to evaluator module

Evaluator module (pluggable)
  A) ManualEvaluator: operator-controlled resolve
  B) FutarchyEvaluator: CTF payout-derived resolve
```

## 2) Contract responsibilities

### `FutarchyArbitration`
- Registry and lifecycle authority for arbitration decisions (`arbId`).
- Bond game mechanics and replacement accounting.
- Queue graduation threshold (`requiredYes(queueLen) = baseX * 2^queueLen`).
- Single active evaluation and evaluator callback resolution.
- Optional mapping of arbitration proposal to futarchy payout condition id.

### `SXArbitrationExecutionStrategy`
- Wrapper around Snapshot X inner execution strategy.
- Ensures deterministic arbId/payload-hash binding consistency when binding exists.
- Does not redefine Snapshot X approval rules.

### `ManualEvaluator` / `FutarchyEvaluator`
- Shared interface: evaluator controls arbitration resolution of active proposal.
- `ManualEvaluator`: explicit owner decision.
- `FutarchyEvaluator`: reads CTF payout outcome and maps to accepted/rejected.

## 3) Data model and key links

### Core identifiers
- `arbId` (uint256): arbitration proposal id
- `executionPayloadHash` (bytes32): Snapshot X proposal payload digest
- `conditionId` (bytes32): CTF payout condition for futarchy-mode settlement

### Mappings
- `arbIdByExecutionPayloadHash[executionPayloadHash] = arbId`
- `payoutConditionIdOf[arbId] = conditionId` (optional; required for futarchy evaluator mode)

## 4) State machine summary

### Arbitration proposal states
- `INACTIVE` -> `YES`/`NO` (flip transitions with bond requirements)
- `YES`/`NO` -> `QUEUED` (if graduation threshold met)
- `QUEUED` -> `EVALUATING` (`startNextEvaluation`)
- `EVALUATING` -> `SETTLED` (evaluator callback)

### Settlement semantics
- Winner side receives payout accounting in contract ledger.
- Users withdraw via pull-payment `withdraw()`.

## 5) Safety controls

- `totalActiveNoBonds` tracks aggregate active NO exposure.
- `safetyModeActive()` gates risky paths (notably YES-by-timeout behavior).
- Queue size bounded by `MAX_QUEUE`.

## 6) Test architecture

### Local deterministic suites
- Core arbitration logic
- Invariant/conservation behavior
- Evaluator mode logic
- Wrapper strategy behavior

### Env-gated fork suites
- Snapshot X integration behavior on fork
- Futarchy evaluator/CTF integration checks
- Full-path checks requiring resolved on-chain futarchy condition

## 7) Known external dependency boundary

Architecture-complete but dependency-gated verification remains:
- To fully close fork E2E path, must target a resolved real futarchy condition (`payoutDenominator > 0`) on Gnosis.

## 8) Out-of-scope for this architecture doc

- Deployment scripts/runbooks per environment
- Governance process for parameter tuning over time
- Frontend/UI orchestration concerns

These are tracked in separate operational docs/task items.
