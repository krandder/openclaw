# T374 — FAOSale Dashboard: Data Model + Refresh Policy

Date: 2026-02-23 (UTC)
Task: T374
Depends on: T373 (contract inventory)

---

## 1. Sale Phase State Machine

The dashboard must derive `salePhase` from on-chain state. The contract does not expose a phase enum — it must be computed client-side.

```
NOT_STARTED ──► INITIAL_PHASE ──► INITIAL_ENDED_PENDING ──► BONDING_CURVE ──► LONG_TARGET_REACHED ──► SALE_CLOSED
     │                                      │
     │                              (minSold not met)
     │                                      │
     │                              INITIAL_FAILED
     └──────────────────────────────────────┘
```

### Phase derivation rules

| Phase | Condition |
|-------|-----------|
| `NOT_STARTED` | `saleStart == 0` |
| `INITIAL_PHASE` | `saleStart > 0 && !initialPhaseFinalized && block.timestamp < initialPhaseEnd` |
| `INITIAL_ENDED_PENDING` | `saleStart > 0 && !initialPhaseFinalized && block.timestamp >= initialPhaseEnd && initialTokensSold >= MIN_INITIAL_PHASE_SOLD` |
| `INITIAL_FAILED` | `saleStart > 0 && !initialPhaseFinalized && block.timestamp >= initialPhaseEnd && initialTokensSold < MIN_INITIAL_PHASE_SOLD` |
| `BONDING_CURVE` | `initialPhaseFinalized && longTargetReachedAt == 0` |
| `LONG_TARGET_REACHED` | `initialPhaseFinalized && longTargetReachedAt > 0 && block.timestamp <= longTargetReachedAt + 365 days` |
| `SALE_CLOSED` | `initialPhaseFinalized && longTargetReachedAt > 0 && block.timestamp > longTargetReachedAt + 365 days` |

**Note:** `INITIAL_ENDED_PENDING` transitions to `BONDING_CURVE` on the next `buy()` call (which triggers `_finalizeInitialPhaseIfNeeded()`). The dashboard should surface this as "awaiting finalization."

---

## 2. Dashboard Data Model (v1 schema)

```json
{
  "schemaVersion": "faosale-dashboard.v1",
  "chainId": 100,
  "addresses": {
    "token": "0x9494C281a02c9ae5f72b224B514793ad2DD8cA17",
    "sale": "0x38FF65E8839B581b5ad12383d93206AFcF38D4b2",
    "liquidityManager": "0x9D7692738a4d323338b9007d65d7F79e013B3476",
    "proposalSource": "0x638A32b9EF2588CEcDf148135899Acc882aA1CC2",
    "collateral": "0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d",
    "rpcUrl": "https://rpc.gnosischain.com"
  },

  "token": {
    "name": "string",
    "symbol": "string",
    "decimals": 18,
    "totalSupplyRaw": "uint256-string",
    "saleBalanceRaw": "uint256-string",
    "liquidityManagerBalanceRaw": "uint256-string",
    "incentiveBalanceRaw": "uint256-string | null",
    "insiderVestingBalanceRaw": "uint256-string | null"
  },

  "sale": {
    "salePhase": "NOT_STARTED | INITIAL_PHASE | INITIAL_ENDED_PENDING | INITIAL_FAILED | BONDING_CURVE | LONG_TARGET_REACHED | SALE_CLOSED",
    "saleStart": "uint256 (timestamp, 0 if not started)",
    "initialPhaseEnd": "uint256 (timestamp, 0 if not started)",
    "initialPhaseFinalized": "bool",
    "initialPriceWeiPerToken": "uint256-string",
    "currentPriceWeiPerToken": "uint256-string",
    "minInitialPhaseSold": "uint256-string",

    "initialTokensSold": "uint256-string (whole tokens)",
    "initialNetSale": "uint256-string (whole tokens, frozen after finalize)",
    "totalCurveTokensSold": "uint256-string (whole tokens)",
    "totalSaleTokens": "uint256-string (whole tokens, computed)",
    "bondingCurveSaleTokens": "uint256-string (whole tokens)",
    "longTargetTokens": "200000000",

    "initialFundsRaisedWei": "uint256-string",
    "totalCurveFundsRaisedWei": "uint256-string",
    "totalAmountRaisedWei": "uint256-string (computed)",

    "longTargetReachedAt": "uint256 (timestamp, 0 if not yet)",
    "saleEndTimestamp": "uint256 | null (longTargetReachedAt + 365 days, null if not applicable)",

    "treasuryEthBalanceWei": "uint256-string",
    "ragequitTokensCount": "uint256",

    "admin": "address",
    "incentiveContract": "address | null",
    "insiderVestingContract": "address | null"
  },

  "liquidity": {
    "initializedFromSale": "bool",
    "inConditionalMode": "bool",
    "spotLiquidity": "uint128-string",
    "conditionalLiquidity": "uint128-string",
    "conditionalYesLiquidity": "uint128-string",
    "conditionalNoLiquidity": "uint128-string",
    "totalManagedLiquidity": "uint256-string",
    "fLPTotalSupply": "uint256-string",
    "activeProposalId": "uint256-string",
    "activeProposal": "address",
    "emergencyExitExecuted": "bool",
    "emergencyExitArmedAt": "uint256 (timestamp)",
    "emergencyExitReady": "bool",
    "owner": "address"
  },

  "proposal": {
    "exists": "bool",
    "proposalId": "uint256-string | null",
    "proposalAddress": "address | null",
    "creator": "address | null",
    "settled": "bool | null",
    "officialProposer": "address",
    "settlementOracle": "address"
  },

  "derived": {
    "progressToLongTargetPct": "float (totalSaleTokens / 200M * 100)",
    "initialPhaseProgressPct": "float (initialTokensSold / minInitialPhaseSold * 100)",
    "priceMultiplier": "float (currentPrice / initialPrice)",
    "treasuryValueEstimateWei": "uint256-string (ETH + estimated ERC20 value)",
    "secondsUntilInitialPhaseEnd": "int (can be negative if past)",
    "secondsUntilSaleClose": "int | null"
  },

  "meta": {
    "lastRefreshedAt": "ISO8601 timestamp",
    "lastBlockNumber": "uint256",
    "refreshDurationMs": "uint256",
    "stale": "bool (true if age > 2x expected cadence)",
    "errors": [
      {
        "source": "string (method name or group)",
        "message": "string",
        "recoverable": "bool"
      }
    ]
  }
}
```

