# Futarchy EvaluationPipeline Architecture

## Repo Locations

- **FAO contracts**: GitHub `futarchy-fi/FAO` (local clone at `/home/ubuntu/repos/futarchy-fi/FAO/` if present; older temp clones at `/tmp/FAO/` are gone)
- **Seer contracts**: GitHub `seer-pm/demo` (temp clone at `/tmp/seer-pm/` is gone)
- **Futarchy SDK (old)**: GitHub `futarchy-fi/futarchy-sdk` (replaced by `futarchy-complete-sdk` in `futarchy-web`)

## Seer Factory (existing, Reality.eth-based — NOT what we want)

The existing `FutarchyFactory` at `0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345` on Gnosis is a Seer contract.

**Source**: `/tmp/seer-pm/contracts/src/FutarchyFactory.sol`

How it works:
1. `createProposal(params)` → asks Reality.eth question → prepares CTF condition with `FutarchyRealityProxy` as oracle → deploys wrapped ERC20 position tokens → clones FutarchyProposal template
2. The oracle address passed to `conditionalTokens.prepareCondition()` is `address(realityProxy)` — this becomes part of the `conditionId` hash
3. Resolution: `FutarchyRealityProxy.resolve(proposal)` reads Reality.eth answer → calls `conditionalTokens.reportPayouts(questionId, payouts)`

**Key**: `conditionId = keccak256(oracle, questionId, outcomeSlotCount)`. The oracle is whoever calls `reportPayouts()` — CTF enforces `msg.sender` matches.

**Constructor params**: `_proposal` (template), `_arbitrator` (Kleros), `_realitio` (Reality.eth), `_wrapped1155Factory`, `_conditionalTokens`, `_realityProxy`, `_questionTimeout`

**CreateProposalParams struct**: `marketName`, `collateralToken1`, `collateralToken2`, `category`, `lang`, `minBond`, `openingTime`

**FutarchyProposal** (`/tmp/seer-pm/contracts/src/FutarchyProposal.sol`): Clone-pattern contract. Stores `conditionId`, `questionId`, `collateralToken1/2`, `wrapped1155[]` (4 outcome tokens). Key views: `conditionId()`, `wrappedOutcome(index)`, `collateralToken1()`, `collateralToken2()`. Initialized via `initialize(marketName, outcomes, params, realityProxy)`.

## What We Need Instead

We do NOT want Reality.eth/Kleros resolution. We need a custom factory where the oracle is configurable. Three new contracts needed:

### 1. ArbitrationFutarchyFactory
Fork of Seer's `FutarchyFactory`. Strips out Reality.eth (`askRealityQuestion`, `realitio`, `arbitrator`). Takes a configurable oracle address instead. Uses a simpler questionId derivation (no Reality.eth question).

### 2. SnapshotExecutionProxy (replaces FutarchyRealityProxy)
The CTF oracle that resolves based on whether the SnapshotX proposal was **actually executed** (not on the arbitration outcome, not on TWAP).

Reads from SnapshotX `Space.getProposalStatus(proposalId)`:
- `Executed` → `reportPayouts([1, 0])` (YES)
- `Rejected` or `Cancelled` → `reportPayouts([0, 1])` (NO)
- Anything else → revert (not final)

Note: `Rejected` is computed (not stored) but deterministic once `block.number > maxEndBlockNumber`. `cancel()` is Space-owner-only (DAO multisig), not proposal author.

### 3. Updated EvaluationPipeline
Uses the new factory instead of the FAO orchestrator. Creates futarchy proposals with the custom oracle.

## Two-Step Resolution (CRITICAL ARCHITECTURE)

There are TWO separate resolution events, not one:

### Step 1: TWAP Oracle Decision (separate CTF boolean)
- Compares YES pool price vs NO pool price (e.g., YES_TOKEN/YES_WXDAI vs NO_TOKEN/NO_WXDAI)
- This is a **separate CTF condition** from the market settlement
- Resolves FIRST, based on time-weighted average prices
- This is the "futarchy signal" — what the market thinks

### Step 2: Market Settlement
- Determines which tokens (YES or NO) are redeemable for underlying
- Resolved by the SnapshotExecutionProxy based on whether SX proposal was executed
- Happens AFTER the TWAP decision and execution

