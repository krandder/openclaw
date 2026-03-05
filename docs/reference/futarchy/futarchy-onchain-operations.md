# Futarchy On-Chain Operations — Knowledge Base

> Detailed technical knowledge for interacting with Futarchy smart contracts on-chain.
> Built from hands-on investigation of Gnosis Chain markets, Feb 27 2026.

## Contract Architecture

### Gnosis Chain Contracts
| Contract | Address | Type |
|----------|---------|------|
| FutarchyFactory | `0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345` | Creates proposal markets |
| FutarchyRouter | `0x7495a583ba85875d59407781b4958ED6e0E1228f` | Split/merge/redeem operations (verified) |
| ConditionalTokens | `0xCeAfDD6bc0bEF976fdCd1112955828E00543c0Ce` | CTF core — holds conditions and payouts |
| NonfungiblePositionManager (Algebra) | `0x91fD594c46D8B01E62dBDeBed2401dde01817834` | Manages LP NFT positions |
| Wrapped1155Factory | `0xD194319D1804C1051DD21Ba1Dc931cA72410B79f` | Wraps CT 1155 tokens to ERC20 |
| RealityProxy | `0xb5786fa17CC3E262d855240a074978C133438e7B` | Resolves proposals via Reality.eth |

### Ethereum Mainnet Contracts
| Contract | Address |
|----------|---------|
| FutarchyFactory | `0xf9369c0F7a84CAc3b7Ef78c837cF7313309D3678` |
| FutarchyProposal impl | `0x0956b70AC0Eca45DB9661a1cEE96B2e7062d8a1C` |
| FutarchyRealityProxy | `0xa638F22cDD13013494971b0e1325718AA45280dc` |
| FutarchyRouter | `0xAc9Bf8EbA6Bd31f8E8c76f8E8B2AAd0BD93f98Dc` |

## FutarchyProposal Contract

Each proposal is an **EIP-1167 minimal proxy** (45 bytes) pointing to the FutarchyProposal implementation.

### Key View Functions
```
conditionId() → bytes32       // The CTF condition ID
questionId() → bytes32        // Reality.eth question ID
collateralToken1() → address  // First collateral (e.g., GNO)
collateralToken2() → address  // Second collateral (e.g., sDAI)
numOutcomes() → uint256       // Always 4 (YES_C1, NO_C1, YES_C2, NO_C2)
wrappedOutcome(index) → (address token, bytes data)
  // index 0 = YES for collateralToken1
  // index 1 = NO for collateralToken1
  // index 2 = YES for collateralToken2
  // index 3 = NO for collateralToken2
marketName() → string
realityProxy() → address
resolve()                     // Triggers resolution via RealityProxy
```

### How to read a proposal with cast
```bash
export ETH_RPC_URL="https://rpc.gnosis.gateway.fm"
PROPOSAL="0x45e1064348fD8A407D6D1F59Fc64B05F633b28FC"
cast call $PROPOSAL "conditionId()(bytes32)"
cast call $PROPOSAL "wrappedOutcome(uint256)(address,bytes)" 0  # YES_collateral1
```

## Condition Resolution

### How to check if a condition is resolved
```bash
CT="0xCeAfDD6bc0bEF976fdCd1112955828E00543c0Ce"
CONDITION_ID="0x..."
cast call $CT "payoutDenominator(bytes32)(uint256)" $CONDITION_ID
# If > 0, condition is resolved
cast call $CT "payoutNumerators(bytes32,uint256)(uint256)" $CONDITION_ID 0  # YES payout
cast call $CT "payoutNumerators(bytes32,uint256)(uint256)" $CONDITION_ID 1  # NO payout
```

### Resolution flow
1. Reality.eth question gets answered and finalized
2. `RealityProxy.resolve(proposal)` is called → calls `ConditionalTokens.reportPayouts()`
3. Once `payoutDenominator > 0`, positions can be redeemed