### Field notes

- All `Raw` / `Wei` suffixed fields are `uint256` as strings to preserve precision.
- `salePhase` is derived client-side per the state machine above — not read from chain.
- `derived` fields are computed from raw data — never stored on-chain.
- `treasuryEthBalanceWei` is the ETH balance of the sale contract (`address(sale).balance`), not a getter.
- `incentiveBalanceRaw` / `insiderVestingBalanceRaw` are `null` when the respective address is `address(0)`.

---

## 3. Refresh Policy

### 3.1 Polling cadences

| Group | Fields | Cadence | Rationale |
|-------|--------|---------|-----------|
| **A: Price + totals** | `currentPriceWeiPerToken`, `totalSaleTokens`, `totalAmountRaised`, `totalCurveTokensSold`, `initialTokensSold`, `treasuryEthBalanceWei` | **30s** | Core metrics users watch most; changes on every purchase |
| **B: Phase state** | `saleStart`, `initialPhaseEnd`, `initialPhaseFinalized`, `longTargetReachedAt`, `salePhase` (derived) | **60s** | Phase transitions are infrequent; expensive to miss but not high-frequency |
| **C: Token balances** | `totalSupply`, `saleBalance`, `liquidityManagerBalance`, `incentiveBalance`, `insiderVestingBalance` | **60s** | Changes on mint/burn/transfer events |
| **D: Liquidity state** | All `liquidity.*` fields | **60s** | LP state changes on deposit/redeem/migration |
| **E: Governance** | `proposal.*`, `admin`, `owner`, `officialProposer` | **5min** | Rarely changes; reduce RPC cost |
| **F: Static config** | `name`, `symbol`, `decimals`, `initialPriceWeiPerToken`, `minInitialPhaseSold`, `longTargetTokens`, `INITIAL_PHASE_DURATION` | **Once** (on load) | Immutable or constant values |

### 3.2 Batch strategy

Use `eth_call` multicall batching to minimize RPC round-trips:

- **Batch 1 (30s):** Groups A + B combined — ~12 calls, single multicall
- **Batch 2 (60s):** Groups C + D combined — ~15 calls, single multicall
- **Batch 3 (5min):** Group E — ~6 calls, single multicall
- **Batch 4 (once):** Group F — ~7 calls, on page load only

Estimated RPC cost: ~1 call/30s + 1 call/60s + 1 call/5min = ~4 RPC calls/minute.

### 3.3 Block-based consistency

Each batch must capture the block number from the RPC response and store it in `meta.lastBlockNumber`. All calls within a single batch should target the **same block** (use `eth_call` with explicit `blockNumber` parameter or multicall at latest block).

If calls within a batch return data from different blocks, set `meta.stale = true` and log a consistency warning.

### 3.4 Staleness detection

- A snapshot is **stale** if `now - meta.lastRefreshedAt > 2 * expectedCadence`.
- For Group A: stale after 60s without refresh.
- For Group E: stale after 10min without refresh.
- Display staleness indicator in UI when any group is stale.

---

## 4. Edge-Case Handling

### 4.1 Pre-start state (`saleStart == 0`)

When sale hasn't started:
- `salePhase = NOT_STARTED`
- `currentPriceWeiPerToken` returns `INITIAL_PRICE_WEI_PER_TOKEN` (safe to call)
- `initialPhaseEnd = 0` — display as "TBD"
- `totalSaleTokens = 0`, `totalAmountRaised = 0`
- Countdown timers: hidden or show "awaiting start"
- All purchase-related fields are zero — this is normal, not an error

