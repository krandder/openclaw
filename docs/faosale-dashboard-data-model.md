# FAOSale Dashboard — Data Model + Refresh Policy (T374)

Date: 2026-02-18 (UTC)
Related inventory: `docs/faosale-dashboard-gnosis-inventory.md`

## 1) Scope
This spec defines what the dashboard must show for FAOSale on Gnosis, how each value is derived, refresh cadence, and fallback behavior when reads fail or on-chain state is mid-transition.

## 2) Canonical data sources
- `FAOSale` contract (sale lifecycle, pricing, totals, caps, timings, token pointers)
- `FutarchyLiquidityManager` contract (finalization/LP provisioning outputs)
- Optional: ERC20 token contracts (decimals/symbol/name for normalization)

All user-visible state should be computed from contract reads, never from cached assumptions.

## 3) Dashboard data model (normalized)

### A. Sale status + phase
- `chainId` (number)
- `saleAddress` (string)
- `salePhase` (enum): `NOT_STARTED | ACTIVE | ENDED_NOT_FINALIZED | FINALIZED`
- `isSaleActive` (bool) — from sale contract status check
- `isFinalized` (bool)
- `nowTs` (unix seconds)
- `startTs` / `endTs` (unix seconds)
- `secondsUntilStart` / `secondsUntilEnd` (number, clamped at 0)

Derivation priority:
1. `isFinalized=true` -> `FINALIZED`
2. else if `now < startTs` -> `NOT_STARTED`
3. else if `startTs <= now <= endTs` and sale active -> `ACTIVE`
4. else -> `ENDED_NOT_FINALIZED`

### B. Capacity + progress
- `hardCap` (raw bigint)
- `totalRaised` (raw bigint)
- `totalSold` (raw bigint)
- `remainingCap` = `max(hardCap - totalRaised, 0)`
- `capUsedPct` = `totalRaised / hardCap` (if hardCap > 0)

Display model should keep both:
- raw on-chain integer (`...Raw`)
- normalized decimal (`...Display`) using token decimals

### C. Pricing + conversion
- `tokenPrice` (raw bigint)
- `paymentToken` (address)
- `saleToken` (address)
- `paymentTokenDecimals` / `saleTokenDecimals`
- `impliedSaleTokenPerPayment` and inverse (UI helper only)

### D. Finalization + LP state
- `canFinalize` (bool)
- `finalizeTxHash` (nullable, if observed)
- `lpProvisioned` (bool)
- `lpManagerAddress` (string)
- `lpDetails` (object, optional): pools/amounts/timestamps if exposed by manager

### E. Health/quality metadata
- `lastRefreshedAt` (ISO timestamp)
- `lastBlockNumber` (number)
- `readWindowMs` (number)
- `stale` (bool): `now - lastRefreshedAt > staleThresholdMs`
- `errors` (array): last read failures with source+message

## 4) Refresh policy

## Polling cadence
- **Active phase (`ACTIVE`)**: every 12s (≈ ~1 block on Gnosis with mild buffer)
- **Not started / ended-not-finalized**: every 30s
- **Finalized stable state**: every 60s

## Event-triggered fast refresh
Trigger an immediate refresh (plus 2 follow-up refreshes at +5s and +15s) after:
- observed buy/sell/contribution tx
- finalize transaction confirmation
- LP provisioning transaction confirmation

## Backoff on RPC/read errors
- 1st consecutive failure: keep cadence, mark warning
- 2nd+: exponential backoff: 15s -> 30s -> 60s max
- Recover to normal cadence after one clean successful cycle

## 5) Edge-case handling
- **Clock skew / client drift**: phase computed from on-chain timestamps + trusted server `now`, not browser local-only.
- **Hard cap reached mid-block**: show optimistic `ACTIVE` until read confirms cap saturation; then transition to ended/finalizable.
- **Finalize race**: while finalize tx pending, show `FINALIZING` transient UI state (client-only); switch to `FINALIZED` only after on-chain confirmation.
- **Token metadata failure**: fallback decimals to configured defaults and annotate `metadataWarning=true`.
- **Partial read success**: render last known-good snapshot with `stale=true` and list missing fields in `errors`.

## 6) Minimal acceptance checks
- Phase transitions are monotonic and deterministic from contract state.
- All progress numbers can be recomputed from raw fields.
- Dashboard never crashes on partial read failure.
- After a finalize tx, state converges to `FINALIZED` and LP flags update within two refresh windows.

## 7) Implementation note
Use one consolidated read function per cycle (`readSaleSnapshot`) returning all core fields + block number to keep UI consistency and avoid mixed-block rendering artifacts.
