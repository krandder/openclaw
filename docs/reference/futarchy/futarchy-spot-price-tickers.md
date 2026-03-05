# Futarchy Spot Price Tickers

## Ticker Format Reference

The `coingecko_ticker` field in proposal metadata configures how spot price is fetched from GeckoTerminal.

### Format 1: Direct Pool + Rate Provider
```
0xPOOL::0xRATE-interval-limit-network
```
- Fetches OHLCV candles from GeckoTerminal pool by address
- Rate provider: ERC-4626 `getRate()` call, divides price (e.g., xDAI → sDAI conversion)
- Example (GNO): `0x8189c4c96826d016a99986394103dfa9ae41e7ee::0x89c80a4540a00b5270347e02e2e144c71da2eced-hour-500-xdai`

### Format 2: Token Name Multi-hop
```
TOKEN/QUOTE+!TOKEN/QUOTE-interval-limit-network
```
- Searches GeckoTerminal by token names to find pools
- `+` separates hops, `!` prefix inverts a hop (1/price)
- Example: `PNK/WETH+!sDAI/WETH-hour-500-xdai` (PNK/WETH × WETH/sDAI = PNK/sDAI)
- Requires liquid pools for each token pair on GeckoTerminal

### Format 3: Composite (Pool-Address Multi-hop + Rate)
```
composite::0xPOOL1+0xPOOL2::0xRATE-interval-limit-network
```
- Added 2026-03-02. Combines direct pool addresses with multi-hop and rate provider.
- Pool addresses skip GeckoTerminal search (more reliable than token name search)
- `::` before rate provider extracts the last `::` segment
- Example (PNK): `composite::0x2613cb099c12cecb1bd290fd0ef6833949374165+0x4c3b00293070073d71455f20fa9e5868cffd8678::0x89c80a4540a00b5270347e02e2e144c71da2eced-hour-500-xdai`
  - Pool 1: PNK/WETH (Swapr, $139k liquidity)
  - Pool 2: WETH/WXDAI (SushiSwap V3 0.3%)
  - Rate: sDAI rate provider (÷1.23 → converts xDAI to sDAI)
  - Result: PNK/sDAI spot price (~0.009)

## Active Tickers

| Market | Ticker | Format | Pools |
|--------|--------|--------|-------|
| GNO (Gnosis DAO) | `0x8189c4c...::0x89c80a...-hour-500-xdai` | Direct + Rate | GNO/WXDAI (Balancer) |
| PNK (Kleros) | `composite::0x2613cb...+0x4c3b00...::0x89c80a...-hour-500-xdai` | Composite | PNK/WETH (Swapr) + WETH/WXDAI (SushiSwap V3) |

## Key Addresses

- **sDAI Rate Provider**: `0x89c80a4540a00b5270347e02e2e144c71da2eced` (Gnosis chain, sDAI→xDAI rate ~1.23)
- **PNK/WETH Pool** (Swapr): `0x2613cb099c12cecb1bd290fd0ef6833949374165` ($139k liquidity)
- **WETH/WXDAI Pool** (SushiSwap V3): `0x4c3b00293070073d71455f20fa9e5868cffd8678` ($2.7k liquidity, $5.9k 24h vol)
- **GNO/WXDAI Pool** (Balancer): `0x8189c4c96826d016a99986394103dfa9ae41e7ee`

## PNK Pool Landscape (Gnosis)

- PNK/WETH on Swapr: **$139k** liquidity — only viable pool
- PNK/WXDAI on Swapr/Honeyswap: ~$0 liquidity — unusable
- PNK/sDAI: no pool exists
- sDAI/WETH: ~$7 liquidity — unusable (broke old multi-hop default)

## Metadata Fields for Currency Conversion

When `currency_stable_rate` is set on a proposal/org:
- YES/NO prices: multiplied by rate (sDAI → xDAI ≈ USD)
- Spot with `::`: divided by rate (already in xDAI, convert to sDAI for chart)
- Spot without `::`: returned as-is (assumed already in sDAI)

Required fields:
- `currency_stable_rate`: rate provider contract address (e.g., `0x89c80a4540a00b5270347e02e2e144c71da2eced`)
- `currency_stable_symbol`: display symbol for the stable unit (e.g., `xDAI`)

## Code Files

- Parser: `futarchy-charts/src/services/spot-price.js` → `parseConfig()`
- Fetcher: same file → `fetchSpotCandles()`, `getSpotPrice()`
- Rate: same file → `getRate()` (ERC-4626 `eth_call`)
- Multi-hop combiner: same file → `combineHopCandles()` (forward-fill + multiply)
- CoinGecko API: uses Pro API key (stored in futarchy-charts deployment env, 250 req/min)

## Candle Timestamp Clamping (2026-03-02)

`unified-chart.js` now clamps `minTimestamp` to `startCandleUnix` from registry metadata:
```
effectiveMinTimestamp = Math.max(clientMinTimestamp, startCandleUnix || 0)
```
Ensures the first candle in the API response matches the intended chart start time. Applied to YES/NO candle fetching, spot candle filtering, and cache keys.

## Deployment Notes

- futarchy-charts deploy is **manual**: SSH to futarchy box, `git pull`, restart service. No auto-CD.
- Colony box has no SSH access to the futarchy API server — Kelvin deploys.
- Metadata updates (coingecko_ticker, currency_stable_rate, etc.) are done via https://metadata.futarchy.ai
- Proposal-level metadata takes precedence over org-level in the API code (checked first, falls back to org lookup)
- Setting metadata at org level requires knowing the org ID — proposal-level is simpler via the admin UI
- After metadata changes, the Checkpoint registry indexer picks up on-chain updates in ~seconds, but the Charts API caches registry results for 5 min
