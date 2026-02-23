# T373 — FAOSale Dashboard: Contract/State Inventory on Gnosis

Date: 2026-02-23 (UTC)
Task: T373
Chain: Gnosis (chainId 100)
RPC: `https://rpc.gnosischain.com`

---

## 1. Deployed Contract Addresses (Current — 2026-02-13 deployment)

Source: `/home/ubuntu/fao/.local/cycle-1-2-2026-02-13.json`, `liquidity-stack-2026-02-13.json`

| Contract | Address | Role |
|----------|---------|------|
| **FAOToken** | `0x9494C281a02c9ae5f72b224B514793ad2DD8cA17` | ERC20 governance token |
| **FAOSale** | `0x38FF65E8839B581b5ad12383d93206AFcF38D4b2` | Token sale + ragequit + treasury |
| **FutarchyLiquidityManager** | `0x9D7692738a4d323338b9007d65d7F79e013B3476` | LP management (fLP shares) |
| **FutarchyOfficialProposalSource** | `0x638A32b9EF2588CEcDf148135899Acc882aA1CC2` | Official proposal registry |
| SwaprAlgebraLiquidityAdapter (Spot) | `0x2e23a85285Bb191Be2bf7b74a8c180E25CA71759` | Spot pool adapter |
| SwaprAlgebraLiquidityAdapter (Conditional) | `0x0391d105ebA5B899f097364a4a620a751fa8e133` | Conditional pool adapter |
| Collateral (WXDAI) | `0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d` | Wrapped xDAI |

### Active Proposal (Futarchy Market)

| Item | Value |
|------|-------|
| Proposal address | `0x81829a8ee62D306e3fD9D5b79D02C7624437BE37` |
| Proposal ID | `424` |
| YES Pool | `0x8719E1A9EDa54687AB6C5Fd6d0FBcD127557d601` |
| NO Pool | `0xa85c72f5f87483B1327D437C7E39A4F1B0691B8C` |
| YES_FAO token | `0x2F623D42110b2d2ec2EA5379fCc8F38e7E53Dcf5` |
| NO_FAO token | `0x3D8050821807BaE23C2aFfF1afA7ba5e27Df2123` |
| YES_WXDAI token | `0x2B23278c303B8F1e391f541861647F04B5663cA5` |
| NO_WXDAI token | `0x25ae7c2A7790CcD5AC199e5104E02a1a92fb8CB7` |

### Legacy / Stale Addresses (DO NOT USE for dashboard v1)

| Set | FAOToken | FAOSale | Source |
|-----|----------|---------|--------|
| README "Old Version" | `0xb222e2a6E065c2559a74168eeAbA298af91b84B9` | `0x460915528ce37EC66A26b98b791Db512BC62DC17` | `fao/README.md` |
| Dashboard snapshot | `0x19c85acb4ca0ff6fed5f8d7b376bfbb37a2d67e9` | `0x3f3ab07ad792bb89dff7528d1cef78372b0d8b93` | `data/task-dashboard/faosale_snapshot.json` |

**Critical note:** The existing `faosale_snapshot.json` points to stale addresses. All RPC calls revert with "FAOSale: fallback not allowed." Dashboard v1 must use the 2026-02-13 addresses above.

---

## 2. Dashboard v1 — Required On-Chain Fields

### 2.1 FAOToken (`0x9494...cA17`)

**Read methods for dashboard:**

| Method | Signature | Returns | Dashboard use |
|--------|-----------|---------|---------------|
| `name()` | `0x06fdde03` | `string` | Token metadata |
| `symbol()` | `0x95d89b41` | `string` | Token metadata |
| `decimals()` | `0x313ce567` | `uint8` | Amount formatting (18) |
| `totalSupply()` | `0x18160ddd` | `uint256` | Total FAO in existence |
| `balanceOf(address)` | `0x70a08231` | `uint256` | Holdings for: Sale contract, LiquidityManager, any watched address |

**Events to index:**

| Event | Signature | Dashboard use |
|-------|-----------|---------------|
| `Transfer(address indexed, address indexed, uint256)` | `0xddf252ad...` | Token flow tracking, purchase/ragequit detection |

### 2.2 FAOSale (`0x38FF...D4b2`)

**Read methods for dashboard — sale parameters (immutable/constant):**

| Method | Signature | Returns | Dashboard use |
|--------|-----------|---------|---------------|
| `TOKEN()` | `0x82bfefc8` | `address` | Verify linked FAOToken |
| `INITIAL_PRICE_WEI_PER_TOKEN()` | — | `uint256` | Starting price display |
| `MIN_INITIAL_PHASE_SOLD()` | — | `uint256` | Phase threshold |
| `INITIAL_PHASE_DURATION()` | — | `uint256` | Phase duration (seconds) |

**Read methods for dashboard — live state:**

