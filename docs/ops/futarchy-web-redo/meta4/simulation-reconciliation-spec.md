# WEBREDO-M4-07 Pre-Trade Simulation + Post-Trade Reconciliation Spec

Date: 2026-03-03  
Task: T677  
Status: Execution-ready  
Owner: META-4 execution correctness + deterministic mismatch handling  
Depends on: WEBREDO-M4-05 deterministic quote engine spec, WEBREDO-M4-03 market detail contract, META-1 error taxonomy  
Scope: pre-submit simulation gate, post-settlement reconciliation engine, retry/escalation behavior

## 1) Purpose

Define deterministic pre-trade simulation and post-trade reconciliation flows so execution outcomes are explainable, replayable, and safe under drift.

This spec answers:
- What is the canonical simulation input/output contract before signing/submitting?
- How are expected quote outcomes compared with actual execution results after settlement?
- What retry and escalation policy is required when mismatches or uncertain states occur?

This spec defines execution safety contracts and mismatch policy. It does not define wallet UI polish or chain-specific MEV strategy.

## 2) In scope and non-goals

In scope:
- canonical pre-trade simulation request/response schema
- deterministic simulation decision reducer (`allow|block|requote|retry|escalate`)
- post-trade expected-vs-actual reconciliation schema and discrepancy taxonomy
- retry budgets/backoff policy for transient failures
- escalation path for unresolved or high-severity discrepancies

Out of scope:
- quote generation internals (covered in M4-05)
- cross-chain bridge finality semantics
- accounting/bookkeeping outside trade-level reconciliation record

## 3) Determinism principles

1. **Same evidence, same verdict**: identical normalized inputs MUST produce identical policy decisions.
2. **Integer economics only**: amount deltas are computed in raw integer units; no float tolerances for economic fields.
3. **Fail closed on uncertainty**: unknown or conflicting execution state blocks user-success claims.
4. **Policy before UX**: reducer decision is authoritative; UX cannot override safety class.
5. **Audit-first**: every simulation/reconciliation decision is reconstructable from stored artifacts.

## 4) End-to-end lifecycle

1. Quote is produced (M4-05) with `quoteId`, `quoteKey`, `snapshotRef`, and protection fields (`minOutRaw`, max-in where relevant).
2. Pre-trade simulation runs against normalized submit payload and latest chain state.
3. Simulation reducer emits one deterministic decision:
   - `ALLOW_SUBMIT`
   - `REQUOTE_REQUIRED`
   - `RETRYABLE_SIMULATION_FAILURE`
   - `BLOCK_SUBMIT`
   - `ESCALATE`
4. If allowed, signed tx is submitted and tracked to terminal state (`confirmed|reverted|dropped|unknown`).
5. Post-trade reconciliation compares expected vs actual deltas and emits final reconciliation verdict:
   - `MATCH`
   - `BENEFICIAL_DRIFT`
   - `ACCEPTED_WITHIN_POLICY`
   - `DISCREPANCY_RETRYABLE`
   - `DISCREPANCY_ESCALATED`

## 5) Pre-trade simulation contract

### 5.1 Simulation request (required fields)

- `simulationId` (deterministic UUIDv5 or hash-based id from request fingerprint)
- `chainId`
- `marketId`
- `operation` (`buy|sell|split|merge|redeem`)
- `quoteRef`:
  - `quoteId`
  - `quoteKey`
  - `inputHash`
  - `snapshotRef`
  - `engineVersion`
  - `feeScheduleVersion`
- `submitIntent` (normalized exact payload that would be signed)
- `protection`:
  - `minOutRaw` (or per-leg)
  - `maxInRaw` for exact-out flows
  - `slippageBps`
- `account`:
  - `sender`
  - `noncePolicy` (`next|explicit`)
  - `balanceProofRef` (optional cache key)
- `executionContext`:
  - `blockTag` (`latest|pending|number`)
  - `rpcPolicyRef`
  - `deadlineMs`

Fingerprint:
`simulationKey = hash(chainId, marketId, operation, quoteKey, submitIntent, protection, sender, blockTag, engineVersion, feeScheduleVersion)`

Contract:
- identical `simulationKey` MUST map to identical economic comparison fields and decision code
- non-deterministic metadata (latency, rpc host, trace ids) is excluded from `simulationKey`

### 5.2 Simulation response (required fields)

- `simulationId`, `simulationKey`
- `status` (`ok|invalid|rpc_error|timeout|unavailable`)
- `decision` (`ALLOW_SUBMIT|REQUOTE_REQUIRED|RETRYABLE_SIMULATION_FAILURE|BLOCK_SUBMIT|ESCALATE`)
- `decisionReasonCode` (single canonical top reason)
- `reasonCodes[]` (ordered by severity then deterministic lexical tie-break)
- `simulatedAtMs`
- `blockRef`:
  - `blockNumber`
  - `blockHash` (if available)
  - `stateRootRef` (optional)
