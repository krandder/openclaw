# WEBREDO-M1-13 — Shared Test Harness Strategy

Date: 2026-03-01  
Task: T633  
Parent: T596 (META-1)

## Objective

Define one shared test harness architecture for all futarchy-web-redo apps/packages, with reusable quality gates across:

- unit tests
- component tests
- contract-integration tests using deterministic mocks/fixtures

This document is intentionally focused on those three layers (the META-1 scope).

---

## 1) Shared harness architecture

Target package: `packages/test-harness`

Proposed modules:

- `src/runtime/`
  - global test bootstrap (UTC timezone, locale, fake clock, seeded RNG)
  - custom matchers + assertion helpers
- `src/fixtures/`
  - canonical fixture loader, schema validators, fixture metadata/hash checks
- `src/mocks/network/`
  - RPC/subgraph/checkpoint/supabase adapters
  - deterministic failure profiles (timeout, stale data, partial outage)
- `src/mocks/wallet/`
  - EOA + Safe wallet behavior simulators
  - chain mismatch, approval required, nonce conflict scenarios
- `src/component/`
  - shared render wrappers (router/query/theme/session providers)
  - a11y helpers and interaction utilities
- `src/contract-integration/`
  - tx lifecycle simulator (simulate -> approve -> submit -> confirm -> reconcile)
  - transcript assertions for stage transitions and error mapping
- `src/policy/`
  - anti-flake guards (no real network, no unseeded randomness, no wall-clock sleeps)

Consumer rule:
- App/package tests must import from `packages/test-harness`.
- Local ad hoc test utilities are only allowed when upstreamed to harness in the same PR.

---

## 2) Test pyramid allocation by package type

All package types use the same 3-layer pyramid shape: **unit > component > contract-integration mocks**.

## 2.1 Product apps (`apps/markets`, `apps/townhall`, `apps/fao`, `apps/landing`)

Target mix:
- Unit: **55%**
- Component: **35%**
- Contract-integration mocks: **10%**

Why:
- most app behavior should stay fast and deterministic,
- with focused contract-mock coverage for user-critical tx paths.

## 2.2 Shared UI packages (`packages/ui-*`, chart/formatting/design system)

Target mix:
- Unit: **65%**
- Component: **30%**
- Contract-integration mocks: **5%**

Why:
- UI packages are primarily logic + rendering contracts;
- they should rarely need deep contract-flow simulation.

## 2.3 Domain/transaction/data packages (`packages/contract-client`, `data-access`, `wallet-connector`, `tx-*`)

Target mix:
- Unit: **70%**
- Component: **10%**
- Contract-integration mocks: **20%**

Why:
- these packages carry orchestration risk (allowance, signing, submission, reconciliation),
- so contract-mock depth is higher than for pure UI.

## 2.4 Enforcement tolerance

CI policy for allocation drift:
- each required layer must be present for the package profile
- profile ratios may drift by at most **+/-10 percentage points**
- larger deviations require explicit rationale in PR + reviewer sign-off

---

## 3) Deterministic fixture strategy

## 3.1 Canonical fixture sets

Fixture location pattern:
- `packages/test-harness/fixtures/<domain>/v{n}/...`

Rules:
- fixture sets are versioned and immutable once referenced by main branch
- each fixture includes:
  - `fixtureId`
  - `domain`
  - `source` (`captured-chain`, `captured-indexer`, `synthetic`)
  - `chainId`
  - `blockNumber` (or explicit non-chain timestamp anchor)
  - `capturedAt`
  - content hash

## 3.2 Determinism controls (mandatory)

- timezone forced to UTC in all suites
- default frozen time anchor set in harness runtime
- global RNG seed (`1337`) unless test overrides with explicit seed
- real outbound network disabled in unit/component/contract-mock lanes
- stable serialization and key ordering for snapshots/transcripts

## 3.3 Contract-integration mock fixture packs

Required baseline packs:
- happy-path approval + submit + confirm
- insufficient allowance
- chain mismatch
- stale indexer/subgraph state
- partial RPC outage with retry success
- nonce replacement / tx repricing
- finalized/closed market state transitions

Assertion policy:
- assert tx stage transitions and normalized error categories,
- not only final rendered text.

## 3.4 Fixture lifecycle governance

Any fixture add/change must include:
- why this fixture exists
- target package profile + target test layer
- regeneration script/command
- changelog line in fixture changelog

---

## 4) CI quality gates and thresholds

## 4.1 Required blocking lanes for PRs

1. lint + typecheck
2. unit suite (affected packages)
3. component suite (affected packages)
4. contract-integration mock suite (affected packages)
5. coverage gate (changed files + package aggregate)
6. anti-flake gate

## 4.2 Coverage thresholds (minimum)

Default profile floors:
- lines >= **80%**
- branches >= **70%**

Domain/transaction packages (`contract-client`, `wallet-connector`, `tx-*`, `data-access`):
- lines >= **90%**
- branches >= **85%**

Application packages:
- lines >= **80%**
- branches >= **75%**

Exception policy:
- temporary threshold reduction requires reviewer sign-off + expiry issue
- no indefinite waivers

## 4.3 Runtime budgets

- required PR lanes target <= **12 minutes** total
- contract-integration mock lane target <= **4 minutes**
- >20% week-over-week runtime regression auto-creates follow-up optimization task

---

## 5) Anti-flake policy

Flaky tests are treated as reliability defects.

Rules:
- no blind retry in blocking lanes
- retries allowed only in a separate diagnostic lane
- quarantine allowed only with:
  - linked issue
  - explicit owner
  - expiry date (max 14 days)
- expired quarantine automatically fails CI until resolved or re-approved

Detection:
- track test stability history per file/test name
- tests with intermittent failure rate >= **2%** are flagged
- weekly deflake triage required while flagged

Common causes banned by policy:
- wall-clock sleeps in tests
- shared mutable global state across tests
- network calls outside harness mocks
- order-dependent assertions without stable sort

---

## 6) Rollout plan (META-1)

1. Bootstrap `packages/test-harness` with runtime + fixture + mock modules.
2. Migrate one canary package per profile (app, UI, domain).
3. Enable ratio/coverage/anti-flake checks in warning mode for one sprint.
4. Flip gates to blocking after baseline is green.
5. Track fixture churn + flake rate in weekly quality review.

---

## 7) Acceptance mapping for T633

This strategy delivers:

- **Test pyramid allocation by package type**: explicit unit/component/contract-integration mock targets by profile.
- **Deterministic fixture approach**: versioned canonical fixtures + strict clock/seed/network determinism.
- **CI gate thresholds + anti-flake policy**: blocking lanes, coverage/runtime thresholds, quarantine/deflake governance.