### Payout interpretation
- Binary market: `payoutNumerators = [1, 0]` → YES wins (full value), NO = 0
- Binary market: `payoutNumerators = [0, 1]` → NO wins
- If `payoutDenominator = 0` → not resolved yet

## Token Operations

### Redeeming (after resolution)
```
Router.redeemProposal(proposal, amount1, amount2)
  - amount1: amount of winning YES/NO tokens for collateralToken1
  - amount2: amount of winning YES/NO tokens for collateralToken2
  - REQUIRES: ERC20 approve(router, amount) on wrapped tokens FIRST
  - Reverts with "ERC20: transfer amount exceeds allowance" without approval
```

### Merging (works anytime, needs equal YES+NO)
```
Router.mergePositions(proposal, collateralToken, amount)
  - Burns equal YES + NO tokens, returns collateral
  - Works regardless of resolution state
  - Use when you hold equal amounts of both sides
```

### Splitting (creates YES+NO from collateral)
```
Router.splitPosition(proposal, collateralToken, amount)
  - Takes collateral, mints equal YES + NO wrapped tokens
```

### Redeem vs Merge Decision Tree
- Condition resolved? → Use `redeemProposal` (simpler, only need winning tokens)
- Condition NOT resolved? → Use `mergePositions` (need equal YES + NO)
- Have more winning than losing? → Merge what you can, redeem the rest

## LP Position Management (Algebra/Swapr V3)

### Reading LP position
```bash
NFPM="0x91fD594c46D8B01E62dBDeBed2401dde01817834"
cast call $NFPM "positions(uint256)(uint96,address,address,address,int24,int24,uint128,uint256,uint256,uint128,uint128)" $TOKEN_ID
# Returns: nonce, operator, token0, token1, tickLower, tickUpper, liquidity, ...
```

### Removing liquidity (Safe TX Builder format)
1. `decreaseLiquidity(params)` → remove liquidity from position
   - params: `[tokenId, liquidity, amount0Min, amount1Min, deadline]`
   - Set slippage via amount0Min/amount1Min (use 2% from estimated amounts)
   - deadline: use far future (1999999999)
2. `collect(params)` → collect removed tokens to Safe
   - params: `[tokenId, recipient, amount0Max, amount1Max]`
   - Use max uint128 for amounts to collect everything

### Estimating LP removal output
- Check historical similar-liquidity removals for proportional estimates
- Or use pool's current sqrtPriceX96 to calculate exact amounts
- The 2% slippage buffer is safe for low-volume pools

## Safe Transaction Builder JSON Format

```json
{
  "version": "1.0",
  "chainId": "100",
  "createdAt": 1740674400000,
  "meta": {
    "name": "batch-name",
    "description": "Description",
    "txBuilderVersion": "1.18.3",
    "createdFromSafeAddress": "0x...",
    "createdFromOwnerAddress": ""
  },
  "transactions": [
    {
      "to": "0x...",
      "value": "0",
      "data": null,
      "contractMethod": {
        "inputs": [...],
        "name": "functionName",
        "payable": false
      },
      "contractInputsValues": {
        "param1": "value1"
      }
    }
  ]
}
```

**Key notes:**
- Tuple params use JSON array string: `"[val1, \"val2\", val3]"`
- Max uint256 for approvals: `"115792089237316195423570985008687907853269984665640564039457584007913129639935"`
- Max uint128 for collect: `"340282366920938463463374607431768211455"`

## Tenderly Simulation

- Account: `azsantosk`, project: `project`, token in `infra/secrets/env/secrets.env`
- API: `https://api.tenderly.co/api/v1/account/azsantosk/project/project/simulate`
- **LIMITATION:** Simulating Safe transactions via API doesn't work well — the NFPM's `_isApprovedOrOwner` check fails because Tenderly runs the Safe contract code rather than treating it as a simple EOA caller
- **Workaround:** Use Safe UI's built-in Tenderly simulation (it properly simulates via execTransaction)
- For non-Safe simulations, API works fine with `save: true, save_if_fails: true`

