# WEBREDO-M3-02 FAO Live Contract Reads/Writes Integration Spec

Date: 2026-03-03  
Status: execution-ready  
Task: T658  
Parent: T598 (META-3)  
Scope: `apps/fao` `/sale` and `/holdings` live on-chain integration

Acceptance coverage quick map:
- **Read/write method matrix + preconditions**: Sections 4 and 5
- **Failure/retry/confirmation handling**: Sections 6 and 7
- **Event reconciliation requirements**: Section 8
- **Chain-aware safety guards**: Sections 2, 3, and 5.4

## 1) Purpose

Define an implementation-ready contract integration plan for FAO sale and holdings pages with chain-aware safety guards.

This spec is the execution contract for:
- read/write method matrix with hard preconditions
- failure/retry/confirmation behavior
- event + post-state reconciliation requirements before UX finalization

Out of scope:
- protocol economics changes
- ABI redesigns or contract upgrades

## 2) Non-negotiable integration rules

1. **Writes are wallet-signed only** (no app-side key custody).
2. **All reads/writes are chain-scoped** (`chainId` + deployment registry check before RPC call).
3. **No write without preflight** (allowance/balance/quote/deadline/simulation as applicable).
4. **Receipt success is not enough**; write is complete only after reconciliation.
5. **Fail closed under ambiguity**; if chain, config, or state integrity is uncertain, disable write CTA.

## 3) Chain-aware contract surface

### 3.1 Required deployment map per `chainId`

`packages/config` + `packages/contracts-client` must expose typed addresses:
- `saleContract`
- `faoToken`
- `paymentToken` (buy side token)
- `treasury` (optional read-only metrics)

Boot/runtime validation:
- address exists for every required contract
- checksum valid
- ABI binding exists for contract/version pair
- unsupported chain yields deterministic guard code (`CHAIN_UNSUPPORTED`)

### 3.2 Runtime guard checks (before every write)

Required guards (all must pass):
- `wallet.chainId === routeChainId`
- deployment entry exists and is active
- capability enabled for requested action (`buy|sell|claim|redeem|rageQuit`)
- no config hash drift for active deployment profile

Guard failure codes:
- `CHAIN_UNSUPPORTED`
- `CHAIN_MISMATCH`
- `DEPLOYMENT_MISSING`
- `CAPABILITY_UNAVAILABLE`
- `CONFIG_VERSION_MISMATCH`

## 4) Read method matrix (sale + holdings)

All reads are exposed via `FaoReadClient`/`FaoAllowanceClient` adapters in `packages/contracts-client` and consumed through `packages/data`.

### 4.1 Sale route reads (`/sale`)

| Method | Purpose | Preconditions | Freshness / Retry | Used by UI |
|---|---|---|---|---|
| `saleState()` | open/paused/closed flags, phase windows, caps | active chain + `saleContract` resolved | fresh <= 30s for write gating; retry transient RPC 1/2/4/8s (max 5) | CTA enabled state, route banners |
| `quoteBuy(amountIn)` | expected FAO out, fee components, preview slippage | `amountIn > 0`, supported chain | quote TTL 45s (default), stale => requote | buy panel quote + min-received calc |
| `quoteSell(amountIn)` | expected payment out + impact | `amountIn > 0`, supported chain | quote TTL 45s (default), stale => requote | sell panel quote + min-received calc |
| `userSalePosition(account)` | purchased/allocated/claimable/redeemable summary | valid account address | refresh on account/chain/tx-finalized events | sale summary + holdings sync |
| `saleLimits(account?)` + `paymentTokenConfig()` | min/max order, per-wallet cap, decimals | deployment resolved | cache allowed for 5m, bust on chain change | form validation bounds + helper copy |

### 4.2 Holdings route reads (`/holdings`)