- `expectedFromQuote`:
  - `amountInRaw`
  - `expectedOutRaw`
  - `minOutRaw`
  - `feeRaw`
- `simulatedOutcome`:
  - `amountInRaw`
  - `amountOutRaw`
  - `feeRaw`
  - `gasUsedEstimate`
  - `revertCode` (if simulation reverted)
- `delta`:
  - `outDeltaRaw = simulatedOutcome.amountOutRaw - expectedFromQuote.expectedOutRaw`
  - `feeDeltaRaw = simulatedOutcome.feeRaw - expectedFromQuote.feeRaw`
  - `minOutHeadroomRaw = simulatedOutcome.amountOutRaw - expectedFromQuote.minOutRaw`
- `artifacts`:
  - `traceRef` (call trace / sim trace pointer)
  - `rpcResponseHash`
  - `policyVersion`

### 5.3 Simulation output invariants (normative)

To keep replay deterministic, implementations MUST enforce:

- `status=ok` implies `simulatedOutcome` and `delta` are present.
- `status!=ok` implies `simulatedOutcome.amountOutRaw` is omitted (not zero-filled) and `decision` MUST be one of `RETRYABLE_SIMULATION_FAILURE|ESCALATE|BLOCK_SUBMIT`.
- `decisionReasonCode` MUST equal the first element of `reasonCodes[]`.
- `reasonCodes[]` MUST be stable-sorted by `(severityRank, lexicalCode)`.
- `expectedFromQuote.minOutRaw` MUST equal the submit protection value used for signing.
- `simulationKey` and `decision` are immutable once persisted; retried attempts produce new attempt artifacts but cannot mutate prior attempt records.

### 5.4 Pre-trade decision rules

Ordered rules (first match wins):

1. **Malformed or quote mismatch**
   - if quote/input hash/snapshot/version mismatch -> `REQUOTE_REQUIRED` (`SIM_QUOTE_MISMATCH`)
2. **Hard simulation revert**
   - if deterministic revert (`ALLOWANCE`, `BALANCE`, `DEADLINE`, `INVALID_MARKET`) -> `BLOCK_SUBMIT`
3. **Min-out violation in simulation**
   - if `simulatedOutcome.amountOutRaw < minOutRaw` -> `BLOCK_SUBMIT` (`SIM_MIN_OUT_VIOLATION`)
4. **Economic drift requiring requote**
   - if simulation succeeds but quote-sensitive fields differ from current policy assumptions (snapshot drift, fee schedule drift) -> `REQUOTE_REQUIRED`
5. **Transient infra failure**
   - `timeout|rpc_error|unavailable` and retry budget remaining -> `RETRYABLE_SIMULATION_FAILURE`
6. **Uncertain/contradictory results**
   - conflicting node responses after retry budget -> `ESCALATE`
7. **Otherwise**
   - `ALLOW_SUBMIT`

Determinism rule: reason precedence is fixed (`security` > `economic` > `integrity` > `infrastructure` > `informational`).

## 6) Post-trade reconciliation contract

### 6.1 Reconciliation input (required)

- `reconciliationId` (deterministic from `txHash + quoteKey + policyVersion`)
- `txRef`:
  - `txHash`
  - `chainId`
  - `sender`
  - `submittedAtMs`
  - `includedBlockNumber` (nullable until known)
- `quoteRef` (`quoteId`, `quoteKey`, `snapshotRef`, `engineVersion`, `feeScheduleVersion`)
- `preTradeSimulationRef` (`simulationId`, `decision`, `simulated block`)
- `expectedSettlement`:
  - `expectedInRaw`
  - `expectedOutRaw`
  - `minOutRaw`
  - `expectedFeeRaw`
  - `expectedTokenDelta[]` (token address -> signed raw delta)
- `actualSettlement` (from receipt/log decoding/state diff):
  - `actualInRaw`
  - `actualOutRaw`
  - `actualFeeRaw`
  - `actualTokenDelta[]`
  - `txStatus` (`success|reverted|dropped|unknown`)
  - `revertReason` (if present)
  - `confirmations`
- `policyVersion`

### 6.2 Reconciliation output (required)

- `reconciliationId`
- `verdict` (`MATCH|BENEFICIAL_DRIFT|ACCEPTED_WITHIN_POLICY|DISCREPANCY_RETRYABLE|DISCREPANCY_ESCALATED`)
- `severity` (`info|warning|error|critical`)
- `discrepancyClass` (single top class)
- `discrepancyClasses[]` (all classes)
- `economicDelta`:
  - `outDeltaRaw = actualOutRaw - expectedOutRaw`
  - `feeDeltaRaw = actualFeeRaw - expectedFeeRaw`
  - `vsMinOutDeltaRaw = actualOutRaw - minOutRaw`
