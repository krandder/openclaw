# WEBREDO-M1-08 — Shared Data-Access Layer Adapters Plan

Date: 2026-02-26  
Task: T628  
Parent: T596 (META-1)

## Objective

Define a shared data-access layer that normalizes Subgraph, Checkpoint, and Supabase data into canonical domain models with deterministic fallback behavior, freshness/staleness signaling, and testable adapters.

---

## 1) Package boundary

Target package: `packages/data-access`

Modules:

- `src/models/`
  - canonical domain models and versioned schemas
- `src/mappers/`
  - source-specific mapper contracts (subgraph/checkpoint/supabase -> canonical)
- `src/adapters/`
  - source clients (`subgraphAdapter`, `checkpointAdapter`, `supabaseAdapter`)
- `src/orchestrator/`
  - fallback precedence, merge policy, freshness policy
- `src/cache/`
  - cache keys, TTL policy, stale-while-revalidate behavior
- `src/errors/`
  - normalized data-layer error taxonomy
- `src/testing/`
  - fixture loaders, contract tests, chaos/fault-injection harness

Rule:
- app code cannot parse raw provider payloads directly; it must consume canonical models returned by `data-access`.

---

## 2) Canonical domain models (source-normalized)

All models include:
- `modelVersion`
- `sourceMeta` (`source`, `sourceBlock`, `sourceTimestamp`, `fetchedAt`, `freshnessMs`)
- `chainId`
- canonical ids in lowercased checksum-safe format where applicable

## 2.1 Market model

Fields (representative):
- `marketId`
- `proposalId`
- `organizationId`
- `status` (`open|finalized|resolved|void`)
- `outcomes[]` (YES/NO or generalized)
- `liquidity`
- `volume24h`
- `prices` (spot/twap where available)
- `closeTimestamp`
- `resolution` (`status`, `outcome`, `resolvedAt`)

## 2.2 Proposal model

- `proposalId`
- `displayNameQuestion`, `displayNameEvent`
- `description`, `metadataUri`
- `owner/editor`
- lifecycle timestamps
- linked market ids

## 2.3 Trade/position model

Trade:
- `tradeId`
- `txHash`
- `account`
- `side`, `amountIn`, `amountOut`, `price`
- `timestamp`, `blockNumber`

Position:
- `account`
- `marketId`
- `yesBalance`, `noBalance`, `collateral`
- `costBasis` (if derivable)
- `asOf`

## 2.4 Treasury/FAO model

- `tokenSupply`
- `treasuryBalances[]`
- `saleState`
- participant aggregates
- `asOf`

## 2.5 Health/freshness model

- `providerHealth` per source
- `maxDataLagMs`
- `staleFlags[]`
- `degradedMode` boolean

---

## 3) Mapper contracts

Each source adapter must implement typed mapper contracts:

- `mapMarket(raw) -> CanonicalMarket`
- `mapProposal(raw) -> CanonicalProposal`
- `mapTrade(raw) -> CanonicalTrade`
- `mapPosition(raw) -> CanonicalPosition`

Mapper guarantees:
- deterministic field defaults
- units normalized (wei -> decimal string or bigint policy)
- timestamp normalization to epoch ms UTC
- enum normalization to canonical status set

Contract checks:
- strict runtime validation (zod/io-ts equivalent)
- reject or quarantine malformed payloads with source-aware error code

---

## 4) Fallback precedence and merge policy

Default read precedence (by use case):

## 4.1 Markets/trades (high-frequency)
1. Checkpoint (if healthy and within freshness SLA)
2. Subgraph
3. Supabase cache/snapshot (if present)
4. direct chain-read fallback (where minimal shape possible)

## 4.2 Governance/proposal metadata
1. Subgraph/registry index source
2. Supabase metadata mirror
3. direct contract reads for critical fields

## 4.3 FAO treasury/holdings
1. Subgraph/Checkpoint (if available)
2. direct chain reads
3. Supabase historical snapshot (read-only fallback)

Merge policy:
- prefer freshest source by `sourceTimestamp/sourceBlock`
- never merge conflicting critical fields silently (`status`, `resolution`, `outcome`)
- conflicting critical fields trigger `consistency_warning` and surface degraded state

---

## 5) Staleness and degraded-mode signaling

Each response returns freshness envelope:
- `freshnessState`: `fresh|stale|degraded|unknown`
- `dataLagMs`
- `staleReasons[]` (e.g., `source_timeout`, `head_lag`, `inconsistent_sources`)
- `primarySource`, `fallbackUsed`

SLA defaults:
- market spot/price data stale if > 20s
- trade feed stale if > 60s
- proposal metadata stale if > 10m
- treasury summary stale if > 5m

UI contract:
- stale state must be renderable without app-specific parser logic
- degraded mode includes user-safe message key and telemetry code

---

## 6) Error taxonomy (data layer)

- `SOURCE_TIMEOUT`
- `SOURCE_UNAVAILABLE`
- `SCHEMA_MISMATCH`
- `MAPPER_VALIDATION_FAILED`
- `HEAD_LAG_EXCEEDED`
- `INCONSISTENT_CRITICAL_FIELDS`
- `NO_FRESH_SOURCE`
- `RATE_LIMITED`

Error envelope includes:
- `source`
- `operation`
- `chainId`
- `recoverable` boolean
- retry hint (`retryable`, `cooldownMs`)

---

## 7) Adapter testability strategy

## 7.1 Contract tests (mapper-level)

- fixture-in -> canonical-model-out snapshots
- strict validation for enum/unit/timestamp normalization
- malformed payload tests must fail predictably with taxonomy code

## 7.2 Adapter integration tests

- per-source mock transport with deterministic payload sets
- health/staleness classification tests
- fallback chain tests (`primary down -> fallback selected`)

## 7.3 Chaos/fault-injection tests

- timeout injection
- partial field omission
- source disagreement on critical status fields
- lag simulation beyond thresholds

Expected outcomes:
- deterministic source switching
- stale/degraded flags correctly emitted
- no untyped raw payload leaks to app layer

## 7.4 Replay regression tests

- historical fixture packs for known markets/proposals
- ensure canonical output remains stable across adapter updates
- versioned golden files by `modelVersion`

---

## 8) Caching and invalidation policy

- cache key: `(modelType, chainId, id, queryShape, sourcePreferenceVersion)`
- SWR strategy for non-critical reads
- immediate invalidation on confirmed tx affecting modeled entities
- reconcile refresh hooks tie into tx state machine (T625) transitions

---

## 9) Versioning and migration

- canonical models versioned (`modelVersion` semver)
- adapter package semver independent but must publish compatibility matrix:
  - adapter `x.y.z` supports model `a.b.*`

Migration policy:
- additive fields = minor bump
- breaking field rename/type change = major bump with migration mapper

---

## 10) Adoption plan

Phase 1:
- introduce canonical models + mapper contracts
- wrap existing subgraph adapters in compatibility layer

Phase 2:
- add checkpoint + supabase adapters into orchestrator precedence flow
- emit staleness envelope to app consumers

Phase 3:
- remove direct source access from app code
- enforce lint rule against raw source clients in feature modules

---

## 11) Acceptance mapping

This plan satisfies T628 acceptance by defining:

- **Canonical domain models + mapper contracts**: explicit source-normalized model set and strict mapper interfaces.
- **Fallback precedence + staleness signals**: deterministic source order, merge policy, stale/degraded envelope.
- **Adapter testability strategy**: mapper contract tests, integration tests, chaos/fault injection, replay regression suite.
