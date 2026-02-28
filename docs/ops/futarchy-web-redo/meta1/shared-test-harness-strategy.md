# WEBREDO-M1-13 — Shared Test Harness Strategy

Date: 2026-02-26  
Task: T633  
Parent: T596 (META-1)

## Objective

Define a reusable shared test harness architecture spanning unit, component, and contract-integration mock testing across apps/packages, with deterministic fixtures and CI anti-flake gates.

---

## 1) Harness architecture

Target package: `packages/test-harness`

Modules:

- `src/unit/`
  - shared test utils, factories, schema validators
- `src/component/`
  - UI render wrappers (providers, router, wallet/session mocks)
- `src/contract-mocks/`
  - viem/wagmi mock clients, tx lifecycle simulators, Safe flow simulators
- `src/data-fixtures/`
  - canonical fixture bundles (markets, proposals, treasury, tx timelines)
- `src/network/`
  - source adapter mocks (subgraph/checkpoint/supabase)
- `src/time/`
  - deterministic clock controls and scheduled-event simulation
- `src/assertions/`
  - standardized assertions for funnel transitions, staleness states, error taxonomies
- `src/flake-control/`
  - retry policy wrappers, quarantine tags, statistical flake detection helpers

Consumers:
- app test suites (`landing`, `townhall`, `markets`, `fao`)
- shared packages (`wallet-connector`, `contract-client`, `data-access`, `chart-kit`, `runtime-config`, `feature-flags`, `telemetry`)

---

## 2) Test pyramid allocation by package type

## 2.1 Shared packages (core infra)

Examples: `wallet-connector`, `contract-client`, `data-access`, `runtime-config`, `feature-flags`, `telemetry`.

Allocation target:
- Unit: **75%**
- Integration (mocked dependencies): **20%**
- End-to-end style tests: **5%**

Rationale:
- maximize deterministic, fast feedback for logic-heavy packages.

## 2.2 UI component/design packages

Examples: `ui-primitives`, `ui-composites`, `chart-kit`, formatting.

Allocation target:
- Unit: **45%**
- Component/integration: **45%**
- Visual/e2e: **10%**

Rationale:
- behavior + accessibility and rendering correctness are primary risks.

## 2.3 App surfaces

Examples: `markets`, `townhall`, `fao`, `landing`.

Allocation target:
- Unit: **35%**
- Component/integration: **45%**
- E2E/journey tests: **20%**

Rationale:
- app wiring risk requires meaningful route/journey coverage, while keeping E2E constrained to critical paths.

---

## 3) Deterministic fixture strategy

## 3.1 Fixture principles

- fixture sets are versioned and immutable (`fixtures/v{n}`)
- all fixtures include explicit `chainId`, timestamps, and source metadata
- no hidden random data generation in CI tests

## 3.2 Fixture classes

- `contracts/`
  - read/write call responses, revert cases, tx receipts, Safe execution sequences
- `data/`
  - subgraph/checkpoint/supabase payload variants + canonical mapped output snapshots
- `ui/`
  - component state matrices (loading/error/stale/degraded/success)
- `telemetry/`
  - canonical event payloads and trace sequences
- `feature-flags/`
  - rollout rule fixtures and expected evaluation outputs

## 3.3 Time determinism

- test clock fixed by default (`2026-01-01T00:00:00Z` equivalent)
- all timeout/retry tests use simulated timers
- no wall-clock waits in unit/component tests

## 3.4 Seed and ordering policy

- stable pseudo-random seed where randomization is explicitly required
- deterministic sort order assertions for lists and event streams

---

## 4) Contract-integration mock strategy

Goals:
- validate orchestration logic without requiring live chain for most CI runs.

Capabilities:
- mock wallet types: EOA + Safe
- approval/submit/confirm/reconcile stage simulation
- tx replacement/reorg simulation paths
- revert/error code simulation taxonomy
- gas estimation and nonce conflict simulations

Layer split:
- mock integration suite (default CI lane)
- fork/integration suite (scheduled + pre-release gate)

---

## 5) CI gate thresholds

## 5.1 Required lanes

1. `lint + typecheck` (blocking)
2. `unit` (blocking)
3. `component/integration-mock` (blocking)
4. `contract-mock-integration` (blocking)
5. `smoke-e2e critical journeys` (blocking on main/prod branches)
6. `full e2e + fork tests` (nightly + release candidate gate)

## 5.2 Minimum thresholds (default)

- unit coverage (line):
  - shared packages: >= 85%
  - apps: >= 75%
- branch coverage:
  - shared packages: >= 75%
  - apps: >= 65%
- critical-path tests (wallet connect + tx funnel + reconciliation): 100% pass required

## 5.3 Merge gate policy

- any blocking lane failure prevents merge
- flaky test retry may run once automatically but does not convert persistent flakes into pass

---

## 6) Anti-flake policy

## 6.1 Flake definition

A test is flaky if it fails non-deterministically without code/input/environment change.

## 6.2 Controls

- deterministic clocks/seeds mandatory
- network calls banned in unit/component lanes unless explicitly mocked
- strict timeout budgets with fake timers
- isolate shared mutable state between tests

## 6.3 Quarantine workflow

- flaky test can be temporarily quarantined only with:
  - linked incident/ticket
  - owner
  - expiry date (max 7 days default)
- quarantine tests run in separate non-blocking lane with daily alerting
- repeated flake offenders escalate to priority bug tasks

## 6.4 Flake budget

- target flake rate: <0.5% of test runs
- if exceeded over rolling window, release gates require remediation before progression

---

## 7) Reusable quality gates by domain

## Wallet + tx domain gate

Must pass:
- wallet state machine tests
- chain mismatch correction tests
- tx funnel stage transition tests
- Safe-specific delayed execution tests

## Data-access gate

Must pass:
- mapper contract fixtures
- fallback precedence tests
- staleness/degraded signal tests

## UI/design gate

Must pass:
- accessibility checks (axe + keyboard)
- visual regression snapshots for key components
- chart anti-jitter/axis stability fixtures

## Runtime/config gate

Must pass:
- required env hard-fail tests
- secret boundary/redaction tests
- feature-flag default-safe behavior tests

---

## 8) Developer workflow

- local fast command: unit + targeted component suite
- pre-push command: full package suite touched by diff
- PR pipeline: affected projects matrix + required blocking lanes
- nightly: exhaustive suites (cross-browser e2e, fork integration, long-run flake detection)

---

## 9) Reporting and observability for tests

Track per lane:
- pass/fail rate
- median runtime
- retry count
- quarantine count
- flake incidence by test file and owner

Dashboard outputs:
- release readiness score
- top unstable tests list
- coverage trend by package/surface

---

## 10) Adoption phases

Phase 1:
- establish shared harness package + deterministic fixture conventions
- migrate one shared package and one app as canary

Phase 2:
- migrate all META-1 shared packages
- enforce fixture/time determinism standards in CI

Phase 3:
- migrate app-level suites and enable full domain quality gates
- enforce anti-flake quarantine policy and budgets

---

## 11) Acceptance mapping

This strategy satisfies T633 acceptance by defining:

- **Test pyramid allocation by package type**: explicit unit/component/integration/e2e percentages per category.
- **Deterministic fixture approach**: versioned immutable fixtures, fixed time/seed controls, no hidden nondeterminism.
- **CI gate thresholds + anti-flake policy**: required lanes, coverage thresholds, merge blocking rules, quarantine/flake budgets.