- `reasonCodes[]`
- `recommendedAction` (`close|user_notice|auto_retry_reconcile|manual_review|halt_market_path`)
- `auditRef` (immutable audit blob hash)
- `reconciledAtMs`

### 6.3 Discrepancy taxonomy + deterministic policy

Classes and required handling:

- `NO_DISCREPANCY`
  - Criteria: all economic fields match exactly
  - Verdict: `MATCH`, Action: `close`

- `BENEFICIAL_OUT_DELTA`
  - Criteria: `actualOutRaw > expectedOutRaw` and all guardrails satisfied
  - Verdict: `BENEFICIAL_DRIFT`, Action: `close` + informational telemetry

- `WITHIN_POLICY_NON_ECONOMIC_DRIFT`
  - Criteria: economic match, non-economic differences only (gas usage, non-critical logs)
  - Verdict: `ACCEPTED_WITHIN_POLICY`, Action: `close`

- `UNDER_DELIVERY`
  - Criteria: `actualOutRaw < expectedOutRaw`
  - If `actualOutRaw < minOutRaw`: severity `critical`, verdict `DISCREPANCY_ESCALATED`, action `halt_market_path`
  - Else: severity `error`, verdict `DISCREPANCY_ESCALATED`, action `manual_review`

- `OVER_CHARGE`
  - Criteria: `actualInRaw > expectedInRaw` or `actualFeeRaw > expectedFeeRaw` beyond allowed explicit policy toggle
  - Verdict: `DISCREPANCY_ESCALATED`, action `manual_review`

- `UNEXPECTED_TOKEN_DELTA`
  - Criteria: decoded token balance deltas differ from expected token map
  - Verdict: `DISCREPANCY_ESCALATED`, action `manual_review`

- `UNCERTAIN_EXECUTION_STATE`
  - Criteria: receipt unavailable, reorg window unresolved, conflicting indexer/node views
  - Verdict: `DISCREPANCY_RETRYABLE` while retry budget remains, then `DISCREPANCY_ESCALATED`

No tolerance windows are allowed for economic raw amount comparisons unless a policy version explicitly adds one; if enabled later, tolerance must be encoded in `policyVersion` and audit record.

### 6.4 Deterministic compare algorithm (normative)

Comparator order (stop at first terminal class):

1. Validate artifact completeness (quoteRef, txRef, expectedSettlement, actualSettlement). Missing mandatory evidence -> `UNCERTAIN_EXECUTION_STATE`.
2. If `txStatus` is `unknown|dropped` and retry budget remains -> `UNCERTAIN_EXECUTION_STATE`.
3. If `txStatus=reverted` -> classify `UNDER_DELIVERY` with severity `critical` unless explicit non-economic revert policy says otherwise.
4. Compare token map cardinality and keys; any mismatch -> `UNEXPECTED_TOKEN_DELTA`.
5. Compare per-token signed raw deltas; first mismatch key (lexical order) is primary evidence key.
6. Compare aggregate economics in fixed order: `actualOutRaw`, `actualInRaw`, `actualFeeRaw`.
7. Assign class using section 6.3 rules.
8. Resolve verdict/action from class with a static lookup table keyed by `(class, policyVersion)`.

Determinism constraints:

- Normalization must canonicalize token addresses to lowercase checksum-free hex before compare.
- Integer parsing must reject scientific notation and decimal strings.
- Multi-source receipt/indexer disagreements are not averaged; they map to `UNCERTAIN_EXECUTION_STATE`.

## 7) Retry policy

### 7.1 Pre-trade simulation retries

Allowed only for infrastructure/transient classes (`timeout`, `rpc_error`, `node_unavailable`, `rate_limited`).

- `maxAttempts = 3` (initial + 2 retries)
- Backoff schedule: `250ms`, `750ms` (deterministic, no random jitter in policy decisions)
- Each attempt logs `attemptIndex`, `rpcEndpointRef`, `responseHash`
- If any retry returns deterministic hard-fail (`minOut violation`, hard revert), stop early and return terminal decision

Retry exhaustion result:
- unresolved transient failure -> `RETRYABLE_SIMULATION_FAILURE` if user can manually retry
- contradictory successful outcomes across nodes -> `ESCALATE`

### 7.2 Post-trade reconciliation retries

Used when final state is uncertain, not when deterministic discrepancy already exists.

- Poll/fetch retry budget:
  - `maxReceiptFetchAttempts = 6`
  - Backoff: `1s`, `2s`, `4s`, `8s`, `16s`, `32s`
