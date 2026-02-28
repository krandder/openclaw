# WEBREDO-M1-08 — Shared Data-Access Layer Adapters Plan

Date: 2026-02-28  
Task: T628  
Parent: T596 (META-1)

## Objective

Define the shared data-access layer for Subgraph, Checkpoint, and Supabase so all apps consume the same contract-normalized domain models, deterministic fallback behavior, and explicit staleness/degraded signals.

This plan is the META-1 implementation contract for:
- canonical domain models + mapper contracts,
- fallback precedence + freshness signaling,
- adapter-level testability.

---

## 1) Scope and package boundary

Target package: `packages/data-access`

Planned modules:
- `src/models/` — canonical model schemas and type versions
- `src/contracts/` — mapper + adapter interfaces
- `src/adapters/` — checkpoint/subgraph/supabase provider clients
- `src/orchestrator/` — provider selection, fallback, merge policy
- `src/freshness/` — lag calculations, stale/degraded classification
- `src/errors/` — normalized error taxonomy
- `src/cache/` — SWR + invalidation policy
- `src/testing/` — fixture, contract, and fault-injection harness

Boundary rule:
- Product apps (Townhall/Markets/FAO) MUST NOT parse provider payloads directly.
- Apps consume only canonical models wrapped in a standard envelope from `data-access`.

---

## 2) Canonical contract-normalized model layer

## 2.1 Envelope returned by every query

```ts
export type DataSource = 'checkpoint' | 'subgraph' | 'supabase' | 'rpc';

export interface FreshnessEnvelope {
  freshnessState: 'fresh' | 'stale' | 'degraded' | 'unknown';
  dataLagMs: number | null;
  staleReasons: string[];
  primarySource: DataSource | null;
  providerAttemptOrder: DataSource[];
  fallbackDepth: 0 | 1 | 2 | 3;
  consistencyClass: 'strong' | 'eventual' | 'unknown';
}

export interface SourceMeta {
  source: DataSource;
  sourceBlock?: number;
  sourceTimestamp?: number; // epoch ms
  fetchedAt: number; // epoch ms
  modelVersion: string; // semver
  chainId: number;
}

export interface DataEnvelope<T> {
  data: T;
  meta: SourceMeta;
  freshness: FreshnessEnvelope;
}
```

## 2.2 Canonical entities

Each model is chain-aware and ID-normalized (lowercased canonical addresses; stable `<chainId>:<id>` composite keys where needed).

1. `CanonicalMarket`
   - `marketId`, `proposalId`, `organizationId`
   - `status` (`open|closed|finalized|resolved|void`)
   - `outcomes[]` (YES/NO or multi-outcome)
   - `liquidity`, `volume24h`, `prices` (`spot`, `twap`, `mark` optional)
   - `closeTimestamp`, `resolution`

2. `CanonicalProposal`
   - `proposalId`, title/question/event labels
   - lifecycle timestamps (`createdAt`, `opensAt`, `closesAt`, `resolvedAt`)
   - governance metadata (`author`, `metadataUri`, `snapshotRef`)
   - linked `marketIds[]`

3. `CanonicalTrade`
   - `tradeId`, `txHash`, `marketId`, `account`
   - `side`, `amountIn`, `amountOut`, `price`, `fee`
   - `timestamp`, `blockNumber`

4. `CanonicalPosition`
   - `account`, `marketId`
   - `yesBalance`, `noBalance`, `collateral`
   - `costBasis`, `unrealizedPnl` (when derivable), `asOf`

5. `CanonicalTreasurySnapshot` (FAO)
   - `tokenSupply`, `treasuryBalances[]`, `saleState`
   - participant aggregates + `asOf`

6. `CanonicalHealthSnapshot`
   - per-provider health
   - max lag metrics + degraded flags

Normalization rules:
- Timestamps -> epoch milliseconds (UTC)
- Numeric policy -> bigint/string for lossless on-chain units; decimal UI conversion outside adapters
- Enums -> canonical sets only (source-specific enums mapped before return)
- Nullability -> explicit optional fields; no source-dependent shape drift

---

## 3) Mapper and adapter contracts

## 3.1 Mapper interfaces (provider -> canonical)

```ts
export interface Mapper<TRaw, TCanonical> {
  map(raw: TRaw, ctx: MappingContext): TCanonical;
}

export interface MarketMapper extends Mapper<unknown, CanonicalMarket> {}
export interface ProposalMapper extends Mapper<unknown, CanonicalProposal> {}
export interface TradeMapper extends Mapper<unknown, CanonicalTrade> {}
export interface PositionMapper extends Mapper<unknown, CanonicalPosition> {}
export interface TreasuryMapper extends Mapper<unknown, CanonicalTreasurySnapshot> {}
```

Mapper guarantees:
- deterministic defaults for missing optional provider fields,
- schema validation before canonical return,
- canonical status/enum translation,
- explicit failure with taxonomy code for malformed payloads.

## 3.2 Adapter interfaces (query surface)

```ts
export interface DataAccessAdapter {
  source: DataSource;
  getMarket(id: string, chainId: number): Promise<DataEnvelope<CanonicalMarket>>;
  listMarkets(params: ListMarketsQuery): Promise<DataEnvelope<CanonicalMarket[]>>;
  getProposal(id: string, chainId: number): Promise<DataEnvelope<CanonicalProposal>>;
  listTrades(params: TradesQuery): Promise<DataEnvelope<CanonicalTrade[]>>;
  getPosition(params: PositionQuery): Promise<DataEnvelope<CanonicalPosition>>;
  getTreasury(chainId: number): Promise<DataEnvelope<CanonicalTreasurySnapshot>>;
  getHealth(chainId: number): Promise<DataEnvelope<CanonicalHealthSnapshot>>;
}
```