## Creating Proposals (FutarchyFactory.createProposal)

### Function Signature
```
createProposal((string marketName, address collateralToken1, address collateralToken2, string category, string lang, uint256 minBond, uint32 openingTime))
```

### Parameter Reference (from GIP-149 decoded tx)
- **marketName**: The full question text. Uses Unicode smart quotes (\u201c \u201d), NOT straight quotes.
- **collateralToken1**: Company/governance token (e.g., GNO)
- **collateralToken2**: Currency/base token (e.g., sDAI)
- **category**: `"crypto"` (not "governance" — this is the Reality.eth category)
- **lang**: `"en"`
- **minBond**: `1000000000000000000` (1e18 = 1 token unit)
- **openingTime**: Unix timestamp (uint32) — when Reality.eth question opens for answers. Must be AFTER the Snapshot vote ends.

### Timing Design
- **openingTime** should be set AFTER the Snapshot vote ends so the result is known before anyone can answer
- The market name text should state a resolution deadline that's between the Snapshot vote end and the openingTime
- Example: Vote ends 12:30 PM → Market text says "1:00 PM" → openingTime = 1:30 PM

### How encodedQuestion is built
The factory builds the Reality.eth encoded question from the marketName + choices + category + lang:
```
"{marketName}\u241f\"Yes\",\"No\"\u241fcrypto\u241fen"
```
(\u241f = Unicode SYMBOL FOR UNIT SEPARATOR)

### Event emitted
`NewProposal(address indexed proposal, string marketName, bytes32 conditionId, bytes32 questionId)`
Signature: `0xd05f26c1ddded17cf93f419cafa17cd29e4447ac6a070f6ad5150012a4dfaec0`

### Gas
~1.4M gas on Gnosis Chain (from actual tx). SDK suggests 5M gas limit as safe upper bound.

### Important: Proposals are created from EOA, not Safe
GIP-149 was created from `0x645A3D9208523bbFEE980f7269ac72C61Dd3b552`, not the Safe multisig. Factory is permissionless.

### Correct way to create proposals
Use the **futarchy-complete-sdk MCP server** at `futarchy-web/futarchy-complete-sdk/mcp-server.js`.
- Tool: `create_actual_proposal` — deploys the proposal contract on-chain
- Tool: `add_proposal_metadata` — links proposal to an org with display metadata
- Tool: `remove_proposal` — removes a proposal from an org by index
- Tool: `get_proposal_details` — fetches full proposal data from subgraphs
- Tool: `get_organizations` — lists all orgs in the aggregator
- Requires: `PRIVATE_KEY` and `RPC_URL` env vars (`.env` file in SDK dir)
- Arthur has the `.env` set up on his machine; the signing key is for `0x645A3D...b552`
- Do NOT try to create proposals via Safe TX Builder — the tuple encoding with special characters is fragile.

### Full workflow for creating a market (from Arthur's GIP-149 session)
1. `create_actual_proposal` — deploys proposal contract + wraps conditional tokens (does NOT create pools)
2. `add_proposal_metadata` — links to org with metadata JSON (displayNameQuestion, displayNameEvent, description, closeTimestamp, display_* fields)
3. Optionally `remove_proposal` to clean up old/wrong proposals from the org
4. **Create Algebra pools** — pools for YES and NO token pairs must be created separately (SDK has `setupFutarchyPoolsAuto` or manual pool creation)
5. **Add liquidity** — split collateral into YES/NO tokens, then mint LP positions in the pools

### Metadata JSON structure (from GIP-149)
```json
{
  "displayNameQuestion": "What will the impact on GNO price be",
  "displayNameEvent": "if GIP-149 is approved?",
  "description": "Will GIP-149 (...) be approved (\"Yes\") or rejected (\"No\") by GnosisDAO? If the proposal is not approved by Mar 5, 2026 - 12:30 PM (UTC), results as (\"No\").",
  "closeTimestamp": 1772713800,
  "display_main": 1,
  "display_price": 4,
  "display_amount": 6,
  "display_balance": 4,
  "display_default": 4,
  "display_swapPrice": 4,
  "display_percentage": 1,
  "display_smallNumbers": 8
}
```