- Reorg safety gate:
  - do not mark final `MATCH`/`ESCALATED` until `minConfirmations` policy reached
- Multi-source check (if enabled): compare RPC receipt + indexer decode; mismatch -> `UNCERTAIN_EXECUTION_STATE`

After budget exhaustion or confirmation timeout:
- emit `DISCREPANCY_ESCALATED`
- create manual review ticket with full artifacts

Fail-closed retry rule:
- retries must never mutate expected settlement baseline; only evidence collection is retried,
- if retry returns mutually contradictory `actualSettlement` payloads with equal confidence, classify `UNCERTAIN_EXECUTION_STATE` and escalate (no majority-vote reconciliation).

## 8) Escalation behavior

Escalation triggers:
- any `critical` discrepancy class
- repeated unresolved uncertain state after retry exhaustion
- deterministic mismatch on protected fields (`minOut`, token deltas, fee overcharge)
- contradictory evidence that violates deterministic reducer assumptions

Required escalation actions:
- freeze affected execution path for that market/operation tuple (`marketId + operation`) when severity is `critical`
- emit high-priority incident event with reason code and artifact refs
- generate operator packet:
  - quote payload + hashes
  - simulation trace refs
  - tx receipt/log decode artifacts
  - reconciliation diff object
  - reducer policy version and exact rule id hit
- user-facing status must be explicit: `Trade submitted; reconciliation pending manual review` (never false-success)

## 9) Telemetry + audit requirements

Minimum events:
- `pretrade_simulation_started`
- `pretrade_simulation_completed`
- `pretrade_simulation_decision`
- `posttrade_reconciliation_started`
- `posttrade_reconciliation_completed`
- `posttrade_discrepancy_detected`
- `posttrade_escalation_triggered`

Required dimensions:
- `chainId`, `marketId`, `operation`
- `quoteId`, `quoteKey`, `simulationId`, `reconciliationId`, `txHash`
- `snapshotRef`, `engineVersion`, `feeScheduleVersion`, `policyVersion`
- `decision`, `verdict`, `discrepancyClass`, `reasonCodes`
- attempt counts and terminal retry cause

Audit retention:
- all terminal non-match verdicts: retain full artifacts for incident forensics
- all matches: retain compact summary + hashes sufficient for replay verification

## 10) Reducer pseudocode (normative behavior)

```text
pretrade_decide(input):
  if quote_or_input_mismatch(input): return REQUOTE_REQUIRED
  sim = run_simulation(input)
  if sim.status in TRANSIENT_ERROR:
    sim = retry_per_policy(sim)
  if sim.conflicting_results: return ESCALATE
  if sim.reverted_hard: return BLOCK_SUBMIT
  if sim.out < input.minOut: return BLOCK_SUBMIT
  if sim.requires_requote: return REQUOTE_REQUIRED
  if sim.status still transient: return RETRYABLE_SIMULATION_FAILURE
  return ALLOW_SUBMIT

reconcile(expected, actual):
  if actual.state_uncertain: return RETRY_OR_ESCALATE_PER_POLICY
  diff = compute_raw_deltas(expected, actual)
  class = classify_discrepancy(diff, expected, actual)
  return verdict_for(class, policy_version)
```

## 11) Acceptance mapping for WEBREDO-M4-07 (explicit)

Deliverable file: `docs/ops/futarchy-web-redo/meta4/simulation-reconciliation-spec.md`

- **A1 — simulation input/output contract**
  - Input contract: section 5.1
  - Output contract: section 5.2
  - Deterministic invariants + reducer behavior: sections 5.3, 5.4, and 10

- **A2 — post-trade compare + discrepancy policy**
  - Reconciliation input/output contracts: sections 6.1 and 6.2
  - Deterministic discrepancy taxonomy and handling: section 6.3
  - Canonical compare algorithm and normalization rules: section 6.4

- **A3 — retry/escalation behavior**
  - Pre-trade retry policy: section 7.1
  - Post-trade retry policy: section 7.2
  - Escalation triggers and required operator/user actions: section 8

## 12) Reviewer verification checklist

- Confirm section 5 defines both required simulation request and response fields.
- Confirm section 6 defines compare inputs/outputs and deterministic discrepancy classes.
- Confirm section 7 defines bounded retries with fixed schedules and exhaustion behavior.
- Confirm section 8 defines escalation triggers plus mandatory operational and user-facing outputs.
- Confirm section 11 maps all acceptance criteria to exact sections in this file.

## 13) Out of scope

- arbitrage/MEV mitigation strategy
- accounting netting across multiple trades
- customer support playbooks beyond required machine verdicts and incident packet data
