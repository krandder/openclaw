# Futarchy Arbitrage & Market Metadata

## Arbitrage Repo

- **Location**: `/home/ubuntu/repos/futarchy-fi/futarchy-arb/`
- **Framework**: Hardhat, Solidity 0.8.24, viaIR, optimizer 200 runs
- **Network**: Gnosis chain (chainId 100)
- **Burner wallet**: `0x693E3FB46Bb36eE43C702FE94f9463df0691b43d` (private key in `.env`)

### Deployed Contracts

- **PNKFlashArbitrage**: `0xD658A63384794a6BC7724b46cc35366bb8120Cb2` — routes through WETH (DXswap + Honeyswap), ~3% fee overhead
- **PNKSimpleArbitrage**: `0xe0FD64096900aA3E15960fb99f01003686cb7Be0` — pure conditional pool round-trip (no external DEX). Verified on Sourcify.

### Key Addresses (Gnosis)

- Swapr Router: `0xfFB643E73f280B97809A8b41f7232AB401a04ee1`
- Futarchy Router: `0x7495a583ba85875d59407781b4958ED6e0E1228f`
- Algebra Factory: `0xA0864cCA6E114013AB0e27cbd5B6f4c8947da766`
- Balancer V3 Vault: `0xbA1333333333a1BA1108E8412f11850A5C319bA9`
- PNK: `0x37b60f4E9A31A64cCc0024dce7D0fD07eAA0F7B3`
- sDAI: `0xaf204776c7245bF4147c2612BF6e5972Ee483701`
- DXswap PNK/WETH: `0x2613Cb099C12CECb1bd290Fd0eF6833949374165`
- Honeyswap WETH/WXDAI: `0x7bea4af5d425f2d4485bdad1859c88617df31a67`

### KIP-86 Proposal

- Address: `0xb607bd7c7201e966e6a150cd6ef1d08db55cad5d`
- YES pool: `0x1E3174Fc4A1F5bDc995aCb38B83c9b9040f14b2D`
- NO pool: `0xdFCa9E6D1f557244cC4Ec5871e975C7E0632B4a2`
- collateralToken1 = PNK, collateralToken2 = sDAI

### Critical Learnings: Arbitrage Strategy

1. **Round-trip within same conditional pools CANNOT profit** when YES and NO pools have the same price. You're selling then buying in the same pool — always loses to the bid-ask spread (Swapr 1% fee × 4 swaps = ~3.94% minimum loss).

2. **The real arb is conditional-vs-spot**: conditional pool PNK/sDAI price vs DXswap/Honeyswap spot PNK/sDAI price. This requires routing through external DEXes.

3. **sDAI premium matters**: 1 sDAI ≈ 1.228 xDAI (ERC4626 savings rate). When comparing conditional pool price (in sDAI) to spot price (in xDAI), MUST adjust for this premium. Failing to adjust gives a misleading ~17% "divergence" that's actually ~1%.

4. **Pool liquidity is extremely thin**: Even 0.01 WETH (~$20) causes ~26% slippage in the conditional pools. Algebra concentrated liquidity with L = ~487e18.

5. **Gnosisscan verification**: Etherscan V1 API is deprecated. Use Sourcify (`sourcify.enabled: true` in hardhat config) as fallback.

## Proposal Metadata System

### Architecture

On-chain metadata → Subgraph indexer → Frontend reads & filters charts.

### Key Contracts

- **FutarchyProposalMetadata**: Ownable proxy clone. Stores JSON metadata string.
  - `metadata()` — read current JSON
  - `updateExtendedMetadata(string _metadata, string _metadataURI)` — owner-only update
  - Owner = proposal creator EOA (`0x645A3D9208523bbFEE980f7269ac72C61Dd3b552`)

- **ProposalMetadataFactory**: Creates clones via `createProposalMetadata()`
  - Located: `futarchy-web/futarchy-quoter/contracts/futarchyaggregator/`

### KIP-86 Metadata Contract

- Address: `0xe5f219b4d40ef64da565d4782e676d5d8932aadf`
- Found via registry GraphQL: `POST https://api.futarchy.fi/registry/graphql`
  - Query: `proposalentities(where: { proposalAddress: "0xb607..." })`
  - The `id` field IS the metadata contract address

### Metadata JSON Fields (chart-relevant)

- `startCandleUnix` — Unix seconds. Chart filters: `candle.time >= startCandleUnix`. Controls when chart data starts displaying.
- `closeTimestamp` — Unix seconds (auto-converted if < 10^10). Controls chart end boundary.
- `twapStartTimestamp` — When TWAP measurement begins
- `twapDurationHours` — TWAP window (default 24)
- `invertTwapPoolYes` / `invertTwapPoolNo` — Price inversion flags
- `coingecko_ticker` — Spot price source (can be `composite::` for multi-hop)
- `display_*` — Decimal precision settings (e.g., `display_price: 4`)
- `chain` — 1 (mainnet) or 100 (gnosis)
- `snapshot_id` — Linked Snapshot proposal