| Method | Purpose | Preconditions | Freshness / Retry | Used by UI |
|---|---|---|---|---|
| `balanceOf(account)` on `faoToken` | spendable FAO amount | valid account + token address | write-gating freshness <= 30s | holdings total + sell max |
| `allowance(owner, saleContract)` on `paymentToken` | buy allowance readiness | valid owner + spender | write-gating freshness <= 30s | approval stepper (buy) |
| `allowance(owner, saleContract)` on `faoToken` | sell allowance readiness | valid owner + spender | write-gating freshness <= 30s | approval stepper (sell) |
| `claimable(account)` / `redeemable(account)` | action eligibility + amounts | capability enabled for chain | refresh on finalized tx or manual resync | claim/redeem CTA states |
| `totalSupply()` + optional treasury reads | context-only metrics | addresses resolved | non-blocking; may use index/cache source | informational cards |

### 4.3 Read source + stale policy

- Write-blocking inputs (allowance, balances, quote, sale state) must come from direct RPC `eth_call`.
- Indexed/cache sources are allowed only for non-blocking display metrics.
- Freshness classes:
  - `fresh`: <= 30s
  - `aging`: > 30s and <= 120s
  - `stale`: > 120s
- `stale` write-blocking input => force refresh and disable submit until fresh snapshot is available.

## 5) Write method matrix with preconditions

Writes are executed via `packages/tx-engine` state machine.

### 5.1 Buy write path

| Step | Contract method | Hard preconditions | Safety guards |
|---|---|---|---|
| Optional approval | `paymentToken.approve(saleContract, amount)` | connected wallet, supported/matching chain, `amountIn > 0`, allowance insufficient | default exact approval or bounded buffer policy; for zero-reset tokens: `approve(0)` then target approval |
| Submit buy | `saleContract.buy(amountIn, minFaoOut, deadline, recipient)` (ABI alias acceptable) | fresh quote (`age <= QUOTE_TTL_SEC`), valid `minFaoOut`, allowance sufficient at submit-time, sale not paused/closed, simulation passes when enabled | hard deadline required, chain mismatch hard-block, slippage bound hard-block |

### 5.2 Sell write path

| Step | Contract method | Hard preconditions | Safety guards |
|---|---|---|---|
| Optional approval | `faoToken.approve(saleContract, amount)` | connected wallet, chain valid, sell allowance insufficient | same approval policy as buy |
| Submit sell | `saleContract.sell(faoAmountIn, minPaymentOut, deadline, recipient)` (ABI alias acceptable) | FAO balance sufficient, fresh sell quote, allowance sufficient where required, simulation passes when enabled | block if balance changed after quote and no requote; block when sale state flips paused/closed |

### 5.3 Holdings action path (chain/capability gated)

| Action | Contract method | Preconditions | Safety guards |
|---|---|---|---|
| Claim | `saleContract.claim(...)` | capability enabled, `claimable > 0`, no pending same-action tx | idempotency key `(account, chainId, actionType)` while pending |
| Redeem | `saleContract.redeem(...)` | capability enabled, `redeemable > 0`, no pending same-action tx | same idempotency + fresh pre-state snapshot |
| Rage quit (if enabled) | `saleContract.rageQuit(...)` | capability enabled + user eligibility true | irreversible-action confirm modal required before signature prompt |

### 5.4 Submit-time preflight checklist (required)

Immediately before opening wallet signature prompt:
1. Re-read chain/account binding from wallet provider.
2. Re-read write-blocking state snapshot (allowance, balance, sale state, quote age).
3. Recompute slippage guard values (`minOut`) from latest quote.
4. Validate deadline is still in future (at least `MIN_DEADLINE_BUFFER_SEC`, default 20s).
5. Run simulation/preflight call if feature flag enabled for chain.
6. If any check fails, abort submit and return deterministic error code.

## 6) Failure taxonomy + retry policy

### 6.1 Error classes

- **User deterministic**: signature rejected, insufficient funds, insufficient allowance, slippage exceeded, quote expired.
- **Policy deterministic**: unsupported chain, chain mismatch, paused sale, capability off, config mismatch.
- **Transient infra**: RPC timeout, nonce fetch error, temporary provider disconnect, delayed propagation.
- **Ambiguous finality**: tx hash known but receipt unavailable; reorg/replacement uncertainty; event/state divergence.

### 6.2 Retry contract