| Method | Signature | Returns | Dashboard use |
|--------|-----------|---------|---------------|
| `saleStart()` | — | `uint256` | When sale started (timestamp) |
| `initialPhaseEnd()` | — | `uint256` | When initial phase ends (timestamp) |
| `initialPhaseFinalized()` | — | `bool` | Whether initial phase is done |
| `initialTokensSold()` | — | `uint256` | Tokens sold in initial phase |
| `initialNetSale()` | — | `uint256` | Net initial sale amount |
| `totalCurveTokensSold()` | — | `uint256` | Tokens sold via bonding curve |
| `initialFundsRaised()` | — | `uint256` | Funds raised in initial phase |
| `totalCurveFundsRaised()` | — | `uint256` | Funds raised via bonding curve |
| `longTargetReachedAt()` | — | `uint256` | Timestamp when LONG_TARGET hit |

**Read methods for dashboard — computed views:**

| Method | Signature | Returns | Dashboard use |
|--------|-----------|---------|---------------|
| `totalSaleTokens()` | — | `uint256` | Total tokens allocated to sale |
| `bondingCurveSaleTokens()` | — | `uint256` | Tokens in bonding curve allocation |
| `totalAmountRaised()` | — | `uint256` | Total ETH/xDAI raised |
| `currentPriceWeiPerToken()` | — | `uint256` | Current bonding curve price |
| `initialPhaseEndTime()` | — | `uint256` | Computed end time |
| `ragequitTokensLength()` | — | `uint256` | Number of ragequit-eligible tokens |

**Read methods — admin/config:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `admin()` | `address` | Display admin |
| `incentiveContract()` | `address` | Display linked incentive |
| `insiderVestingContract()` | `address` | Display linked vesting |

**Events to index:**

| Event | Parameters | Dashboard use |
|-------|------------|---------------|
| `SaleStarted(uint256, uint256)` | startTime, initialPhaseEnd | Sale lifecycle |
| `Purchase(address indexed, uint256, uint256)` | buyer, numTokens, costWei | Purchase history, volume tracking |
| `Ragequit(address indexed, uint256, uint256)` | user, faoBurned, ethReturned | Ragequit tracking |
| `LiquidityManagerSeeded(address indexed, uint256, uint256)` | manager, faoAmount, nativeAmount | Initial LP seeding |
| `RagequitTokenAdded(address indexed)` | token | Config changes |
| `AdminUpdated(address indexed, address indexed)` | old, new | Governance |

### 2.3 FutarchyLiquidityManager (`0x9D76...3476`)

**Read methods — state:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `initializedFromSale()` | `bool` | Whether LP was initialized |
| `inConditionalMode()` | `bool` | Current mode (spot vs conditional) |
| `emergencyExitExecuted()` | `bool` | Emergency exit status |
| `activeProposalId()` | `uint256` | Current active proposal ID |
| `activeProposal()` | `address` | Active proposal address |
| `spotLiquidity()` | `uint128` | Current spot liquidity |
| `conditionalLiquidity()` | `uint128` | Current conditional liquidity |
| `conditionalYesLiquidity()` | `uint128` | YES conditional liquidity |
| `conditionalNoLiquidity()` | `uint128` | NO conditional liquidity |
| `emergencyExitArmedAt()` | `uint256` | Emergency arm timestamp |

**Read methods — computed views:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `totalManagedLiquidity()` | `uint256` | Total liquidity under management |
| `emergencyExitReady()` | `bool` | Whether exit can execute |
| `previewLiquidityMigration()` | `uint128` | Preview of migration amount |
| `totalSupply()` | `uint256` | Total fLP shares |
| `balanceOf(address)` | `uint256` | fLP share holdings |

**Read methods — conditional token refs:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `activeYesCompanyToken()` | `address` | YES_FAO token addr |
| `activeNoCompanyToken()` | `address` | NO_FAO token addr |
| `activeYesCurrencyToken()` | `address` | YES_WXDAI token addr |
| `activeNoCurrencyToken()` | `address` | NO_WXDAI token addr |

**Read methods — immutable config:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `FAO_TOKEN()` | `address` | Verify linked token |
| `WRAPPED_NATIVE()` | `address` | Collateral ref |
| `SALE()` | `address` | Linked sale |
| `SPOT_ADAPTER()` | `address` | Spot adapter |
| `CONDITIONAL_ADAPTER()` | `address` | Conditional adapter |
| `PROPOSAL_SOURCE()` | `address` | Proposal source |
| `FAO_IS_TOKEN0()` | `bool` | Token ordering in pools |
| `owner()` | `address` | Current owner |

**Events to index:**

| Event | Parameters | Dashboard use |
|-------|------------|---------------|
| `InitializedFromSale(uint256, uint256, uint128)` | fao, native, spotLiq | Initialization tracking |
| `SpotDeposited(address, uint256, uint256, uint128, uint256)` | sender, fao, native, liq, shares | Deposit history |
| `SharesRedeemed(address, address, uint256, uint128, uint128, uint256, uint256)` | owner, recipient, shares, spotLiq, condLiq, fao, collateral | Redemption history |
| `LiquidityMigratedToConditional(uint256, uint128, uint128)` | proposalId, spotRemoved, condAdded | Mode transition |
| `LiquidityMigratedBackToSpot(uint256, uint128, uint128)` | proposalId, condRemoved, spotAdded | Mode transition |
| `EmergencyExitArmed(uint256, uint256)` | armedAt, executableAt | Safety alert |
| `EmergencyExitExecuted(uint128, uint128, uint256, uint256, uint256)` | — | Safety alert |
| `Compounded(bool, uint128)` | conditionalMode, liqAdded | Yield tracking |