Contract constraint:
- raw provider payloads cannot cross adapter boundary.
- adapters may only export canonical entities wrapped in `DataEnvelope<T>`.

---

## 4) Fallback precedence and consistency policy

Deterministic provider priority defaults to:
1. `checkpoint`
2. `subgraph`
3. `supabase`
4. `rpc` (minimal emergency read shape where required)

## 4.1 Query-class precedence profile

- Market/price/trade feed (high frequency): `checkpoint -> subgraph -> supabase -> rpc`
- Proposal/governance metadata: `checkpoint -> subgraph -> supabase -> rpc` (allow subgraph first only if checkpoint lacks capability)
- Treasury/FAO snapshots: `checkpoint -> subgraph -> supabase -> rpc`
- Historical analytics: `supabase` may be primary only for explicitly historical, non-critical views

## 4.2 Selection algorithm

For each request:
1. derive required capability set,
2. evaluate provider in fixed order,
3. skip providers failing hard gates (unavailable, schema mismatch, hard staleness, inconsistent critical fields),
4. return first passing provider,
5. annotate `providerAttemptOrder`, `primarySource`, and `fallbackDepth`.

## 4.3 Critical-field conflict handling

Fields considered critical:
- market/proposal status,
- resolution outcome,
- finalized/closed state,
- chain/time identity keys.

Policy:
- do not silently merge conflicting critical fields across providers,
- emit `INCONSISTENT_CRITICAL_FIELDS`,
- mark envelope as `degraded`,
- include operator/debug context in telemetry.

---

## 5) Staleness signaling and freshness budgets

## 5.1 Response contract

Every response includes freshness metadata (`FreshnessEnvelope`) so UI can render warnings without source-specific logic.

## 5.2 Baseline freshness budgets

- Registry/proposal/market snapshot: p95 <= 60s (hard max 180s)
- Candle/trade stream-like data: p95 <= 90s (hard max 240s)
- Treasury aggregate: preferred <= 5m (hard max 15m)

Classification:
- `fresh`: within preferred budget
- `stale`: beyond preferred, within hard max
- `degraded`: hard max breached OR fallback depth >= 2 OR source inconsistency
- `unknown`: freshness cannot be computed

Required stale reasons include:
- `source_timeout`
- `head_lag`
- `inconsistent_sources`
- `schema_mismatch`
- `all_primary_unavailable`

---

## 6) Error taxonomy

Canonical adapter errors:
- `SOURCE_TIMEOUT`
- `SOURCE_UNAVAILABLE`
- `SCHEMA_MISMATCH`
- `MAPPER_VALIDATION_FAILED`
- `HEAD_LAG_EXCEEDED`
- `INCONSISTENT_CRITICAL_FIELDS`
- `NO_FRESH_SOURCE`
- `RATE_LIMITED`

Error envelope fields:
- `errorCode`
- `source`
- `operation`
- `chainId`
- `recoverable`
- `retryable`
- `cooldownMs`
- `traceId`

---

## 7) Adapter testability strategy

## 7.1 Mapper contract tests (unit)

- fixture-in -> canonical-out golden snapshots
- enum, timestamp, unit normalization assertions
- malformed input tests must fail with deterministic taxonomy code

## 7.2 Adapter integration tests

- provider transport mocked per source with deterministic payload fixtures
- test precedence behavior under healthy/degraded/unavailable states
- assert returned `DataEnvelope` metadata (`fallbackDepth`, `providerAttemptOrder`, `freshnessState`)

## 7.3 Fault-injection / chaos tests

- timeout and partial payload omission
- stale head simulation
- cross-provider critical-field disagreement
- rate-limit burst behavior

Expected outcomes:
- deterministic failover path,
- no raw payload leakage,
- stable degraded-state signaling.

## 7.4 Replay regression suite

- historical fixture packs from known proposals/markets
- versioned golden outputs keyed by `modelVersion`
- CI gate rejects model-drift without explicit version bump + migration notes

## 7.5 Consumer contract tests

- thin tests in each app package proving UI selectors consume canonical models only
- lint/CI rule blocks direct import of provider SDKs outside `data-access`

---

## 8) Caching and invalidation

- key: `(modelType, chainId, idOrQueryHash, sourcePreferenceVersion, modelVersion)`
- SWR for non-critical reads
- transaction-confirmation hooks trigger targeted invalidation
- cache metadata stores `fetchedAt` + `sourceBlock` for lag computation

---

## 9) Versioning and migration policy

- canonical models are semver-versioned (`modelVersion`)
- adapter package maintains compatibility matrix

Rules:
- additive optional field -> minor model bump
- breaking rename/type/enum change -> major bump
- mapper migration shim required for one major back-compat window

---

## 10) Delivery phases

Phase 1:
- finalize canonical schemas + mapper interfaces
- implement checkpoint/subgraph/supabase mappers

Phase 2:
- enable orchestrated fallback + freshness envelope
- wire telemetry on fallback and stale/degraded events

Phase 3:
- enforce boundary rules in app packages
- remove direct provider calls from product surfaces

---

## 11) Acceptance mapping (T628)

- **Canonical domain models + mapper contracts**: Sections 2-3 define canonical entities, shared envelope, strict mapper/adapter interfaces, and normalization constraints.
- **Fallback precedence + staleness signals**: Sections 4-5 define deterministic provider order, conflict rules, freshness budgets, and degraded metadata.
- **Adapter testability strategy**: Section 7 defines mapper unit contracts, integration/failover tests, chaos injection, replay regression, and consumer-boundary tests.