### Frontend Data Flow

1. `registryAdapter.js` → `fetchProposalMetadataFromRegistry()` → GraphQL query
2. `extractStartCandleFromMetadata()` parses `startCandleUnix` from JSON
3. `useContractConfig.js` hook enriches config with `_registryMetadata`
4. `TripleChart.jsx` line 837-849 and `SubgraphChart.jsx` line 315-322 filter: `d.time >= startCandleUnix`

### How to Update Metadata

```bash
# Using cast (owner wallet required):
cast send 0xe5f219b4d40ef64da565d4782e676d5d8932aadf \
  "updateExtendedMetadata(string,string)" \
  '{"chain":100,"startCandleUnix":UNIX_TIMESTAMP,...}' "" \
  --rpc-url https://rpc.gnosischain.com --private-key $PRIVATE_KEY
```

Or use the SDK script: `futarchy-web/futarchy-complete-sdk/update-metadata.js`

Subgraph re-indexes within ~30-60 seconds after tx confirms.

## SnapshotLinkRegistry

- **Contract**: `0xa6Bc2857906C808bc0041f3A2977F53c6b6b0823` (Gnosis)
- **Owner**: `0xEB2AEC308e7B3340Dea2E89d40187D2637C6c649` (kas.eth, Kelvin)
- **Admins**: deployer (`0x693E3FB46Bb36eE43C702FE94f9463df0691b43d`), signing wallet (`0x645A3D9208523bbFEE980f7269ac72C61Dd3b552`)
- **Admin UI**: https://signer.futarchy.ai/snapshot-link-registry-admin
- **Function**: `upsert(bytes32 snapshotId, uint256 factoryIndex)` — maps Snapshot proposal hash to FutarchyFactory index
- **Read**: `getFutarchyId(bytes32 snapshotId) → (uint256, bool)` and `getSnapshotId(uint256 factoryIndex) → (bytes32, bool)`
- **Required step** in market creation flow — without this, the Snapshot frontend can't find the futarchy market

### Current Links
- GIP-149 (Revoke.cash): factory index 430 ↔ Snapshot `0x4b0b6bb0ba3caf0b407e8bfa21b8cd3bb0e8d5d7175482e32e0b879c23dc8d7c`
- KIP-86 (PNK Cooperative): factory index 427 ↔ Snapshot `0x1ca26f2549861e393aba597a007d48f0652b924c889d9985940f386ae91ac4a5`

### How to find factory index
The FutarchyFactory (`0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345`) has `proposals(uint256) → address`. Binary search from the end to find the index for a given proposal address. As of March 2026, there are ~431 proposals (index 0-430).

## Snapshot Widget (sx-monorepo)

### Arthur's PR
- **PR #1879**: `feat(futarchy): dynamic currency toggle and chart data integration`
  - URL: https://github.com/snapshot-labs/sx-monorepo/pull/1879
  - Author: `arthy-lima-developer` (Arthur Lima)
  - State: OPEN (as of March 2026)
  - Created: 2026-01-27
  - Files: `useFutarchy.ts`, `Chart.vue`, `Futarchy.vue`, `Overview.vue`
  - Features: currency toggle (base vs stable), spot price overlay, volume display

### Related PRs (snapshot-labs/sx-monorepo)
- **PR #1934**: `feat: futarchy page with chart` by bonustrack (Fabien) — OPEN
- **PR #1813**: `feat: add futarchy chart` by bonustrack — OPEN
- **PR #1761**: `chore: enable futarchy widget on gnosis.eth space` by bonustrack — MERGED
- **PR #1644**: `feat: add futarchy proposal widget` by bonustrack — MERGED
- **PR #1650**: `Integrate Futarchy.fi prediction widget into the proposal sidebar` by nicscl (Nicholas) — MERGED
- **PR #1903**: `fix: proposal missing event id on futarchy` by ChaituVR — MERGED

### GIP-149 Arb Bot (Gnosis)
- **Script**: `futarchy-arb/scripts/arb-bot-gnosis-new.js` (liquidity-aware)
- **Contract**: `GnosisFlashArbitrageV4` at `0x0ECD7369cFe4CD2f35b47B3c66e32AaC2016B25a`
- **Key insight**: On Gnosis chain, gas is xDAI (pennies). Don't subtract gas from profit calculation — just use gross profit for execution decisions.
- **Liquidity-aware**: reads pool sqrtPriceX96 + liquidity each scan, sizes trades as fractions of pool depth (0.1%-20%), skips when divergence is insufficient