### 4.2 Initial phase not finalized but time passed

When `block.timestamp >= initialPhaseEnd && !initialPhaseFinalized`:
- If `initialTokensSold >= MIN_INITIAL_PHASE_SOLD`: phase = `INITIAL_ENDED_PENDING`
  - Display: "Initial phase complete — awaiting first bonding curve purchase to finalize"
  - Finalization happens automatically on next `buy()` call
- If `initialTokensSold < MIN_INITIAL_PHASE_SOLD`: phase = `INITIAL_FAILED`
  - Display: "Initial phase did not meet minimum threshold"
  - Ragequit is still available

### 4.3 Price computation edge cases

- `currentPriceWeiPerToken()` never reverts (returns `INITIAL_PRICE_WEI_PER_TOKEN` as fallback)
- But the contract has a `require(initialNetSale > 0)` guard in `buy()` for curve phase — dashboard should warn if `initialNetSale == 0 && initialPhaseFinalized`
- Price can only increase (linear bonding curve is monotonically increasing)

### 4.4 RPC errors

| Error pattern | Handling |
|---------------|----------|
| `execution reverted` (generic) | Log in `meta.errors`, keep previous cached value, mark stale |
| `fallback not allowed` | **Wrong contract address** — fatal config error, surface immediately |
| Connection timeout | Retry once after 5s, then mark stale and keep cache |
| Rate limit (429) | Exponential backoff: 2s → 4s → 8s → max 30s |
| Block not found | Fall back to `latest` block tag |

### 4.5 Zero-balance / zero-address fields

- `incentiveContract == address(0)` → set `incentiveBalanceRaw = null`, skip balance call
- `insiderVestingContract == address(0)` → set `insiderVestingBalanceRaw = null`, skip balance call
- `liquidityManager` balance of zero is valid (pre-seed state)

### 4.6 Emergency exit state

- If `emergencyExitExecuted == true`: display prominent warning, liquidity values will be zero
- If `emergencyExitArmedAt > 0 && !emergencyExitExecuted`: display countdown to executable time (`armedAt + 2 days`)
- If `emergencyExitReady == true`: display "Emergency exit can be executed NOW"

### 4.7 Conditional mode transition

When `inConditionalMode` flips:
- `spotLiquidity` drops to 0 (migrated to conditional)
- `conditionalLiquidity` / `conditionalYesLiquidity` / `conditionalNoLiquidity` become non-zero
- `activeProposalId` changes from 0 to the proposal ID
- Dashboard should highlight the mode change and show which proposal triggered it

### 4.8 Long target + sale close

- `longTargetReachedAt > 0` means LONG_TARGET_TOKENS (200M) was reached
- Sale closes `longTargetReachedAt + 365 days` — derive `saleEndTimestamp` and countdown
- After close: `buy()` reverts but `ragequit()` still works
- Dashboard should clearly distinguish "sale ended" from "contract dead"

### 4.9 Ragequit during initial phase

- Ragequit during initial phase reduces `initialTokensSold` and `initialFundsRaised`
- This can cause `initialTokensSold` to decrease between snapshots
- Dashboard must handle non-monotonic values without alarming

---

## 5. Persistence Model

### 5.1 Snapshot file

Store each refresh as a JSON file following the schema in Section 2:

```
data/task-dashboard/faosale_snapshot.json      # latest snapshot (overwritten)
data/task-dashboard/faosale_snapshot_prev.json  # previous snapshot (for diff detection)
```

### 5.2 Change detection

Compare current vs previous snapshot to detect meaningful changes:
- Phase transition → log event, optionally alert
- Price change > 1% → log
- Emergency exit armed/executed → alert
- Proposal mode change → log

### 5.3 Historical snapshots (future)

For charts/trends, periodically archive snapshots:
```
data/task-dashboard/history/faosale_YYYY-MM-DD_HH-MM.json
```
Retention: keep hourly snapshots for 7 days, daily for 30 days.

---

## 6. Migration from Current Snapshot

The existing `faosale_snapshot.json` must be updated:

1. **Replace addresses** with 2026-02-13 deployment (per T373)
2. **Add `liquidityManager` address** (was `null`)
3. **Add `proposalSource` address** (not in current schema)
4. **Add `liquidity.*` section** (not in current schema)
5. **Add `proposal.*` section** (not in current schema)
6. **Add `derived.*` section** (not in current schema)
7. **Rename fields** for consistency:
   - `sale.saleStarted` (bool) → derive from `salePhase != NOT_STARTED`
   - `sale.saleStartTime` → `sale.saleStart`
   - `sale.salePhase` string → use canonical enum values
   - `sale.nowTs` → remove (use `meta.lastRefreshedAt`)
   - `sale.secondsUntil*` → move to `derived.*`
8. **Remove `meta.errors` entries** caused by stale addresses (they'll resolve with correct addresses)