### Gnosis DAO Organization
- **Org address:** `0x3Fd2e8E71f75eED4b5c507706c413E33e0661bBf`
- Contains: GIP-145, GIP-149 (corrected)

### Smart quotes in market names
Market names on-chain use Unicode smart quotes: \u201c (left) and \u201d (right), NOT straight ASCII quotes. The SDK handles this correctly.

## Useful RPC Endpoints
- Gnosis: `https://rpc.gnosis.gateway.fm`
- Blockscout API: `https://gnosis.blockscout.com/api/v2/`
- Safe TX API doesn't work reliably for filtered queries

## GIP-145 Market Reference Data

**Proposal:** `0x45e1064348fD8A407D6D1F59Fc64B05F633b28FC`
**conditionId:** `0xf3a4bd711370dbcb82ec9b91d111041925a62333faa9cad9f614658d76136163`
**questionId:** `0x863e0e201fc7cd3d8810a5ad574484d9b1f0e9ac673d0a8764352f212a1e042d`
**Resolution:** YES won (`payoutNumerators = [1, 0]`)
**collateralToken1 (GNO):** `0x9C58BAcC331c9aa871AFD802DB6379a98e80CEdb`
**collateralToken2 (sDAI):** `0xaf204776c7245bF4147c2612BF6e5972Ee483701`

| Outcome | Token Address | Name |
|---------|---------------|------|
| YES_GNO (index 0) | `0x79832Bef85287634fD4a910d6Cb4A092e76BDdA2` | Redeemable |
| NO_GNO (index 1) | `0xF44d9b29516B27f8D7e7525754bc41096cEeAb16` | Worthless |
| YES_sDAI (index 2) | `0xe014cAACdF6BA9f3793aF6b356872faf02371208` | Redeemable |
| NO_sDAI (index 3) | `0xC1E894e6423d20791deD8A3F292557564Ce8d24B` | Worthless |

**YES pool:** `0xF8346e622557763a62Cc981187D084695Ee296c3`
**NO pool:** `0x76f78EC457c1B14bCf972F16EaE44c7aa21d578f`

## GIP-149 Market Reference Data (Revoke.cash)

**Snapshot proposal:** `0x4b0b6bb0ba3caf0b407e8bfa21b8cd3bb0e8d5d7175482e32e0b879c23dc8d7c`
**Snapshot vote ends:** Mar 5, 2026 12:30 PM UTC (unix: `1772713828`)
**Snapshot space:** `gnosis.eth`

### Corrected proposal (ACTIVE)
- **Address:** `0x47c80f5f701ebc5f25cab64e660f0577890729c2`
- **Created by:** Arthur via MCP `create_actual_proposal` tool
- **Tx:** `0xd94bbb23f7c7889659ad444dff21712954c74442561ca37468c930ad0dc76057` (block 44899656)
- **openingTime:** `1772713800` (Mar 5, 2026 12:30 PM UTC)
- **Market name:** `...approved by Mar 5, 2026 - 12:30 PM (UTC)...` (corrected from AM)
- **Linked to Gnosis DAO org:** `0x3Fd2e8E71f75eED4b5c507706c413E33e0661bBf`
- **Metadata closeTimestamp:** `1772713800`

### Old proposals (WRONG — "12:30 AM", removed from org)
- `0xb97d2a06d7f95b4ffe4b1d4359226b036efe3c90` (block 44880392)
- `0xbeb193a8d0b5503826dd030bdcbd8ac7688bccd7` (block 44880477)
- These shared conditionId `0x7c33fbdfc41ec0fa3eec979b1815ff53148b0d06467c7c3fea975636e83f6e8a`

### Collaterals
- GNO: `0x9C58BAcC331c9aa871AFD802DB6379a98e80CEdb`
- sDAI: `0xaf204776c7245bF4147c2612BF6e5972Ee483701`

