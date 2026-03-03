# WEBREDO-M2-18 — E2E Governance Scenario Suite Spec (Create -> Evaluate -> Resolve)

Date: 2026-03-03  
Task: T656  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define a deterministic, release-gating end-to-end suite for the Townhall governance lifecycle covering:

- proposal creation,
- evaluation/oracle progression,
- final resolution and reconciliation,
- and failure-mode handling across all lifecycle-critical branches.

This suite is the authoritative launch gate for lifecycle correctness in META-2.

---

## 1) Scope

In scope:

1. Create flow: draft -> validate -> publish
2. Verification flow: snapshot link + role/permission checks
3. Active evaluation: voting/tally, oracle pipeline, tx submission tracking
4. Resolution flow: outcome publication, evidence integrity, reconciliation
5. Failure and recovery flows: retry/rebind/dispute/degraded dependencies

Primary surfaces under assertion:

- Proposal creation wizard (`T640`)
- Draft/publish role flow (`T641`)
- Snapshot verification (`T642`)
- Proposal lifecycle detail timeline (`T644`)
- Evaluation/oracle status panel (`T646`, `T647`)
- Resolution outcomes + audit trail (`T648`)
- Positions/exposure + bond/bid traces (`T645`, `T649`)
- Admin controls retry/rebind (`T651`)

Out of scope:

- purely exploratory/manual ad-hoc QA,
- non-deterministic external dependency testing in CI blocking lane.

---

## 2) Deterministic fixture framework

Fixture root: `fixtures/governance/v1/`  
All fixture packs are immutable and versioned. Any behavior change requires `v2+`.

### 2.1 Required fixture packs

- `F-HAPPY-01` — baseline create -> evaluate -> resolve success path
- `F-HAPPY-02` — market-linked + bond/bid success path
- `F-HAPPY-03` — Safe wallet confirmation variant
- `F-FAIL-01` — create validation failures
- `F-FAIL-02` — snapshot mismatch and stale data branches
- `F-FAIL-03` — oracle/evaluation degradation and blocked resolution
- `F-FAIL-04` — tx confirmation timeout + resume
- `F-FAIL-05` — reconciliation mismatch
- `F-FAIL-06` — dispute lifecycle
- `F-FAIL-07` — retry/rebind chain

### 2.2 Fixture contents (per pack)

Each pack MUST include:

- proposal payload(s) + role metadata,
- deterministic snapshot responses (valid/mismatch/stale variants as needed),
- oracle stage stream (TWAP coverage, stage transitions, timestamps),
- tx artifacts (`txHash`, `safeTxHash`, receipt states, replacement/reorg markers),
- indexer lag/reconciliation snapshots,
- expected lifecycle checkpoints with canonical state labels,
- expected telemetry sequence for lifecycle events,
- expected audit/evidence entries.

Fixture integrity requirements:
- each pack must provide `fixtureManifest.json` with sha256 for every referenced artifact,
- suite runner must verify manifest hashes before scenario execution,
- any hash mismatch is immediate `FAIL_CLOSED` with `fixture_integrity_error`.

### 2.3 Determinism controls

Blocking E2E lane requires all of:

- fixed wall clock + monotonic test clock,
- fixed RNG seed,
- deterministic API response ordering,
- deterministic wallet identities/signatures,
- no live mutable dependency in `ci-mock` gate.

If any deterministic precondition fails, suite result is `FAIL_CLOSED`.

---

## 3) Scenario matrix (happy path + failure path)

### 3.1 Happy-path scenarios

- **HP-01 — Canonical lifecycle success**
  - Fixture: `F-HAPPY-01`
  - Flow: create -> publish -> verify snapshot -> evaluate -> resolve -> reconcile
  - Expected outcome:
    - terminal lifecycle state = `closed_success`
    - all mandatory intermediate states present in order
    - reconciliation = `reconcile_ok`

- **HP-02 — Market-linked proposal + bond/bid success**
  - Fixture: `F-HAPPY-02`
  - Flow: create linked proposal -> simulation -> bid submit -> evaluate -> resolve
  - Expected outcome:
    - risk/simulation checkpoint required before submit
    - bond/bid tx state monotonic (`intent -> pending -> confirmed`)
    - positions/exposure reflects final deltas exactly

- **HP-03 — Safe wallet variant success**
  - Fixture: `F-HAPPY-03`
  - Flow: create/publish -> Safe sign -> `safe_pending_execution` -> confirm -> resolve
  - Expected outcome:
    - Safe-specific intermediate state present
    - no duplicate execution side effects
    - final state `closed_success`

### 3.2 Failure-path scenarios

- **FP-01 — Create validation failure**
  - Fixture: `F-FAIL-01`
  - Expected outcome:
    - per-field errors surfaced
    - submit blocked
    - draft recoverable with no data loss

- **FP-02 — Snapshot mismatch / stale verification**
  - Fixture: `F-FAIL-02`
  - Expected outcome:
    - mismatch branch: `verified_mismatch` + escalation CTA
    - stale branch: `verification_failed` or `stale_critical`
    - finalization guarded while verification unresolved

- **FP-03 — Oracle/evaluation degraded (critical)**
  - Fixture: `F-FAIL-03`
  - Expected outcome:
    - panel state `critical`
    - blocking guard prevents invalid resolution
    - incident/escalation affordance visible