- Never auto-retry wallet signature requests.
- Auto-retry allowed for transient reads + receipt polling only.
- Backoff: `1s -> 2s -> 4s -> 8s` (max 5 attempts).
- If submit uncertainty occurs after hash known, switch to reconciliation mode; do **not** resubmit blindly.
- If replacement tx detected (same nonce, new hash): mark prior hash `superseded`, continue tracking replacement hash.

### 6.3 Required user recovery actions

- `Switch network`
- `Refresh quote`
- `Retry preflight`
- `Open block explorer`
- `Resync holdings`

## 7) Confirmation and finality handling

### 7.1 Canonical tx lifecycle states

`awaiting_signature -> submitted -> included -> reconciling -> finalized`

Failure/exception states:
- `failed`
- `unknown_needs_manual_check`
- `finalized_with_event_gap`
- `reconciliation_mismatch`

### 7.2 Confirmation depth policy

Use `CONFIRMATION_TARGET_BY_CHAIN` config:
- fast-finality L2: default 1-2 confirmations
- probabilistic-finality L1: default 2-5 confirmations

Rule: receipt success at depth below target remains `included`, not `finalized`.

### 7.3 Timeouts

- submit hash wait: 90s
- receipt soft timeout: 120s
- receipt hard timeout: 10m

At hard timeout, transition to `unknown_needs_manual_check`, show explorer CTA, and keep background reconciliation worker active.

## 8) Event reconciliation requirements

### 8.1 Required event families by action

- Buy: purchase/mint/allocation event with actor + in/out amounts.
- Sell: sell/burn/redemption event with actor + in/out amounts.
- Approval: ERC-20 `Approval(owner, spender, value)`.
- Claim/Redeem/RageQuit: action-specific completion event with actor + amount fields.

Adapter layer maps ABI-specific names/signatures to canonical families.

Fail-closed decoder rule:
- if receipt logs cannot be mapped to canonical family for action type, reconciliation must not emit `finalized`; emit `finalized_with_event_gap` or `reconciliation_mismatch` with reason `EVENT_DECODER_UNMAPPED`.

### 8.2 Reconciliation algorithm (must run after receipt success)

1. Parse receipt logs for expected canonical event family.
2. Validate actor address equals active account.
3. Validate event values within pre-submit tolerance bands.
4. Execute post-state reads at latest confirmed block:
   - balances
   - allowances
   - claimable/redeemable/position fields relevant to action
5. Compare expected deltas vs observed deltas.
6. Mark lifecycle outcome:
   - `finalized` (event + state consistent)
   - `finalized_with_event_gap` (event missing but state consistent)
   - `reconciliation_mismatch` (event/state inconsistent)

### 8.3 Reorg/replacement handling

- Keep monitor active until confirmation depth target reached.
- If inclusion is reorged out before depth target:
  - revert to `submitted` when replacement likely
  - or `failed_reorg` when dropped without replacement
- Re-run full reconciliation for replacement hash.
- Persist reconciliation records keyed by `(chainId, txHash, account)` for auditability.

### 8.4 Required reconciliation follow-up actions

If reconciliation does not end in `finalized`, client UX must surface deterministic follow-up:
- `finalized_with_event_gap`
  - mark action as completed with warning badge
  - persist `eventGap=true` on tx record
  - expose `View raw receipt` and `Resync holdings` actions
- `reconciliation_mismatch`
  - block optimistic balance updates from local cache
  - force full holdings/sale state refetch at latest confirmed block
  - show `State mismatch detected — refresh and retry` with explorer link
- `unknown_needs_manual_check`
  - keep background receipt/event polling active for up to 24h
  - keep tx in unresolved bucket until manual resolve or late finalization

Implementation requirement: unresolved outcomes are not silently discarded; they remain queryable from tx history and telemetry export.

## 9) Implementation blueprint (package responsibilities)

- `packages/contracts-client`
  - typed FAO read/write/allowance adapters
  - deployment resolver + capability map
  - canonical event family decoder map
- `packages/data`
  - read freshness stamps + stale gating logic
  - source policy (direct RPC vs index/cache)
- `packages/tx-engine`
  - write preflight runner
  - tx lifecycle + replacement handling
  - confirmation depth + reconciliation orchestrator