### Wrapped tokens (new conditionId — different from old proposals)
| Outcome | Token Address |
|---------|---------------|
| YES_GNO (index 0) | `0xcBD75765B52c278a61a481E8c79C16D8D9b08Cca` |
| NO_GNO (index 1) | `0x4339E3e5168C9bB2EC6e7Ab66bce64487f2FcaC4` |
| YES_sDAI (index 2) | `0x75C292EB27E33D36B087c84Ad3131197dE03B483` |
| NO_sDAI (index 3) | `0x26853F7B8F70DCe83326A12317B7aEE5a20D0404` |

**conditionId:** `0x31ab668525d6a063abbc343da460a3dbfcd5829fee66230c1c6580a23f45f775`
**questionId:** `0x484b201591131cac9519935d9457a50a90f93e29166abe82d64080c6ea17a3bc`

### Pools (ACTIVE — seeded Mar 1, 2026)
| Pool | Address | token0 | token1 |
|------|---------|--------|--------|
| YES | `0x5Ce6E5Bb8866B30ffbA342A9D988788A4011182F` | YES_sDAI | YES_GNO |
| NO | `0xd78Ea40dC62E763a41dBDAC744005192b57412E6` | NO_sDAI | NO_GNO |

Seeded with ~0.25 GNO + ~26 sDAI per pool from burner wallet. Prices converged to <0.5% of spot.
Safe TX batch (`futarchy-arb/safe-tx/add_liquidity_gip149.json`) prepared to add 654 GNO + 63,535 sDAI as full-range LP. Awaiting 2/3 Safe signatures.

## Valuing Futarchy Pool Liquidity

**Critical rule: YES and NO pools are mutually exclusive outcomes. Do NOT sum their values.**

- A proposal's YES pool tokens (YES_PNK, YES_sDAI) are only worth something if YES wins.
- A proposal's NO pool tokens (NO_PNK, NO_sDAI) are only worth something if NO wins.
- Only one outcome wins, so the total real liquidity available = value of ONE pool, not both.
- Example: if YES pool has ~$47 in PNK + ~$47 in sDAI, and NO pool has the same, the total liquidity is ~$95 (not $190), because one side will be worthless.

## KIP-86 Market Reference Data

**Proposal:** `0xb607bd7c7201e966e6a150cd6ef1d08db55cad5d`
**Org:** Kleros DAO (`0xaab097ead5c2db1ca7b1e5034224a2118edabe36`)
**Market question:** "Will KIP-86 (Exclude PNK held by the Kleros Cooperative from KIP-66) be approved ('Yes') or rejected ('No') by Kleros Governance? If proposal is not approved by the end of March 2026, results as ('No')."
**Collaterals:** PNK (`0x37b60f4E9A31A64cCc0024dce7D0fD07eAA0F7B3`) + sDAI
**conditionId:** `0x08490632da00dd30163d84bbf6ca473bf0bc25d8425604495bc841fe387150ef`
**Resolution:** Not resolved (payoutDenominator = 0)
**Deadline:** End of March 2026

### Pools (active but thin ~$95 total liquidity)
| Pool | Address | Tokens |
|------|---------|--------|
| YES | `0x1e3174fc4a1f5bdc995acb38b83c9b9040f14b2d` | YES_PNK / YES_sDAI |
| NO | `0xdfca9e6d1f557244cc4ec5871e975c7e0632b4a2` | NO_PNK / NO_sDAI |

### Wrapped tokens
| Outcome | Address |
|---------|---------|
| YES_PNK | `0x0d1e28eb73fD16fFf58c3E43560f3BcC54BeAd30` |
| NO_PNK | `0x158239b3dBb51db9E14f873D3b314BB0EceEc627` |
| YES_sDAI | `0xD08AFfE7843Ac7D278E13504c9740852E6dA74E8` |
| NO_sDAI | `0xFeD640371EA2b06Cc65308D89eC3727487a70B4F` |

