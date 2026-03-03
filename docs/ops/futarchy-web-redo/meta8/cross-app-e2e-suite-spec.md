# WEBREDO-M8-01 — Cross-app E2E suite spec (wallet + data + tx)

Date: 2026-03-03  
Task: T723  
Parent: T603 (META-8)  
Status: Execution-ready

## Objective

Define a deterministic cross-app end-to-end suite covering wallet connection, data consistency, and transaction flows across Townhall, FAO, and Markets for regression detection and release gating.

---

## 1) Scope

In scope:
- scenario matrix spanning Townhall/FAO/Markets,
- deterministic fixtures and pass/fail gates,
- flaky-test mitigation strategy and execution policy.

Out of scope:
- non-deterministic exploratory QA sessions,
- performance benchmarking beyond E2E stability thresholds.

---

## 2) Scenario matrix across apps (required)

### 2.1 Cross-app journey classes

Minimum journey classes:
- wallet bootstrap and account/network sync across all apps,
- data continuity across app boundaries (entity state, balances, proposal/market metadata),
- transaction initiation in one app with verification/reflection in others,
- reconnect/reload/session-resume behavior,
- error-path and degraded-provider behaviors.

### 2.2 Matrix axes

Scenario matrix must cover combinations of:
- app origin: Townhall / FAO / Markets,
- wallet state: disconnected / connected / reconnecting,
- network state: expected chain / wrong chain / chain switched mid-flow,
- data freshness: current / stale / recovering,
- transaction type: read-only estimate / approval / execution / post-tx reconciliation.

### 2.3 Required canonical scenarios

Required baseline scenarios include:
1. Connect wallet in Townhall -> navigate to FAO -> navigate to Markets with identity and network preserved.
2. Create/act on proposal-related flow -> verify mirrored data state in all apps.
3. Execute transaction from Markets -> verify receipt/status reflected in Townhall and FAO views.
4. Wrong-network injection -> guided recovery -> deterministic final pass state.
5. Wallet disconnect during tx confirmation -> safe abort/retry behavior with no phantom success.

### 2.4 Cross-app invariants

Invariants to assert in every applicable scenario:
- account address consistency across app shells,
- network/chain indicator consistency,
- canonical entity IDs map to same underlying data across apps,
- transaction status progression monotonicity (`pending -> confirmed|failed`),
- no duplicate side effects from navigation/retry.

### 2.5 Matrix traceability

Each matrix row must map to:
- `scenarioId`,
- fixture set id,
- required assertions/invariants,
- owner and gate tier (PR/main/nightly).

---

## 3) Deterministic fixtures and pass/fail gates (required)

### 3.1 Fixture determinism policy

Fixtures must lock:
- chain/network context,
- wallet test identities,
- deterministic proposal/market datasets,
- transaction simulation responses and timestamps,
- seeded randomness and stable clock.

No live mutable dependencies in deterministic gate mode.

### 3.2 Fixture layers

Fixture layers:
- **wallet fixtures** (accounts, signatures, reconnect behavior),
- **data fixtures** (proposal/market state snapshots),
- **tx fixtures** (predefined successful/failing tx outcomes),
- **infra fixtures** (service health states for controlled degradation tests).

### 3.3 Pass criteria

A scenario passes only when:
- all step assertions pass in declared order,
- all cross-app invariants hold,
- expected tx status/result matches fixture truth,
- no unexpected console/runtime error class beyond allowlist,
- artifacts (logs/screenshots/traces) generated successfully.

### 3.4 Fail criteria

Fail on any of:
- invariant breach between apps,
- fixture mismatch or missing fixture dependency,
- nondeterministic output across reruns of same seed,
- unexpected side effects (duplicate tx/action),
- required artifact missing.

### 3.5 Gate tiers

Recommended gating:
- PR gate: critical smoke matrix subset,
- main gate: full required scenario matrix,
- nightly gate: extended reliability + degradation matrix.

Promotion between gate tiers requires stable historical pass rate threshold.

---

## 4) Flaky-test mitigation strategy (required)

### 4.1 Flake definition

A flake is any scenario where repeated runs under identical fixture/seed/environment produce inconsistent outcomes.

### 4.2 Detection and quarantine policy

Policy:
- auto-tag suspected flakes with deterministic rerun evidence,
- quarantine only with explicit issue/ticket and owner,
- quarantined tests cannot silently disappear from quality reporting.

Fail-closed gate rule:
- required cross-app scenarios marked flaky remain gate-blocking until explicitly downgraded by approved policy exception with expiry; quarantine alone does not convert them to pass.

### 4.3 Retry policy

Retry policy must be bounded and diagnostic:
- at most N reruns for classification (not for silent pass),
- if initial fail + rerun pass => mark flaky and fail gate for required scenarios,
- collect run-to-run diff artifacts for root-cause analysis.

### 4.4 Stabilization controls

Required controls:
- explicit wait-on-state predicates (not arbitrary sleeps),
- deterministic selectors and routing anchors,
- fixture-level clock/network stabilization,
- isolation of shared state between tests.

### 4.5 Exit criteria for de-flaking

A quarantined scenario exits flaky state only after:
- root cause fixed,
- M consecutive deterministic passes on target gate tier,
- reviewer approval and quarantine removal record.

---

## 5) Observability and artifacts

Each run must produce:
- scenario-level timeline logs,
- cross-app assertion report,
- tx lifecycle trace (intent -> submit -> final state),
- screenshots/video on failure,
- seed/fixture/environment metadata for replay.

Artifacts must be retained according to gate-tier retention policy.

---

## 6) QA checklist

Must verify:
- matrix coverage includes wallet+data+tx journeys across Townhall/FAO/Markets,
- deterministic fixtures produce replayable outcomes,
- pass/fail gates are explicit and fail-closed for required scenarios,
- flaky-test handling is measurable, auditable, and non-silent.

---

## 7) Acceptance mapping

This spec satisfies T723 acceptance by defining:

- **Scenario matrix across apps**: cross-app journey classes, required canonical scenarios, matrix axes, invariants, and traceability.
- **Deterministic fixtures and pass/fail gates**: fixture determinism policy, layered fixtures, explicit pass/fail criteria, and gate tiers.
- **Flaky-test mitigation strategy**: flake definition, quarantine/retry policy, stabilization controls, and deterministic exit criteria.