- `apps/fao/features/sale`
  - quote TTL UX + buy/sell stepper + recovery CTAs
- `apps/fao/features/holdings`
  - claim/redeem/ragequit gating + resync entry points

## 10) Telemetry + audit requirements

Required telemetry events:
- `fao_tx_started`
- `fao_tx_submitted`
- `fao_tx_included`
- `fao_tx_reconciling`
- `fao_tx_finalized`
- `fao_tx_finalized_with_event_gap`
- `fao_tx_reconciliation_mismatch`
- `fao_tx_unknown_timeout`
- `fao_quote_expired`
- `fao_chain_guard_blocked`

Required dimensions:
- `chainId`, `route`, `actionType`, `account`, `txHash` (if present), `errorCode`, `confirmationDepth`, `quoteAgeSec`, `preflightVersion`

Persist per-write audit object:
- pre-state snapshot hash
- submit params hash
- tx hash + nonce + replacement lineage
- receipt metadata
- reconciliation outcome + timestamps

## 11) Test and acceptance checklist for WEBREDO-M3-02

Required before reviewer sign-off:
- read/write matrix implemented in typed adapter interfaces
- unit tests for precondition guards + error code mapping
- contract mock/integration tests for:
  - approval required vs not required branches
  - quote expiry before submit
  - chain mismatch hard-block
  - receipt success + missing expected event
  - expected event present + post-state mismatch
  - nonce replacement flow
  - reorg before confirmation depth target
- component tests for state transitions and all recovery CTAs

## 12) Implementation-ready interface contract (handoff appendix)

This appendix defines the minimum API shape expected by frontend + tx engine implementers.

```ts
// packages/contracts-client
export interface FaoReadClient {
  saleState(chainId: number): Promise<SaleState>
  quoteBuy(chainId: number, amountIn: bigint): Promise<Quote>
  quoteSell(chainId: number, amountIn: bigint): Promise<Quote>
  userSalePosition(chainId: number, account: Address): Promise<UserSalePosition>
  saleLimits(chainId: number, account?: Address): Promise<SaleLimits>
  paymentTokenConfig(chainId: number): Promise<TokenConfig>
  faoBalance(chainId: number, account: Address): Promise<bigint>
  allowance(chainId: number, token: Address, owner: Address, spender: Address): Promise<bigint>
  claimable(chainId: number, account: Address): Promise<bigint>
  redeemable(chainId: number, account: Address): Promise<bigint>
}

export interface FaoWriteClient {
  approvePaymentToken(input: ApproveInput): Promise<TxSubmitResult>
  approveFaoToken(input: ApproveInput): Promise<TxSubmitResult>
  buy(input: BuyInput): Promise<TxSubmitResult>
  sell(input: SellInput): Promise<TxSubmitResult>
  claim(input: ClaimInput): Promise<TxSubmitResult>
  redeem(input: RedeemInput): Promise<TxSubmitResult>
  rageQuit(input: RageQuitInput): Promise<TxSubmitResult>
}

export type GuardCode =
  | 'CHAIN_UNSUPPORTED'
  | 'CHAIN_MISMATCH'
  | 'DEPLOYMENT_MISSING'
  | 'CAPABILITY_UNAVAILABLE'
  | 'CONFIG_VERSION_MISMATCH'
  | 'QUOTE_EXPIRED'
  | 'ALLOWANCE_INSUFFICIENT'
  | 'BALANCE_INSUFFICIENT'
  | 'SALE_UNAVAILABLE'
```

Implementation requirements:
- All write entrypoints must run `runPreflight(actionType, input)` and return deterministic `GuardCode` errors.
- `TxSubmitResult` must include `chainId`, `account`, `nonce`, `txHash` (when available), and `submittedAt`.
- Lifecycle updates must be emitted through a single tx-event bus consumed by `/sale` and `/holdings` stores.

## 13) Acceptance mapping

- **Read/write method matrix with preconditions**: Sections 4 and 5.
- **Failure/retry/confirmation handling**: Sections 6 and 7.
- **Event reconciliation requirements**: Section 8.
- **Implementation-ready handoff detail**: Section 12.