### Frontend status (checked Feb 27, 2026)
- **Accessible via dynamic route**: `https://app.futarchy.fi/market?proposalId=0xb607bd7c7201e966e6a150cd6ef1d08db55cad5d`
- The `/market?proposalId=` route works for ANY proposal (dynamic, uses `MarketPageShowcase`)
- The `/markets/[address]` routes are static/SEO-optimized, only for markets in `src/config/markets.js`
- KIP-86 is NOT in the static config but IS accessible via the dynamic route
- "Add Liquidity" button opens modal linking to Swapr V3 with correct pool addresses
- Liquidity provision person: **Clement** (Kleros markets)

### Duplicate KIP-86
A second KIP-86 proposal exists at `0xe7f5f349a44ffb7222dff6c308233f226c901df5` in org `0xcb9b0aef...` ("Kleros Dao" — note different org from "Kleros DAO"). Has no pools. Appears to be a duplicate.

## Arbitrage Bots

### Active repos (in order of relevance)
1. **futarchy-arb** (`/home/ubuntu/repos/futarchy-fi/futarchy-arb/`) — **THE WAY TO GO**
   - Flash loan arbitrage via Balancer V2 → Swapr → Futarchy merge/split
   - Atomic execution (single tx, no capital needed)
   - **V4 Permissionless contract: `0x0ECD7369cFe4CD2f35b47B3c66e32AaC2016B25a`** (Gnosis Chain)
   - Arb types: BALANCER_TO_SWAPR, SWAPR_TO_BALANCER, FUTARCHY_MERGE, FUTARCHY_SPLIT
   - Solidity + TypeScript/Hardhat
   - Last commit: Feb 2026

2. **futarchy-arbitrage** (`/home/ubuntu/repos/futarchy-fi/futarchy-arbitrage/`) — Legacy Python bot
   - EOA sequential trades + EIP-7702 atomic variant
   - Python, managed by futarchy-services bot_manager
   - Last commit: Oct 2025

3. **futarchy-bots** (`/home/ubuntu/repos/futarchy-fi/futarchy-bots/`) — Trading tools
   - Price impact calculator, buy/sell GNO, LP management
   - Python, EOA sequential

### Legacy (ignore)
- **client-bots** — TickSpread market maker (Oct 2024)
- **trading_bots** — CoW Swap + FTX market maker (Sep 2024)
- **watcher** — Kafka price monitoring (Oct 2024)

### Management layer
- **futarchy-services** (`/home/ubuntu/repos/futarchy-fi/futarchy-services/`) — bot manager API, spawns bots via screen sessions, state in Supabase

### Key decision: Use futarchy-arb (smart contract flash loan approach)
- Permissionless V4 contract — anyone can call
- No upfront capital needed (flash loans)
- Atomic — no partial execution risk
- Needs to be activated/called for each new market's pools
- **Only works for GNO/sDAI markets** (hardcoded collateral check in contract)

### Deployed contracts
| Network | Contract | Address | Collaterals | Bot Script |
|---------|----------|---------|-------------|------------|
| Gnosis | GnosisFlashArbitrageV4 | `0xe0545480aab67bc855806b1f64486f5c77f08ecc` | GNO/sDAI | `arb-bot.js` |
| Ethereum | AaveFlashArbitrageV6 | `0xBc69Db11D5Eb837926E8f5Bb6Dd20069193919AE` | AAVE/GHO | `arb-bot-aave-v6.js` |
| Ethereum | VLRFlashArbitrageV3 | `0xe0A988Ccb9b65036Bc7C6E307De6e5518a0F3B62` | VLR/USDS | `arb-bot-vlr.js` |

### Multi-token support gap — NO PNK arb contract exists
- V4 contract (`GnosisFlashArbitrageV4.sol` line 228) validates `collateralToken1 == gnoToken && collateralToken2 == sdaiToken`
- **Kleros (PNK/sDAI) markets have NO arb bot support**
- Each contract is hardcoded to specific collateral pairs — not generalized