### Flow (no circular dependency):
```
Trading period → TWAP oracle reads prices → decides YES/NO (Step 1)
→ Execution strategy uses TWAP decision to allow/block SX execution
→ SX proposal gets executed (or doesn't)
→ SnapshotExecutionProxy resolves market CTF (Step 2)
```

### What EvaluationPipeline reads:
The EvaluationPipeline should read the **TWAP oracle decision** (Step 1) to resolve the FutarchyArbitration — NOT the market settlement CTF. The TWAP decision is the futarchy signal.

In binding futarchy, Step 2 always matches Step 1 (if TWAP says YES, execution happens). In non-binding futarchy, they can diverge.

## SnapshotX (sx-evm) Key Facts

**Source**: `/tmp/FAO/lib/sx-evm/src/`

### Proposal Lifecycle
- `FinalizationStatus`: `Pending` (0), `Executed` (1), `Cancelled` (2) — stored on-chain
- `ProposalStatus`: `VotingDelay`, `VotingPeriod`, `VotingPeriodAccepted`, `Accepted`, `Executed`, `Rejected`, `Cancelled` — computed by execution strategy
- `Space.getProposalStatus(proposalId)` delegates to `proposal.executionStrategy.getProposalStatus()`
- `execute()` is permissionless (anyone can call), sets `finalizationStatus = Executed`
- `cancel()` is Space-owner-only, only works when `finalizationStatus == Pending`
- `Rejected` is never stored, computed from `block.number > maxEndBlockNumber && !accepted`

### SXArbitrationExecutionStrategy (our contract)
- BINDING mode: `Accepted` when arbitration accepts, `Rejected` when rejects, `VotingPeriod` when unsettled
- VETO mode: arbitration pre-filters, votes have final say
- `arbId = uint256(proposal.executionPayloadHash)`
- Note: BINDING mode doesn't check `finalizationStatus` — only returns `Accepted`/`Rejected`/`VotingPeriod`

## Existing Contracts in FAO Repo

### Already implemented (in /tmp/FAO/src/):
- `FutarchyArbitration.sol` — Bond escalation game with graduation queue + evaluator settlement
- `FutarchyEvaluator.sol` — Manual CTF bridge (owner binds proposalId → futarchyProposal, reads CTF payouts)
- `ManualEvaluator.sol` — Simple owner-controlled evaluator (reference)
- `IFutarchyArbitrationEvaluator.sol` — Interface: `arbitration()` + `resolve(proposalId) returns (bool)`
- `FutarchyOfficialProposalOrchestrator.sol` — Atomic create + pool init + migrate (uses Seer factory)
- `FutarchyLiquidityManager.sol` — Spot↔conditional liquidity migration
- `FutarchyOfficialProposalSource.sol` — Single-slot official proposal registry
- `FutarchyCtfSettlementOracle.sol` — CTF-based settlement oracle
- `SXArbitrationExecutionStrategy.sol` — SX execution strategy for arbitration
- `EvaluationPipeline.sol` — Automated evaluator that creates futarchy markets via orchestrator (needs updating to use new factory)
- `ArbitrationFutarchyProposal.sol` — Clone-pattern proposal template (no Reality.eth dependency)
- `ArbitrationFutarchyFactory.sol` — Factory fork: configurable oracle, no Reality.eth, simple questionId derivation
- `SnapshotExecutionProxy.sol` — CTF oracle for market settlement (Step 2), reads SX Space status

### ArbitrationFutarchyFactory (implemented 2026-02-26)
Fork of Seer's FutarchyFactory at `/tmp/FAO/src/ArbitrationFutarchyFactory.sol`. 16 tests passing.
- Constructor: `(proposalTemplate, oracle, wrapped1155Factory, conditionalTokens)` — no Reality.eth
- `CreateProposalParams`: simplified to `(marketName, collateralToken1, collateralToken2)`
- questionId: `keccak256(abi.encodePacked(address(factory), proposals.length))` (sequential nonce)
- Uses `ArbitrationFutarchyProposal` as clone template instead of Seer's `FutarchyProposal`
- Prepares CTF condition with configurable `oracle` address (e.g. SnapshotExecutionProxy)