- **FP-04 — Tx confirmation timeout then resume**
  - Fixture: `F-FAIL-04`
  - Expected outcome:
    - persisted `pending_confirmation`
    - reload/session resume restores in-flight tracking
    - eventual deterministic terminal state

- **FP-05 — Reconciliation mismatch**
  - Fixture: `F-FAIL-05`
  - Expected outcome:
    - terminal branch `reconcile_mismatch`
    - mismatch evidence available and attributable
    - retry/escalation actions present

- **FP-06 — Dispute lifecycle**
  - Fixture: `F-FAIL-06`
  - Expected outcome:
    - state transition into `contested`
    - dispute sub-track events append-only and ordered
    - finalization only after `dispute_resolved`

- **FP-07 — Retry/rebind branch integrity**
  - Fixture: `F-FAIL-07`
  - Expected outcome:
    - timeline remains append-only through retries/rebinds
    - superseded branch references preserved
    - latest valid branch determines terminal state

---

## 4) Expected outcomes contract (deterministic assertions)

For each `scenarioId`, suite MUST declare and verify:

1. **Terminal state**
   - exact terminal lifecycle state label
2. **Required intermediate states**
   - ordered, no forbidden skips for that scenario class
3. **UI state contract**
   - required badges/warnings/guards visible when applicable
4. **Telemetry contract**
   - required event sequence + no forbidden events
5. **Evidence/audit contract**
   - mandatory timeline evidence records present and timestamp-ordered
6. **Data reconciliation contract**
   - view-model values match fixture truth (proposal status, bid outcomes, exposure deltas)

Classification:

- `PASS`: all required assertions satisfied
- `SOFT_FAIL`: non-critical presentation/perf miss; lifecycle integrity intact
- `FAIL`: lifecycle integrity, safety guard, audit integrity, or deterministic contract broken

Blocking gate ignores `SOFT_FAIL` only for explicitly non-blocking lanes. In blocking lanes, `SOFT_FAIL` is treated as fail until waived.

---

## 5) Launch-gate pass/fail criteria

### 5.1 Mandatory pass set (release-blocking)

Must pass at 100% in blocking lanes:

- HP-01, HP-02, HP-03
- FP-02, FP-03, FP-05, FP-06, FP-07

FP-01 and FP-04 are required in main/nightly gates and may be non-blocking only for narrow PR smoke lanes.

### 5.2 Deterministic reliability thresholds

Across repeated deterministic runs (`N=20` default in main gate):

- critical scenario flake rate: `0%`
- overall flake rate: `<= 0.5%`
- no scenario may oscillate between terminal states under identical seed/fixture

Any deterministic inconsistency is immediate `NO_GO`.

### 5.3 Integrity and safety thresholds

Launch is `NO_GO` if any of:

- unknown/unclassified lifecycle state emitted,
- unaudited transition in timeline,
- guardrail bypass permits blocked action,
- mismatch between displayed terminal state and canonical fixture truth,
- privileged/admin-only controls rendered in non-privileged context.

### 5.4 Performance envelope (non-functional gate)

In blocking pre-release lane:

- p95 create->publish path within agreed budget,
- p95 action submit start (vote/bid) within agreed budget,
- no critical flow broken by mobile keyboard occlusion/touch target regressions.

### 5.5 Gate decision output

Every suite run emits deterministic decision artifact:

- `gateDecision`: `GO` | `NO_GO`
- failed criteria IDs
- failing scenarios
- replay metadata (`fixtureVersion`, `seed`, `clockEpoch`, `walletProfile`)

No manual promotion is allowed when `gateDecision=NO_GO` unless explicit waiver record exists.

Waiver minimum contract:
- `waiverId`
- approver identity and role
- explicit scope (scenario IDs + expiry)
- compensating controls
- linked incident/ticket

Missing waiver fields => waiver invalid and gate remains `NO_GO`.

---

## 6) Execution lanes

- **Lane A: `ci-mock` (PR/main blocking)**
  - deterministic fixtures only
  - no external dependency calls

- **Lane B: `staging-canary` (pre-prod blocking)**
  - deterministic fixtures + controlled live adapters
  - confirms integration wiring without loosening assertions

- **Lane C: `soak` (nightly/release readiness)**
  - repeated deterministic runs for drift/flake detection

Minimum coverage matrix:

- Browsers: Chromium + Firefox
- Mobile profiles: Safari/Chrome emulation + at least one real-device lane
- Wallets: EOA + Safe (+ WalletConnect path when enabled)

---

## 7) Failure triage protocol

On failure:

1. classify domain: `create`, `verify`, `oracle`, `tx`, `reconcile`, `dispute`, `ui-mobile`, `authz`, `perf`
2. attach traces/screenshots/timeline diff + replay metadata
3. open/attach blocking incident for any release-gate failure
4. allow at most one rerun for infra-transient classification
5. if rerun disagrees under same deterministic inputs, classify as flake and fail gate

---

## 8) Acceptance mapping (T656)

This spec satisfies T656 acceptance by defining:

- **Happy-path and failure-path scenario matrix**: explicit HP/FP suite with create->evaluate->resolve lifecycle and failure-mode branches.
- **Deterministic fixtures + expected outcomes**: immutable fixture packs, deterministic controls, and per-scenario outcome contracts.
- **Launch-gate pass/fail criteria**: mandatory pass set, quantitative reliability thresholds, integrity fail-closed rules, and explicit GO/NO_GO decision artifact.