### PNK/sDAI liquidity on Gnosis (researched Feb 28, 2026)
- **No direct PNK/sDAI pools** anywhere (Swapr V3, Balancer, SushiSwap, Honeyswap = empty/dust)
- **Best route: PNK ↔ WETH ↔ sDAI (2-hop)**
  - PNK/WETH: Swapr V2 DXswap pair `0x2613Cb099C12CECb1bd290Fd0eF6833949374165` — 6.18M PNK + 34.93 WETH (~$175k TVL)
  - WETH/sDAI: Multiple deep pools (Balancer, Swapr)
- CowSwap can route: 10k PNK → 88 sDAI, 100k → 870 sDAI (1% slip), 1M → 7.6k sDAI (14% slip)
- Paraswap: Cannot route PNK at all on Gnosis
- **For arb contract**: Flash borrow WETH from Balancer → swap WETH→PNK on Swapr V2 → split/merge → swap PNK→WETH → repay
- ~$1-2k max trade size before slippage eats profits (sufficient for arb)

### For new proposals: arb bots need to be turned on
This is a step in the proposal creation workflow that must not be forgotten. After pools are created and liquidity added, the arb bot needs to be configured to monitor the new pools.

## Frontend Liquidity UX (as of Feb 2026)

- **Trading (swap)**: Fully in-app via `ShowcaseSwapComponent.jsx`
- **Token splitting** (collateral → YES/NO): Available in-app
- **Add Liquidity**: "Add Liquidity" button opens a modal (`AddLiquidityModal.jsx`) that links to external DEX:
  - Gnosis Chain → Swapr V3 (`v3.swapr.eth.limo`)
  - Ethereum → Uniswap V3 (`app.uniswap.org`)
- **Full LP flow for a user**: Split collateral in-app → go to external DEX → add LP
- **Two route types**:
  - `/market?proposalId=<addr>` — dynamic, works for ANY proposal
  - `/markets/<addr>` — static/SEO-optimized, only for markets in `src/config/markets.js`
- **SEO generator**: `scripts/generate-seo.mjs` builds the static markets config

## GIP-145 Recovery — Lessons Learned (Feb 27, 2026)

### What we did
1. Removed LP from NFT #3891 (decreaseLiquidity + collect) — Safe TX Builder batch
2. Redeemed ALL YES tokens (approve + redeemProposal) — separate batch after checking exact balances

### Key lessons
- **Split LP removal and redeem into separate transactions.** Predicting post-LP token amounts is unreliable because pool price shifts constantly. The combined batch failed twice.
- **First failure (slippage):** Pool price shifted between JSON creation and Safe simulation. 2% slippage was too tight. Fixed by using 5% slippage.
- **Second failure (balance):** redeemProposal amounts were estimated from LP math, but actual output was less. "ERC20: transfer amount exceeds balance" at the Wrapped1155 contract.
- **Correct approach:** Execute LP removal first, then read exact `balanceOf` on-chain, then build redeem batch with those exact numbers. Zero estimation, zero guesswork.
- **Safe balances after full recovery:** ~1,231.61 GNO + ~63,535.32 sDAI (from Martin's original $250k deposit)

### Gnosis Safe (Martin's / GIP-145)
- **Address:** `0x63f539CA3D8dad592c7050D205cdf079AfF830f6` (Gnosis Chain, chainId 100)
- **Signers:** Kelvin + Nicholas + Martin (2/3 threshold)
- **Purpose:** GIP-145 mandate — provide liquidity for Gnosis DAO futarchy markets

### Velora Safe
- **Address:** `0xB580be7E5EDDd2fb5798859a45742337cb2b3851` (Ethereum Mainnet, chainId 1)
- **Signers:** Kelvin + Citizen42 + Nix
- **Purpose:** Velora markets. Has old LP positions that need liquidity removed.
- Kelvin coordinates signing — he tells the others when to sign.
