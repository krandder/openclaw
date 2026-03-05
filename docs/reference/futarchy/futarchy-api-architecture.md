# api.futarchy.fi — Architecture & Knowledge Base

> The API powering futarchy.fi frontend, Snapshot integration, and TWAP voting.
> Built by Arthur Lima using Checkpoint (Snapshot's indexing system).
> Last updated: 2026-02-27

## Overview

`api.futarchy.fi` is an **API gateway** fronting 4 independent microservices:

| Service | Route | Port | Repo | Tech |
|---------|-------|------|------|------|
| Charts API | `/charts/*` | 3030 | `futarchy-fi/futarchy-charts` | Express.js |
| TWAP API | `/*` (root) | 3005 | `futarchy-fi/futarchy-twap` | Express.js |
| Registry Indexer | `/registry/*` | 3002 | `futarchy-fi/futarchy-subgraphs/futarchy-complete/checkpoint` | Checkpoint (Node) |
| Candles Indexer | `/candles/*` | 3001 | `futarchy-fi/futarchy-subgraphs/proposals-candles/checkpoint` | Checkpoint (Node) |

The `futarchy-fi/futarchy-charts` GitHub repo has been **renamed to `futarchy-api`** (redirect works). Contains the Charts API Express server.

The gateway (AWS) injects `X-Futarchy-Secret` header for internal routing. Frontend clients get public access without auth.

## Replaces: futarchy-services (Legacy)

`futarchy-fi/futarchy-services` at `/home/ubuntu/repos/futarchy-fi/futarchy-services/` is the **old** Python/FastAPI app with Supabase backend. It's being phased out in favor of the Checkpoint-based microservices above.

Legacy stack: FastAPI 0.104, Supabase (PostgreSQL), web3.py, CQRS/Hexagonal architecture, dual-port (public JWT on 4000, internal on 8000).

---

## 1. Candles Indexer (Checkpoint)

**Repo:** `futarchy-subgraphs/proposals-candles/checkpoint/`
**Local path:** `/home/ubuntu/repos/futarchy-fi/futarchy-subgraphs/proposals-candles/checkpoint/`

### What it indexes

**Gnosis (Chain 100):**
- FutarchyFactory `0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345` (start block: 40,620,030)
- AlgebraFactory `0xa0864cca6e114013ab0e27cbd5b6f4c8947da766`
- Events: `NewProposal`, `Pool` (Algebra), `Initialize`, `Swap`

**Ethereum (Chain 1):**
- FutarchyFactory `0xf9369c0F7a84CAC3b7Ef78c837cF7313309D3678` (start block: 23,419,000)
- Uniswap V3 Factory `0x1F98431c8aD98523631AE4a59f267346ea31F984`
- Events: `NewProposal`, `PoolCreated` (Uniswap), `Initialize`, `Swap`

### GraphQL Entities

| Entity | Key Fields | Notes |
|--------|-----------|-------|
| Proposal | id, chain, address, marketName, companyToken, currencyToken, outcomeTokens (JSON) | Chain-prefixed IDs |
| WhitelistedToken | id, chain, address, symbol, decimals, role, proposal | Roles: COMPANY, COLLATERAL, YES_COMPANY, NO_COMPANY, YES_CURRENCY, NO_CURRENCY |
| Pool | id, chain, dex, type, **isInverted**, name, price, liquidity, sqrtPrice, volume | dex: ALGEBRA or UNISWAP_V3, type: CONDITIONAL/EXPECTED_VALUE/PREDICTION |
| Candle | id, pool, period, time, periodStartUnix, open, high, low, close, volumeToken0 | Default period: 3600 (1h) |
| Swap | id, pool, timestamp, price, amount0, amount1, amountIn/Out, tokenIn/Out, symbolIn/Out | Optional storage (SKIP_SWAP_STORAGE) |

### Key design decisions

- **Chain-prefixed IDs**: `${chainId}-${address}` prevents cross-chain collisions in unified DB
- **Price inversion**: When currency token sorts before company token in token0/token1, `isInverted=1`. Price auto-inverted in all OHLC data.
- **In-memory caches**: Pool cache + candle aggregation in memory (avoids DB reads per swap)
- **Template events**: Dynamically tracks new pools without redeploy
- **Candle flush**: Batches writes every N swaps (configurable `CANDLE_FLUSH_INTERVAL`)
- **Only 1 pool per proposal-type-outcomeSide**: Max 6 pools per proposal

### Environment variables

```bash
GNOSIS_RPC_URL=...           # Gnosis Chain RPC
MAINNET_RPC_URL=...          # Ethereum mainnet RPC
DATABASE_URL=postgres://...  # PostgreSQL connection
RESET=true|false             # Wipe DB on startup
CANDLE_PERIODS=3600,86400    # Candle periods in seconds
SKIP_SWAP_STORAGE=false      # Save DB space by not storing individual swaps
CANDLE_FLUSH_INTERVAL=50     # Flush candles to DB every N swaps
PORT=3000                    # GraphQL server port
```

### KNOWN BUG: Unconditional database reset on startup (as of Feb 27, 2026)

**File:** `proposals-candles/checkpoint/src/index.ts`

**Bug 1 (line 134):** `checkpoint.reset().then(() => checkpoint.start())` — calls reset on EVERY startup regardless of `RESET` env var. The guard on line 110 is correct but bypassed by line 134.
**Fix:** Change to `checkpoint.start().then(...)`.

**Bug 2 (line 38):** `resetOnConfigChange: true` — any config change (address, start block, event name, RPC URL) triggers automatic DB wipe on next startup. Checkpoint library hashes config and compares checksums.
**Fix:** Remove `resetOnConfigChange: true`.

**Note:** The registry indexer (futarchy-complete) does NOT have these bugs.
**Status:** Arthur notified via Telegram (Feb 27).

### Performance

- Full sync: ~4-5 hours on paid RPCs
- Gnosis: 14,000-22,000 blocks/min
- Free RPCs: 10x slower (rate limits)

### Key source files

- `src/index.ts` — Entry point, registers both chain indexers
- `src/config.ts` — Chain-specific RPC configs + DEX event mappings
- `src/writers.ts` — Event handlers (~700 lines, core logic)
- `src/schema.gql` — GraphQL schema
- `src/adapters/index.ts` — Utilities (price conversion, pool classification)

---

## 2. Registry Indexer (Checkpoint)

**Repo:** `futarchy-subgraphs/futarchy-complete/checkpoint/`
**Local path:** `/home/ubuntu/repos/futarchy-fi/futarchy-subgraphs/futarchy-complete/checkpoint/`

### What it indexes (Gnosis only)

- Organizations (OrganizationCreated)
- Proposals (ProposalCreatedAndAdded)
- Metadata entries (key-value pairs per proposal)

### Entities

| Entity | Purpose |
|--------|---------|
| Organization | id, name, owner, aggregator (trust chain) |
| ProposalEntity | id, proposalAddress, title, metadata (JSON), organization |
| MetadataEntry | key (e.g. "snapshot_id"), value, proposal |

### Key use case: Snapshot ID lookup

```graphql
{
  metadataentries(where: {
    key: "snapshot_id"
    proposal_: {
      organization_: {
        aggregator_: { id: "0xc5eb43d53e2fe5fdde5faf400cc4167e5b5d4fc1" }
      }
    }
  }) { id value }
}
```

---

## 3. TWAP API

**Repo:** `futarchy-fi/futarchy-twap`
**Local path:** `/home/ubuntu/repos/futarchy-fi/futarchy-twap/`

### Architecture

**Pure on-chain calculation** — no indexer dependency. Discovers pools 100% on-chain:

1. Read `wrappedOutcome(0..3)` from proposal contract → YES/NO token addresses
2. Use factory `poolByPair()` (Algebra) or `getPool()` (Uniswap V3)
3. Read oracle: `pool.getTimepoints()` (Gnosis) or `pool.observe()` (Ethereum)
4. Auto-detect price inversion via `pool.token0()` role
5. Return TWAP winner + prices + spread

### Endpoints

```
GET /health                                              — Status
GET /pools/:chainId/:proposalAddress                     — Discover all 6 pools
GET /twap/:chainId/:proposalAddress?endTimestamp=X&days=5 — Calculate TWAP
```

### Usage modes

- **Library**: Import in Node.js
- **CLI**: `node cli.js twap 100 0x45e106...`
- **HTTP**: Express server on port 3005
- **AWS Lambda**: Deployable with custom domain script

### Key source file

- `lib/index.js` — TWAP calculation logic

---

## 4. Charts API

**Repo:** `futarchy-fi/futarchy-charts`
**Local path:** `/home/ubuntu/repos/futarchy-fi/futarchy-charts/`

### Architecture

Combines registry metadata + candle history + spot prices into unified chart data.

```
futarchy-charts (Express, port 3030)
  ├── Registry (GraphQL) — proposal metadata, org lookups
  ├── Candles (GraphQL) — pool OHLCV history
  └── Spot Price (GeckoTerminal API) — external rate feed
  └── ERC-4626 Rate (on-chain) — sDAI yield rate
```

### Main endpoint

```
GET /charts/api/v2/proposals/:proposalId/chart?minTimestamp=X&maxTimestamp=Y&includeSpot=true
```

### Caching (tiered)

| Layer | TTL | Purpose |
|-------|-----|---------|
| Response | 30s | Full endpoint memoization |
| Registry | 5 min | Proposal metadata |
| Candles | 30s | YES/NO prices |
| Spot | 30s | GeckoTerminal price |
| Rate | 5 min | sDAI yield (on-chain) |

### Warmer (demand-driven background refresh)

- Tracks top N accessed proposals (default: 50)
- Auto-refreshes before cache expiry
- LRU eviction after 7 days inactive
- Monitor: `GET /warmer`

### Spot Price Ticker Formats

See [Spot Price Tickers](futarchy-spot-price-tickers.md) for full reference.

Three formats supported:
1. **Direct pool**: `0xPOOL::0xRATE-hour-500-xdai` (e.g., GNO)
2. **Token multi-hop**: `TOKEN/QUOTE+!TOKEN/QUOTE-hour-500-xdai`
3. **Composite** (added 2026-03-02): `composite::0xPOOL1+0xPOOL2::0xRATE-hour-500-xdai` (e.g., PNK)

### Candle Timestamp Clamping (2026-03-02)

`unified-chart.js` clamps `minTimestamp` to `startCandleUnix` from registry metadata, so the first candle always matches the intended chart start. Prevents pre-market pool trades from appearing in Snapshot chart.

### Key source files

- `src/routes/unified-chart.js` — Main chart endpoint (v2)
- `src/routes/market-events.js` — Legacy prices endpoint (v1)
- `src/adapters/candles-adapter.js` — GraphQL queries for pool data
- `src/adapters/registry-adapter.js` — Proposal metadata lookups (on-chain SnapshotLinkRegistry + Checkpoint fallback)
- `src/services/rate-provider.js` — ERC-4626 rate caching
- `src/services/spot-price.js` — GeckoTerminal integration (direct, multi-hop, composite)
- `src/utils/warmer.js` — Background refresh
- `src/config/endpoints.js` — Indexer endpoint configuration

### Environment

```bash
FUTARCHY_MODE=checkpoint      # Use local indexers (vs remote)
ENABLE_WARMER=true            # Background refresh
WARMER_MAX_ENTRIES=50
CACHE_RESPONSE_TTL=30
CACHE_REGISTRY_TTL=300
PORT=3031
```

---

## Deployment (Production)

All services run on the futarchy API box: `56.125.238.240`

- SSH: `ssh -i ~/.ssh/futarchy-deploy ubuntu@56.125.238.240` (or `ssh futarchy` from Kelvin's Mac)
- Colony box does NOT have SSH access to this server
- Charts API repo: `futarchy-fi/futarchy-api` (was `futarchy-charts`). Deploy: manual `git pull` + restart on the box.
- Other services repo: `futarchy-fi/agents` (CD: webhook-pull on push to main)

Docker compose orchestrates: candles indexer (3001), registry indexer (3002), TWAP (3005), charts (3030), plus PostgreSQL.

---

## Schema Migration: Subgraph → Checkpoint

| Aspect | Old Subgraph | Checkpoint |
|--------|--------------|-----------|
| ID Format | `0xabc...` | `100-0xabc...` (chain-prefixed) |
| Chain Field | none | `chain: Int!` on all entities |
| Type System | BigDecimal, Bytes | String (all numerics) |
| Relations | Nested `@derivedFrom` | Flat string IDs (no joins) |
| Database | Separate per chain | Single unified PostgreSQL |
| Multi-chain | 1 subgraph per chain | Multiple chains in one indexer |
| Multi-DEX | DEX-specific subgraphs | Multi-DEX templates |

All queries must use chain-prefixed pool IDs:
```graphql
# Old: { candles(where: { pool: "0xf834..." }) }
# New: { candles(where: { pool: "100-0xf834..." }) }
```