### 2.4 FutarchyOfficialProposalSource (`0x638A...1CC2`)

**Read methods:**

| Method | Returns | Dashboard use |
|--------|---------|---------------|
| `officialProposal()` | `(uint256 proposalId, address creator, bool exists, bool settled, ...)` | Current proposal state |
| `officialProposalExtended()` | `OfficialProposalData` (full struct) | Extended proposal data |
| `officialProposer()` | `address` | Authorized proposer |
| `settlementOracle()` | `address` | Settlement oracle |
| `owner()` | `address` | Owner |

**Events to index:**

| Event | Dashboard use |
|-------|---------------|
| `OfficialProposalSet(uint256, address, address)` | New proposal tracking |
| `OfficialProposalCleared()` | Proposal lifecycle |
| `OfficialProposalManualSettlementUpdated(bool)` | Settlement state changes |

---

## 3. Dashboard v1 — Recommended Field Groups

### Group A: Token Overview (poll every ~60s)
- `FAOToken.totalSupply()` — total FAO
- `FAOToken.balanceOf(FAOSale)` — tokens held by sale
- `FAOToken.balanceOf(LiquidityManager)` — tokens in LP
- `FAOSale.currentPriceWeiPerToken()` — current price
- `FAOSale.totalAmountRaised()` — total raised

### Group B: Sale State (poll every ~60s)
- `FAOSale.saleStart()` — start timestamp
- `FAOSale.initialPhaseEnd()` — initial phase end
- `FAOSale.initialPhaseFinalized()` — finalized flag
- `FAOSale.initialTokensSold()` — initial phase tokens
- `FAOSale.totalCurveTokensSold()` — curve phase tokens
- `FAOSale.initialFundsRaised()` — initial funds
- `FAOSale.totalCurveFundsRaised()` — curve funds
- `FAOSale.totalSaleTokens()` — allocation cap
- `FAOSale.longTargetReachedAt()` — LONG_TARGET timestamp

### Group C: Liquidity State (poll every ~60s)
- `LiquidityManager.inConditionalMode()` — mode
- `LiquidityManager.spotLiquidity()` — spot liq
- `LiquidityManager.conditionalLiquidity()` — conditional liq
- `LiquidityManager.totalManagedLiquidity()` — total liq
- `LiquidityManager.totalSupply()` — fLP shares
- `LiquidityManager.activeProposalId()` — active proposal
- `LiquidityManager.emergencyExitExecuted()` — exit status
- `LiquidityManager.emergencyExitReady()` — exit readiness

### Group D: Governance/Proposal (poll every ~5min)
- `ProposalSource.officialProposal()` — current proposal tuple
- `ProposalSource.officialProposer()` — authorized proposer
- `ProposalSource.settlementOracle()` — oracle address
- `LiquidityManager.activeProposal()` — active proposal addr
- Conditional token addresses (YES/NO FAO and WXDAI)

### Group E: Safety/Admin (poll every ~5min)
- `FAOSale.admin()` — sale admin
- `LiquidityManager.owner()` — LP owner
- `LiquidityManager.emergencyExitArmedAt()` — arm timestamp
- `FAOSale.insiderVestingContract()` — vesting link
- `FAOSale.ragequitTokensLength()` — ragequit token count

---

## 4. Known Issues

1. **Stale snapshot addresses**: `data/task-dashboard/faosale_snapshot.json` uses old addresses (`0x3f3a...`/`0x19c8...`) that revert. Must update to 2026-02-13 deployment.

2. **InsiderVesting not deployed**: No deployed address found for InsiderVesting. `FAOSale.insiderVestingContract()` may return `address(0)`. Dashboard should handle gracefully.

3. **Cycle-1 observations show ragequit/redeem already exercised**: The cycle test data in `.local/cycle-1-2-2026-02-13.json` shows ragequit and redeem transactions were executed. Dashboard should reflect historical events.

4. **Sale may not be started**: If `saleStart() == 0`, the computed views like `currentPriceWeiPerToken()` and `initialPhaseEndTime()` may revert. Dashboard must handle pre-start state.

---

## 5. Verification

To verify this inventory against live chain state:

```bash
# Check FAOToken at current address
cast call 0x9494C281a02c9ae5f72b224B514793ad2DD8cA17 "symbol()" --rpc-url https://rpc.gnosischain.com
# Expected: "FAO"

# Check FAOSale admin
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "admin()" --rpc-url https://rpc.gnosischain.com

# Check LiquidityManager mode
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "inConditionalMode()" --rpc-url https://rpc.gnosischain.com

# Check ProposalSource official proposal
cast call 0x638A32b9EF2588CEcDf148135899Acc882aA1CC2 "officialProposer()" --rpc-url https://rpc.gnosischain.com
```
