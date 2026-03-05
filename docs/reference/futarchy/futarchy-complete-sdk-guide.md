# Futarchy Complete SDK — Usage Guide

> Repo: `futarchy-fi/futarchy-web` → `futarchy-complete-sdk/`
> Local: `/home/ubuntu/repos/futarchy-fi/futarchy-web/futarchy-complete-sdk/`

## Setup

```bash
cd futarchy-complete-sdk
npm install
cp .env.example .env
```

### `.env` Configuration
```env
PRIVATE_KEY=0xYourPrivateKeyHere
RPC_URL=https://rpc.gnosischain.com  # optional, defaults to public RPCs
```

Arthur has this set up on his machine. The signing key is for `0x645A3D...b552`.

---

## Three Ways to Use the SDK

### 1. CLI
```bash
node cli.js <command> [args]
```

| Command | Usage |
|---|---|
| `list-orgs` | `node cli.js list-orgs` |
| `list-proposals` | `node cli.js list-proposals <orgAddress>` |
| `add-proposal` | `node cli.js add-proposal <orgAddr> <proposalAddr> <question> <marketName>` |
| `create-pool` | `node cli.js create-pool <proposalAddr> <poolType> <initialPrice> [chainId]` |

### 2. MCP Server (for AI Assistants)
```bash
node mcp-server.js
```

Configure in AI assistant's MCP settings:
```json
{
  "futarchy": {
    "command": "node",
    "args": ["/path/to/futarchy-complete-sdk/mcp-server.js"],
    "env": { "PRIVATE_KEY": "0xYourKey" }
  }
}
```

**MCP Tools:**

| Tool | Type | Description |
|---|---|---|
| `get_organizations` | READ | List orgs in aggregator |
| `get_proposals` | READ | List proposals in org |
| `get_proposal_details` | READ | Full proposal with tokens, pools |
| `get_pool_prices` | READ | YES/NO probability prices |
| `export_candles` | READ | OHLCV candle data |
| `export_trades` | READ | Swap history |
| `create_actual_proposal` | WRITE | Create proposal via factory |
| `add_proposal_metadata` | WRITE | Link proposal to org |
| `create_pool` | WRITE | Create missing pool |
| `update_entity_metadata` | WRITE | Update metadata on any entity |
| `remove_proposal` | WRITE | Remove proposal from org |

### 3. Programmatic (JavaScript)
```javascript
import { DataLayer } from './src/core/DataLayer.js';
import { ViemExecutor } from './src/executors/ViemExecutor.js';
import { FutarchyCompleteCartridge } from './src/cartridges/FutarchyCompleteCartridge.js';
import dotenv from 'dotenv';
dotenv.config();

const dl = new DataLayer();
const ex = new ViemExecutor();
const cart = new FutarchyCompleteCartridge();
ex.registerCartridge(cart);
dl.registerExecutor(ex);

for await (const update of dl.execute('futarchy.getProposalDetails', {
    proposalAddress: '0x47c80f5f701ebc5f25cab64e660f0577890729c2'
})) {
    if (update.status === 'success') console.log(update.data);
}
```

---

## Multi-Chain Support

| | Gnosis (100) | Ethereum (1) |
|---|---|---|
| **AMM** | Algebra (Swapr) | Uniswap V3 |
| **Fee Tier** | Dynamic (none needed) | Fixed (default: 3000) |
| **Position Manager** | `0x91fd594c...` | `0xC36442b4...` |
| **Default Company Token** | GNO | AAVE |
| **Default Currency Token** | sDAI | Currency |
| **Gas Limit** | ~16M | ~5M |

---

## Pool Creation

Proposals have **6 possible pools**:

| Pool Type | Token0 | Token1 | Purpose |
|---|---|---|---|
| `CONDITIONAL_YES` | YES_Company | YES_Currency | Main YES trading pool |
| `CONDITIONAL_NO` | NO_Company | NO_Currency | Main NO trading pool |
| `PREDICTION_YES` | YES_Currency | Currency (sDAI) | YES probability price |
| `PREDICTION_NO` | NO_Currency | Currency (sDAI) | NO probability price |
| `EXPECTED_VALUE_YES` | YES_Company | Currency (sDAI) | YES expected value |
| `EXPECTED_VALUE_NO` | NO_Company | Currency (sDAI) | NO expected value |

### Creating via CLI
```bash
node cli.js create-pool 0x47c80f5... CONDITIONAL_YES 100.70
node cli.js create-pool 0x47c80f5... CONDITIONAL_NO 100.70
```

### Creating via MCP
```
create_pool(proposalAddress, poolType, initialPrice, chainId)
```

### `initialPrice` meaning
- **CONDITIONAL** pools: spot price of Company/Currency (e.g., GNO in sDAI ≈ 100-130)
- **PREDICTION** pools: probability as price (e.g., 0.5 = 50%)
- **EXPECTED_VALUE** pools: expected value of outcome token in currency

### Under the hood
1. Fetches proposal details from subgraph
2. Determines token0/token1, orders by address (AMM requirement)
3. Calculates `sqrtPriceX96` from price
4. Calls `positionManager.createAndInitializePoolIfNecessary()`
   - Algebra (Gnosis): `(token0, token1, sqrtPriceX96)` — no fee tier
   - Uniswap V3 (Ethereum): `(token0, token1, fee, sqrtPriceX96)` — with fee tier
5. Extracts pool address from `Initialize(uint160,int24)` event

---

## Typical End-to-End Workflow

```bash
# 1. Create the proposal (on-chain)
#    MCP: create_actual_proposal(chainId, marketName, companyToken, currencyToken, openingTime)

# 2. Link proposal to an org with metadata
#    MCP: add_proposal_metadata(orgAddress, proposalAddress, question, eventName, metadata)

# 3. Create conditional pools
node cli.js create-pool <proposalAddr> CONDITIONAL_YES <spotPrice>
node cli.js create-pool <proposalAddr> CONDITIONAL_NO <spotPrice>

# 4. (Optional) Create prediction/expected value pools
node cli.js create-pool <proposalAddr> PREDICTION_YES 0.5
node cli.js create-pool <proposalAddr> PREDICTION_NO 0.5

# 5. Verify: get_proposal_details(proposalAddress) → check pools
```

---

## Valuing Pool Liquidity

**YES and NO pools are mutually exclusive — never sum their values.** Only the winning side's tokens are redeemable; the other side goes to zero. Total real liquidity = value of ONE pool, not both.

## Key Addresses

| Entity | Address |
|---|---|
| Default Aggregator | `0xC5eB43D53e2FE5FddE5faf400CC4167e5b5d4Fc1` |
| Gnosis DAO Org | `0x3Fd2e8E71f75eED4b5c507706c413E33e0661bBf` |
| Gnosis Proposal Factory | `0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345` |
| Ethereum Proposal Factory | `0xf9369c0F7a84CAc3b7Ef78c837cF7313309D3678` |
| Gnosis Position Manager (Algebra) | `0x91fd594c46d8b01e62dbdebed2401dde01817834` |
| Ethereum Position Manager (UniV3) | `0xC36442b4a4522E871399CD717aBDD847Ab11FE88` |

## Subgraph Endpoints

| Subgraph | Purpose |
|---|---|
| Registry (futarchy-complete-new-v3) | Organizations, proposals, metadata |
| Market (algebra-proposal-candles-v1) | Trading data, tokens, pools, candles |
