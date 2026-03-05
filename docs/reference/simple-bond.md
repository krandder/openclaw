# SimpleBond — Truth Machine Bond Contract

## Repo & Structure

- **Location**: `/home/ubuntu/repos/futarchy-fi/simple-bond/`
- **GitHub**: `futarchy-fi/simple-bond`
- **Stack**: Hardhat, Solidity 0.8.24, ethers.js v6, OpenZeppelin SafeERC20
- **Frontend**: Single-page `frontend/index.html` (ethers.js v6, Web3Auth, multi-chain)

### Key Files
| File | Description |
|---|---|
| `contracts/SimpleBondV4.sol` | Current contract (v0.4, judge registry) |
| `contracts/SimpleBondV3.sol` | Previous version (kept for reference) |
| `contracts/TestToken.sol` | Mock ERC-20 for tests |
| `test/SimpleBondV4.test.js` | 103 tests (all passing) |
| `test/SimpleBondV3.test.js` | 79 tests (all passing) |
| `scripts/deploy.js` | Deploys V4 |
| `frontend/index.html` | Full frontend (~3260 lines) |
| `hardhat.config.js` | Networks: hardhat, gnosis, base, polygon, ethereum |

## Deployments

| Chain | Address | Deploy Block | RPC |
|---|---|---|---|
| Gnosis (100) | `0xCe8799303AeaEC861142470d754F74E09EfD1C45` | 44921914 | `https://rpc.gnosischain.com` |
| Polygon (137) | `0x6B24380B1980db3e2DfDd2b62f5ed3E7E88DFA43` | 83608546 | `https://polygon.drpc.org` |
| Ethereum (1) | Not deployed | — | — |
| Base (8453) | Not deployed | — | — |

Previous deploys (single-minFee version, now obsolete):
- Gnosis: `0x011F6e57DEfEca4d5Ea633DAf6Dc0e3c5DF45678` (block 44921340)
- Polygon: `0xf3cc75bdc99cfea05de04c13f270b4d39423fe69` (block 83607649)

- **Deployer wallet**: `0x693E3FB46Bb36eE43C702FE94f9463df0691b43d` (private key from `PRIVATE_KEY` in `.env`)
  - Note: This is **different** from the Futarchy signing wallet `0x645A3D...`
- V3 contracts remain at old addresses (view-only, no migration)

## v0.4 Changes (Judge Registry)

Added in v0.4 over v3:
- **Judge Registry**: judges must call `registerAsJudge()` before being named on a bond
- **Per-token Minimum Fee**: `setJudgeFee(token, minFee)` or batch `setJudgeFees(tokens[], minFees[])`
  - Stored in `mapping(address => mapping(address => uint256)) judgeMinFees` (judge => token => fee)
  - Different tokens have different decimals/values, so fees are per-token
  - Unset tokens default to 0 (free)
- **Bond Rejection**: judges can call `rejectBond(bondId)` to refund all parties
- **Deregistering** doesn't affect existing bonds — judge must still fulfill duty
- New events: `JudgeRegistered(judge)`, `JudgeDeregistered(judge)`, `JudgeFeeUpdated(judge, token, newMinFee)`, `BondRejectedByJudge`
- `createBond` now requires: `judges[judge].registered` and `judgeFee >= judgeMinFees[judge][token]`
- `JudgeInfo` struct only has `bool registered` (no minFee), auto-getter returns single bool

## Frontend Architecture

- Single HTML file with inline CSS + JS
- Uses ethers.js v6 CDN + Web3Auth for wallet connection
- Multi-chain: dropdown switches between Gnosis, Polygon, Ethereum, Base
- Tabs: Browse | Judges | My Bonds | Create Bond
- Judges tab: lists registered judges, register/deregister/update fee forms
- Create Bond: judge dropdown with registered judges + "Custom address" option
- Bond view: Reject Bond button visible to the assigned judge
- Chain not-deployed: shows banner when `chain().contract` is null

## Deployment Lessons

### Polygon RPC Issues
- `polygon-rpc.com` (default): returned 403 "API key disabled" — unreliable
- `polygon-bor-rpc.publicnode.com`: hangs indefinitely — avoid
- `1rpc.io/matic`: also hangs — avoid
- **`polygon.drpc.org`**: works reliably — use this as default

### Stuck Transaction Replacement on Polygon
- When hardhat deployment hangs and you kill it, the pending tx may stay in the mempool
- "Replacement transaction underpriced" errors mean the stuck tx had higher gas than your replacement
- **Key fix**: Use `--legacy` flag with `cast send` — EIP-1559 replacements may not work against stuck EIP-1559 txs
- Sequence: `cast send --legacy --gas-price 100000gwei $DEPLOYER $DEPLOYER --value 0 --nonce $STUCK_NONCE`
- After clearing the stuck nonce, deploy with `--legacy` flag too: `npx hardhat run scripts/deploy.js --network polygon` works if hardhat.config uses the working RPC

### Hardhat vs Forge
- `forge create` can fail with "stack too deep" on contracts with large structs/constructors even when hardhat compiles fine
- Workaround: use hardhat's pre-compiled bytecode with `cast send --create` passing the bytecode from `artifacts/`
- For this project, hardhat deploy works fine — only use forge/cast as fallback