### SnapshotExecutionProxy (implemented 2026-02-26)
At `/tmp/FAO/src/SnapshotExecutionProxy.sol`. 19 tests passing.
- Resolves market settlement CTF (Step 2) based on SX execution state
- `bind(futarchyProposal, space, sxProposalId)` — restricted to `binder` address
- `resolve(futarchyProposal)` — permissionless, reads SX status, reports payouts to CTF
- Executed → [1,0] (YES), Rejected/Cancelled → [0,1] (NO), anything else → revert
- Broken execution strategy → auto-settles as NO (can't execute = rejected)
- Gas griefing protection: `POST_CALL_GAS_FLOOR = 100_000` checks gasleft() after catch to prevent attacker from forcing NO settlement with low gas on a valid Executed proposal

### CTF on Gnosis
- ConditionalTokens: `0xCeAfDD6bc0bEf976fdCd1112955828E00543c0Ce`
- Outcome index 0 = YES, index 1 = NO
- `payoutDenominator(conditionId) > 0` means resolved
- `payoutNumerators(conditionId, 0/1)` gives resolution
- `reportPayouts(questionId, payouts)` enforces `msg.sender == oracle` via conditionId hash

## Current State (2026-02-26)

### Implemented — TWAP Oracle + Updated EvaluationPipeline

**FutarchyTWAPOracle** (`src/FutarchyTWAPOracle.sol`, 303 lines, 34 tests):
- Tick-based TWAP comparison: reads `getTimepoints()` from Algebra pools, computes mean tick over `[deadline - twapWindow, deadline]`, normalizes for token ordering
- `bind(proposal, yesPool, noPool, yesBase, noBase)` — called by EvaluationPipeline
- `resolve(proposal)` — permissionless after tradingPeriod; compares `yesTick > noTick + threshold`
- `getDecision(proposal)` — view for EvaluationPipeline to read result
- `setConfig(tradingPeriod, twapWindow, thresholdTicks)` — DAO-only
- Gas griefing protection: EIP-150 gasleft() check; broken pools default to rejection
- Direct oracle (not CTF-mediated) — stores boolean decision directly

**Updated EvaluationPipeline** (`src/EvaluationPipeline.sol`):
- Constructor now takes `(arbitration, orchestrator, twapOracle, algebraFactory)` — replaced `conditionalTokens`
- `startEvaluation()` now also looks up YES/NO pools from algebraFactory and calls `twapOracle.bind()`
- `resolve()` reads `twapOracle.getDecision()` instead of CTF payouts
- `_bindToTWAPOracle()` internal helper (extracted to avoid stack-too-deep)

### PRs and CI Status

- **PR #7** (`arbitration/phase8-e2e` → `main`): Base PR with FutarchyArbitration, evaluators, SX strategy, SnapshotExecutionProxy, factory. 5,323 lines across 59 files. CI fails on `forge fmt --check`.
- **PR #8** (`feat/twap-oracle` → `arbitration/phase8-e2e`): TWAP oracle + EvaluationPipeline update. CI fails on `forge fmt --check`.
- Both PRs need `forge fmt` applied and committed. PR #8's `foundry.toml` fix (remove `src/=lib/sx-evm/src/` remapping) should be cherry-picked into PR #7 first.
- All 165 tests pass locally after the foundry.toml fix.

### Remaining Work

1. **Fix CI**: Run `forge fmt` on both branches, cherry-pick foundry.toml fix into PR #7
2. **Consider splitting PR #7**: It's very large (59 files). Could be split into incremental PRs by phase
3. **Orchestrator update**: `FutarchyOfficialProposalOrchestrator` still wraps Seer's factory via `IFutarchyFactoryLike`. May need updating to use `ArbitrationFutarchyFactory`, or EvaluationPipeline can bypass it
4. **Integration wiring**: Connect EvaluationPipeline → ArbitrationFutarchyFactory → SnapshotExecutionProxy (full end-to-end)
5. **Per-proposal TWAP config overrides**: The `ProposalTWAP` struct has room for per-proposal fields, DAO-gated
