# WEBREDO-M1-13 — Shared Test Harness Strategy

Status: execution
Task: T633
Parent: T596 (META-1)

## Purpose

Define one shared test harness used by all futarchy-web-redo apps/packages so quality gates are reusable and consistent across:
- unit tests
- component tests
- contract-integration tests (with deterministic boundary mocks)

This strategy standardizes how teams write tests, build fixtures, and enforce CI quality without per-package drift.

Scope guardrail for T633:
- This document defines harness architecture/policy only.
- It does not redefine app architecture, ADR ownership, or unrelated META-0 module boundaries.

## 1) Shared harness architecture

Create a single workspace package:
- `packages/test-harness`

Expose stable modules:
- `@fw/test-harness/core`
- `@fw/test-harness/component`
- `@fw/test-harness/contract`
- `@fw/test-harness/fixtures`
- `@fw/test-harness/mocks`

### 1.1 Module responsibilities

`core`
- deterministic runtime bootstrap (`TZ=UTC`, fake clock, seeded RNG)
- global setup/teardown
- custom matchers + assertion helpers
- default network policy (`deny` in CI)

`component`
- shared render wrapper (theme, router, query client, feature flags, i18n)
- async and timer helpers
- accessibility assertion helpers

`contract`
- frozen-block scenario runner
- tx transcript replay helpers
- transition assertion utilities (intermediate + final state)

`fixtures`
- canonical fixture registry + schema validation
- fixture identity/checksum/version management
- deprecation/expiry metadata handling

`mocks`
- deterministic boundary mocks for RPC, wallet, indexer/checkpoint/subgraph, and external adapters
- deterministic fault presets (timeouts, stale reads, partial outage, reorg)

### 1.2 Consumer API contract

All packages import from shared entrypoints only (no package-local duplicates for common harness behavior):
- `createDeterministicContext(options?)`
- `renderWithProviders(ui, options?)`
- `loadFixture(fixtureRef)` where fixtureRef format is `fixture_id@version`
- `runContractScenario(scenario, options?)`
- `assertStateTransitions(actual, expected)`
- `withNetworkPolicy('deny' | 'allowlist')`

## 2) Test pyramid allocation by package type

Each package must declare `testProfile` in package metadata:
- `app`
- `ui`
- `domain`

### 2.1 Target distribution

`app` packages (Townhall/FAO/Markets/frontends)
- unit: 55%
- component: 35%
- contract-integration: 10%

`ui` packages (design system/shared components)
- unit: 65%
- component: 30%
- contract-integration: 5%

`domain` packages (contract clients, tx engine, wallet, data adapters)
- unit: 70%
- component: 10%
- contract-integration: 20%

### 2.2 Enforcement rules

- Missing or invalid `testProfile` fails CI.
- If any required layer has zero tests, fail CI.
- Allocation drift is measured from executed test counts per layer in the PR pipeline (not file counts).
- Drift greater than ±10 percentage points from profile target fails CI unless an active waiver exists.
- Waiver must include: `issue`, `owner`, `expiresAt`.

### 2.3 Layer floor by package type (minimum test count)

Per touched package in CI, enforce minimum executed tests:

- `app`: unit >= 25, component >= 12, contract-integration >= 4
- `ui`: unit >= 20, component >= 10, contract-integration >= 2
- `domain`: unit >= 30, component >= 4, contract-integration >= 8

Rationale: preserves reusable quality gates for small refactors while preventing “single smoke test” compliance.

### 2.4 Profile assignment policy (deterministic classification)

To prevent profile drift and gaming, profile assignment is rule-based:

- `app`: any package shipping route containers, page-level compositions, or user-facing workflow orchestration.
- `ui`: packages whose public surface is reusable visual components/tokens only, with no contract IO.
- `domain`: packages responsible for contract clients, tx orchestration, wallet coordination, indexing adapters, or domain transforms.

If a package matches multiple categories, choose the highest-risk profile in this order:
`domain` > `app` > `ui`.

Profile changes require a reviewer note in the PR describing why the old profile no longer applies.

## 3) Deterministic fixture approach

### 3.1 Fixture structure

Store fixtures under:
- `packages/test-harness/fixtures/<domain>/<resource>/<fixture_id>/<version>/`

Each fixture must provide metadata:
- `fixture_id`
- `version`
- `source` (`captured`, `generated`, `sanitized-capture`)
- `chain_id` (if applicable)
- `anchor_block` and/or `anchor_timestamp_utc`
- `checksum`
- `owner`
- optional deprecation fields: `replacement`, `sunset_at`

