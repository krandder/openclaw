# Futarchy TWAP & Pool Operations

## TWAP Calculation

### How It Works
1. Metadata provides `twapStartTimestamp`, `twapDurationHours`, `invertTwapPoolYes`, `invertTwapPoolNo`
2. Frontend calls `pool.getTimepoints([secondsAgo, 0])` on both YES and NO Algebra pools
3. Gets `tickCumulatives` array — difference / time = average tick
4. Price = `1.0001^averageTick`, with optional inversion
5. Compare YES vs NO TWAP spread to determine recommendation

### Key Files
- `futarchy-web/src/components/futarchyFi/marketPage/MarketPageShowcase.jsx` (lines 516-677) — `TwapCountdown` component, `fetchPoolTwap()`, refreshes every 30s
- `futarchy-web/src/adapters/registryAdapter.js` (lines 215-247) — `extractTwapFromMetadata()`
- `futarchy-twap/lib/index.js` (lines 194-434) — production TWAP library: `calculatePoolTwap()`, `calculateTwap()`
- `futarchy-web/scripts/test_twap_calculation.js` — manual test script

### "OLD" Error
- Comes from Algebra's `DataStorageOperator` when `getTimepoints(secondsAgo)` requests older than pool's observation buffer
- Root cause: pool too new, not enough oracle history. Each swap creates one observation.
- Fix in code: `secondsAgo = Math.min(timeSinceStart, twapDurationSeconds)` — caps at actual pool age
- If pool has ZERO observations (no swaps ever), even `secondsAgo=1` fails
- Solution: make regular small trades to build oracle history

### TWAP Window States
- **NOT_STARTED**: `now < twapStartTimestamp` — show countdown
- **ACTIVE**: `now >= twapStartTimestamp && now < twapEnd` — live TWAP, growing window
- **ENDED**: `now >= twapEnd` — locked TWAP, uses full `twapDurationSeconds`

## Algebra Pool Details

### Position Manager
- Gnosis: `0x91fD594c46D8B01E62dBDeBed2401dde01817834` (Swapr V3)
- Uses Algebra-native MintParams (NO `fee` field, unlike Uniswap V3)
- MintParams: `(token0, token1, tickLower, tickUpper, amount0Desired, amount1Desired, amount0Min, amount1Min, recipient, deadline)`
- Full range: tickLower = -887220, tickUpper = 887220
- Function selector: `0x9cc1a283` (without fee), NOT `0x88316456` (with fee)

### Pool Fee Structure (Gnosis chain)
- **Algebra fee scale**: `globalState().fee` is in 1/1,000,000 units (same as Uniswap V3). fee=10000 → 1%, fee=500 → 0.05%.
- Conditional pools (futarchy): **fee=111 → 0.0111%** (nearly zero! previously misread as 1%)
- DXswap PNK/WETH: 0.25% (swapFee=25)
- Honeyswap WETH/WXDAI: 0.30% (hardcoded, no swapFee getter)
- GNO/sDAI Algebra spot: dynamic fee (fee=2552 → 0.2552%)
- Tick spacing: 60 for conditional pools
- **CRITICAL CORRECTION**: We previously reported conditional pool fees as "1.00% (fee=100)". This was WRONG. The fee is in millionths, so fee=100 = 0.01%, fee=111 = 0.0111%. The real cost on conditional pools is PRICE IMPACT from thin liquidity, not swap fees.

### Arb Bot Economics (SPOT_SPLIT direction)
- **Route**: Flash borrow GNO → split → sell YES_GNO+NO_GNO on conditional pools (parallel) → merge sDAI → swap sDAI→GNO on spot → repay
- **Fee breakdown** (0.01 GNO test, thin liquidity ~2.5e18):
  - Conditional pool fees: 0.0111% (negligible)
  - Conditional pool PRICE IMPACT: **3.94%** (the real killer on thin liquidity)
  - Spot swap fee (Swapr direct): 0.2552%
  - Balancer V2 3-hop (sDAI→USDC→WXDAI→GNO): ~0.17%
- **Key insight**: The arb bot WILL work once Safe LP is deployed (massive liquidity reduces price impact to near-zero). On thin seed liquidity it cannot close the gap.
- **Parallel fee**: Split→sell on 2 pools→merge means you pay the fee on EACH leg independently, but since they're parallel and merge at min(), the effective fee rate is the SAME as one pool's fee (not doubled).

### New Gnosis Proposal (0x47c80f...29c2)
- YES_GNO: `0xcBD75765B52c278a61a481E8c79C16D8D9b08Cca`
- NO_GNO: `0x4339E3e5168C9bB2EC6e7Ab66bce64487f2FcaC4`
- YES_sDAI: `0x75C292EB27E33D36B087c84Ad3131197dE03B483`
- NO_sDAI: `0x26853F7B8F70DCe83326A12317B7aEE5a20D0404`
- YES Pool: `0x5Ce6E5Bb8866B30ffbA342A9D988788A4011182F` (token0=YES_sDAI, token1=YES_GNO)
- NO Pool: `0xd78Ea40dC62E763a41dBDAC744005192b57412E6` (token0=NO_sDAI, token1=NO_GNO)
- GNO/sDAI spot pool: `0x80086B6A53249277961c8672F0C22B3f54AC85FB` (token0=GNO, token1=sDAI)
- Spot rate: ~105 sDAI/GNO

### Price Convergence Lessons
- Conditional pool liquidity is ultra-thin — even 0.003 GNO moves price significantly
- Use iterative binary-search approach: sell fraction proportional to `divergence/10`
- Full convergence from ±6% to <0.5% takes 3-5 iterations
- Track both YES_GNO/YES_sDAI and NO_GNO/NO_sDAI — always trade both pools equally
- sDAI wraps WXDAI (ERC4626): `0xaf204776c7245bF4147c2612BF6e5972Ee483701`, asset = WXDAI

### Safe TX Builder Format for LP
- Old example at: `futarchy-fi/business/strategy/full_add_liquidity_gnosis.json`
- Steps: approve GNO → split GNO → approve sDAI → split sDAI → approve conditionals → mint LP
- The Safe TX builder example uses `fee: 500` in MintParams but this is for the Uniswap V3 position manager variant. The Algebra-native version does NOT use fee.
