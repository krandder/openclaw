# WEBREDO-M2-18 — E2E Governance Scenario Suite Spec (Create -> Evaluate -> Resolve)

Date: 2026-02-26  
Task: T656  
Parent: T597 (META-2)

## Objective

Define the end-to-end scenario suite for Townhall governance lifecycle from proposal creation through evaluation and resolution, covering both happy-path and failure-path behavior with deterministic fixtures and explicit launch-gate criteria.

---

## 1) Scope

Lifecycle under test:

1. Proposal creation and draft persistence
2. Snapshot linking and verification
3. Voting window and tally progression
4. Oracle/evaluation pipeline progression (TWAP + execution)
5. Resolution publication and participant reconciliation
6. Dispute/retry/escalation branches

Surfaces under coverage:
- townhall create flow
- proposal detail lifecycle timeline
- bond/bid placement and reconciliation
- oracle/evaluation status panel
- positions/exposure panel

---

## 2) Deterministic fixture framework

## 2.1 Fixture sets

Fixture packs must be versioned (`fixtures/governance/vN`) and immutable.

Required packs:
- `baseline_happy_path`
- `snapshot_mismatch`
- `evaluation_delay`
- `execution_revert`
- `reconciliation_lag`
- `dispute_flow`
- `mobile_path`

## 2.2 Fixture components

Each pack includes:
- proposal payload and governance metadata
- snapshot API responses (valid/stale/mismatch variants)
- oracle/TWAP stage streams with timestamps
- tx lifecycle artifacts (`txHash`, `safeTxHash`, receipts, replacement/reorg variants)
- indexer/subgraph lag profiles
- expected canonical UI states at each checkpoint

## 2.3 Determinism controls

- fixed test clock
- fixed random seed
- fixed network response ordering
- no external live API dependency for blocking E2E suite

---

## 3) Scenario matrix (happy + failure)

## 3.1 Happy-path scenarios

### HP-01 Create -> verify -> vote -> evaluate -> resolve

Given:
- valid proposal inputs
- snapshot link verification passes
- vote window and tally complete
- oracle pipeline healthy
- execution succeeds and reconciliation catches up

Expected:
- lifecycle timeline reaches `closed_success`
- evidence panel complete for key transitions
- reconciliation ends in `reconcile_ok`

### HP-02 Create with market-linked proposal + bond bid path

Given:
- proposal links to market
- simulation passes with low risk
- bid submitted/confirmed/reconciled

Expected:
- risk panel shown before submit
- tx lifecycle transitions complete without mismatch
- positions panel reflects updated exposure and PnL

### HP-03 Safe wallet variant

Given:
- safe connector path
- safe pending execution before onchain confirm

Expected:
- `safe_pending_execution` state appears
- final onchain confirmation and reconciliation succeed

---

## 3.2 Failure-path scenarios

### FP-01 Proposal validation failure

Given invalid required fields
Expected:
- step-level validation errors displayed
- submit blocked
- draft remains recoverable

### FP-02 Snapshot link mismatch

Given snapshot content hash/title mismatch
Expected:
- verification state `verified_mismatch`
- escalation CTA visible
- dependent finalization actions guarded

### FP-03 Snapshot stale/unavailable

Given snapshot API timeout/staleness beyond threshold
Expected:
- `stale_critical` or `verification_failed`
- fallback uses last-known verification with degraded label
- retry scheduling visible

### FP-04 Evaluation pipeline degraded

Given TWAP coverage below critical threshold
Expected:
- oracle panel status `critical`
- escalation hints and incident link visible
- resolution stage blocked/guarded per policy

### FP-05 Submit confirmation timeout then resume

Given tx submitted but confirmation delayed
Expected:
- `pending_confirmation` state persisted
- resume tracking on reload
- eventual confirm transitions to reconcile states

### FP-06 Reconciliation mismatch

Given onchain confirmation but conflicting indexer values
Expected:
- `reconcile_mismatch` state
- mismatch evidence surfaced
- retry or operator escalation path available

### FP-07 Dispute lifecycle

Given contested resolution after initial outcome
Expected:
- timeline enters `contested`
- dispute sub-track events visible
- final state only after `dispute_resolved`

### FP-08 Rebind and retry chain

Given link rebind and execution retry events
Expected:
- append-only timeline with compensating events
- prior references preserved
- final state computed from latest valid branch

### FP-09 Mobile hardening critical path

Given small-screen profile
Expected:
- no blocked actions due to keyboard occlusion
- touch targets compliant
- create/vote critical actions complete within defined usability constraints

---

## 4) Expected outcomes contract

Each scenario must define:
- final lifecycle state
- required intermediate states
- required UI indicators/badges
- expected telemetry events sequence
- expected audit/evidence records
- allowed deviations (if any)

Outcome classification:
- `pass`: all required checkpoints met
- `soft-fail`: non-critical UI/latency miss but core integrity preserved
- `fail`: lifecycle integrity, safety guards, or critical UX expectations violated

---

## 5) Launch-gate pass/fail criteria

## 5.1 Blocking criteria (must pass)

All must be true:
- 100% pass for happy-path scenarios HP-01..HP-03
- 100% pass for critical failure scenarios FP-02, FP-04, FP-06, FP-07
- no scenario ends in unknown/unclassified lifecycle state
- no unaudited state transition in timeline/evidence flows

## 5.2 Quantitative reliability gates

Across repeated runs (e.g., 20 deterministic repeats per suite profile):
- critical-path flake rate: 0%
- non-critical flake rate: <=0.5%
- tx confirm+reconcile success in happy path: >=99%
- snapshot verification false-positive mismatch rate: <=1%

## 5.3 Performance/usability gates

- p95 create->submit path within agreed budget
- p95 vote/bid submit initiation within agreed budget
- mobile scenario FP-09 must pass keyboard/touch constraints and no horizontal-scroll violations on critical screens

## 5.4 Security/privacy gates

- no secret/PII leakage in telemetry fixtures
- no privileged data shown in non-privileged scenario variants

---

## 6) Execution matrix

Environment tiers:
- `ci-mock` (blocking): deterministic fixtures only
- `staging-canary` (blocking before prod): deterministic + controlled live dependencies
- `pre-release soak` (release gate): extended run for reliability/drift

Browser/device coverage minimum:
- desktop Chromium + Firefox
- mobile Safari/Chrome profiles (emulated + at least one real-device lane)

Wallet variants:
- EOA
- Safe
- WalletConnect path for sign/submit coverage

---

## 7) Failure triage and escalation policy

On scenario failure:
1. classify failure domain (`validation`, `snapshot`, `pipeline`, `tx`, `reconcile`, `ui-mobile`, `privacy`)
2. attach trace/evidence bundle
3. auto-open incident/task if blocking scenario failed
4. block promotion until blocking criteria restored

Re-run policy:
- one automatic rerun allowed for infrastructure-transient detection
- persistent failure after rerun is hard fail

---

## 8) Reporting outputs

Suite run must output:
- scenario-by-scenario pass/fail table
- checkpoint diff for failures
- telemetry event sequence validation summary
- timeline/evidence integrity validation summary
- launch-gate decision (`go`/`no-go`) with failed criteria list

---

## 9) Acceptance mapping

This spec satisfies T656 acceptance by defining:

- **Happy-path and failure-path scenario matrix**: explicit HP/FP cases across create->evaluate->resolve lifecycle.
- **Deterministic fixtures + expected outcomes**: versioned immutable fixture packs, deterministic controls, and required outcome contracts.
- **Launch-gate pass/fail criteria**: blocking scenario requirements, reliability/performance/privacy gates, and promotion-block policy.