### 3.2 Deterministic execution defaults

- timezone fixed to UTC
- fake clock baseline: `2026-01-01T00:00:00Z`
- default RNG seed: `1337`
- stable sort/serialization helpers enabled by default

Deterministic lanes fail immediately on:
- live network access
- unseeded randomness
- real timers/sleeps in deterministic suites

Deterministic replay requirement:
- each contract-integration scenario in required lanes must replay 3x with byte-identical normalized outputs (events + terminal assertions).

### 3.3 Contract-integration mock model

Contract-integration tests use frozen snapshots + sanitized transcripts.

Mock only external boundaries:
- RPC transport/provider
- wallet/provider signing transport
- indexer/subgraph/checkpoint clients
- external data adapters

Keep internal orchestration real:
- transaction state machine
- domain state transitions
- recovery/retry logic

Required baseline scenarios per domain package:
- chain mismatch
- insufficient allowance
- slippage breach
- stale indexer view
- partial RPC outage with retry recovery
- finalized/closed market handling

### 3.4 Fixture lifecycle policy

- Behavior changes require fixture version bump.
- Tests must pin explicit fixture version (`fixture_id@version`), no floating aliases.
- Fixture updates in PRs must include generation command/tool version.
- Expired deprecations fail CI.

### 3.5 Fixture reproducibility contract

Each fixture PR must include a machine-readable manifest (`fixture.manifest.json`) with:

- `generator_name`
- `generator_version`
- `generator_args`
- `input_refs` (block numbers, tx hashes, or source snapshots)
- `sanitization_steps`
- `expected_checksum`

CI re-runs fixture generation in verification mode and compares checksum + normalized payload. Any mismatch fails determinism gate.

## 4) CI gate thresholds and anti-flake policy

### 4.1 Required CI gates (blocking)

For each touched package:
- lint + typecheck
- profile-mapped test suites (unit/component/contract)
- coverage threshold checks (changed files + package aggregate)
- determinism checks
- anti-flake policy checks

Standard gate IDs (reused across all apps/packages):
- `test.profile.valid`
- `test.pyramid.allocation`
- `test.layer.minimums`
- `test.coverage.thresholds`
- `test.determinism.strict`
- `test.flake.policy`

Rule: branch protections and promotion gates key off gate IDs, not CI job names, so wrappers can vary implementation without changing policy.

### 4.2 Coverage thresholds

Global minimum:
- line coverage >= 80%
- branch coverage >= 70%

Critical domain packages (`contracts`, `tx-engine`, `wallet`, `data`):
- line coverage >= 90%
- branch coverage >= 85%

Product app packages:
- line coverage >= 80%
- branch coverage >= 75%

Exceptions require reviewer-approved waiver with issue + expiry.

### 4.3 Runtime budgets

- total PR pipeline target: <= 12 minutes
- contract-integration lane target: <= 4 minutes
- >20% week-over-week regression in suite runtime must open follow-up deflake/perf task

### 4.4 Anti-flake policy

- Required lanes cannot use blind retries to convert fail->pass.
- Exactly one diagnostic rerun is allowed for failure classification only; initial failure is still recorded.
- Quarantine entries must include `test_id`, `issue`, `owner`, `expiresAt`, `mitigation_plan`.
- Quarantine max age: 14 days. Expired quarantine fails CI.

Flake-rate bands by touched package (rolling 14-day window):
- metric: `flake_rate = flaky_failures / total_test_executions`
- <2%: monitor
- 2–5%: owner + issue required
- >5%: fail unless valid quarantine exists

Disallowed patterns:
- hard sleeps instead of controlled timers
- shared mutable global state between tests
- order-dependent assertions without deterministic ordering
- live network in deterministic suites

### 4.5 Machine-readable quality artifact

Every CI run must emit an artifact containing:
- package name + `testProfile`
- per-layer test counts and allocation drift
- coverage values + threshold decision
- determinism check results
- flake band + quarantine counts
- gate-by-gate pass/fail reasons

Missing or malformed artifact fails CI.

## 5) Rollout plan

1. Scaffold `packages/test-harness` with the five modules.
2. Migrate one representative package from each profile (`app`, `ui`, `domain`).
3. Run allocation, determinism, and flake gates in warning mode for one sprint.
4. Promote gates to blocking mode once baseline stabilizes.
5. Run weekly fixture health + flake trend triage from emitted artifacts.

## 6) Acceptance mapping

- Test pyramid allocation by package type: Section 2
- Deterministic fixture approach: Section 3
- CI gate thresholds and anti-flake policy: Section 4
