# WEBREDO-M1-03 — Shared Contract Client Package Plan

Date: 2026-02-26  
Task: T623  
Parent: T596 (META-1)

## Objective

Define a shared, typed, chain-aware contract client package that is the single onchain access layer for:

- FAO sale/treasury flows,
- arbitration/evaluation lifecycle,
- markets/governance metadata + trading execution surfaces.

This package should eliminate per-app ad hoc contract calls and normalize simulation, write orchestration, error handling, and upgrade/version compatibility.

---

## 1) Package boundary and structure

Target package: `packages/contract-client`

Proposed internal modules:

- `src/chains/`
  - chain registry, transport config, fallback policy
- `src/manifest/`
  - versioned address + ABI manifest loaders
- `src/types/`
  - generated contract call/event types
- `src/domains/fao/`
  - FAOToken, FAOSale, treasury-related reads/writes
- `src/domains/arbitration/`
  - FutarchyArbitration + evaluator state adapters
- `src/domains/markets/`
  - aggregator/org/proposal metadata + pool/trade write helpers
- `src/simulate/`
  - preflight simulation adapters and guardrails
- `src/errors/`
  - normalized error taxonomy and mapping
- `src/testing/`
  - mocks, deterministic fixtures, fork-test helpers

Consumer rule:
- apps must consume domain clients only; no direct walletClient/publicClient contract calls in app UI code.

---

## 2) Per-contract interface map

## 2.1 FAO domain (source anchor: `futarchy-fi/FAO/src/*`, `fao_interface/src/abi/*`)

### FAOToken

Read interfaces:
- `balanceOf(address)`
- `allowance(owner, spender)`
- token metadata (`decimals`, `symbol`, `totalSupply`)

Write interfaces:
- `approve(spender, amount)`
- role-aware mint/burn admin methods (if exposed to admin surfaces)

Events:
- standard ERC20 `Transfer`, `Approval`

Client surface:
- `fao.token.getBalance(...)`
- `fao.token.getAllowance(...)`
- `fao.token.approve(...)`

### FAOSale

Read interfaces:
- quote/read-only sale state (price/phase/limits as exposed)
- participant purchase/exit relevant state

Write interfaces:
- `buy(...)`
- `ragequit(...)`

Events:
- buy/purchase events
- ragequit/exit events

Client surface:
- `fao.sale.quoteBuy(...)`
- `fao.sale.quoteExit(...)`
- `fao.sale.buy(...)`
- `fao.sale.ragequit(...)`

---

## 2.2 Arbitration domain (source anchor: `FutarchyArbitration.sol` lineage)

### FutarchyArbitration

Read interfaces:
- evaluator address/role state
- proposal evaluation status
- resolution status/outcome view

Write interfaces:
- evaluator-admin writes (owner-gated)
- lifecycle transition calls (if exposed)

Events:
- evaluator set/changed
- evaluation lifecycle transitions
- resolution finalized events

Client surface:
- `arb.getEvaluator(...)`
- `arb.getProposalStatus(...)`
- `arb.setEvaluator(...)` (admin client)
- `arb.getResolution(...)`

Guard:
- ownership-protected writes are separated into explicit admin sub-client to avoid accidental consumer exposure.

---

## 2.3 Markets/governance metadata + trading domain (source anchors: `futarchy-web` and `interface` constants/adapters)

### Aggregator/Organization/Proposal metadata contracts

Read interfaces:
- metadata/title/display names
- relationship traversal (aggregator -> org -> proposals)

Write interfaces:
- create/update metadata (role-gated)
- editor/owner changes where available

Events:
- metadata created/updated
- ownership/editor changes

Client surface:
- `markets.meta.getAggregator(...)`
- `markets.meta.getOrganization(...)`
- `markets.meta.getProposal(...)`
- `markets.meta.updateProposalMetadata(...)` (admin/editor context)

### Trading execution interfaces (router/pool wrappers)

Read interfaces:
- allowance checks
- pool state required for quote/simulation

Write interfaces:
- approval flows (token -> permit2/spender)
- swap execution entrypoints

Events:
- swap/trade execution receipts and decoded logs

Client surface:
- `markets.trade.prepareApprovalPlan(...)`
- `markets.trade.approveIfNeeded(...)`
- `markets.trade.executeSwap(...)`
- `markets.trade.waitAndDecodeReceipt(...)`

---

## 3) Typed interface strategy

Type approach:
- ABI-driven type generation (e.g., viem typegen) at build-time.
- exported types:
  - `ReadArgs`, `WriteArgs`, `EventPayload`, `Result` per contract method.

API shape:
- strongly typed methods return discriminated result envelopes:
  - `{ ok: true, data, txHash?, receipt? }`
  - `{ ok: false, error: ContractClientError }`

No raw throw in app-facing methods by default (except programmer misuse).

---

## 4) Chain-aware adapter model

- Chain registry is explicit (`mainnet`, `gnosis`, `sepolia` etc.)
- Domain clients require `chainId` + runtime transport profile.
- Address resolution from **versioned manifest**, never hardcoded in app code.
- Distinct adapters for wallet type:
  - EOA adapter
  - Safe adapter (safeTxHash + delayed execution receipt bridging)

Runtime selection:
- `createContractClient({ chainId, walletMode, environment })`

---

## 5) Versioning and upgrade strategy

## 5.1 Manifest versioning

- `contracts-manifest/v{major}.{minor}.{patch}.json`
- tracks per-chain:
  - contract addresses
  - ABI checksum/version
  - activation block (optional)

Compatibility policy:
- patch: non-breaking metadata/bugfix
- minor: additive methods/events
- major: breaking method/event or semantic changes

## 5.2 Client package semver

- package semver tied to public API shape
- manifest semver tied to deployed contract surface
- compatibility matrix published in docs:
  - client `x.y.z` supports manifest `a.b.*`

## 5.3 Upgrade workflow

1. deployment emits manifest candidate
2. CI verifies ABI compatibility and typegen output
3. canary app consumes new manifest under feature flag
4. promote to default manifest after smoke + replay checks

Rollback:
- pin client to prior manifest version; no app code edit needed.

---

## 6) Failure handling model

Normalized error classes:

- `USER_REJECTED`
- `CHAIN_MISMATCH`
- `RPC_UNAVAILABLE`
- `SIMULATION_REVERT`
- `ONCHAIN_REVERT`
- `ALLOWANCE_INSUFFICIENT`
- `SAFE_PENDING_EXECUTION`
- `CONFIRMATION_TIMEOUT`
- `INDEXING_LAG`
- `CONFIG_MISSING`

Each error includes:
- `domain`, `contract`, `method`, `chainId`
- `phase` (`prepare|simulate|submit|confirm|reconcile`)
- raw provider/revert details for diagnostics
- user-safe message key for UI copy layer (T626 alignment)

Fail-fast guards:
- missing manifest/address => hard error before any submit attempt
- simulation-required write paths abort if simulation fails (unless explicit override in admin mode)

---

## 7) Simulation and testing hooks

## 7.1 Simulation hooks

For all write methods:
- `simulateX(...)` returns expected call + decoded revert risk context
- `executeX(...)` requires either:
  - successful simulation token, or
  - explicit `unsafeBypassSimulation` flag (admin-only path)

Simulation output envelope:
- gas estimate
- preconditions snapshot (allowance, balance, chain)
- slippage/minReceived checks
- revert classification when known

## 7.2 Testing hooks

- deterministic fixtures for each domain contract call
- mock transport adapter with scripted responses
- fork test helpers for gnosis/mainnet replay scenarios
- receipt decoder golden tests (event parsing stability)
- state-machine tests for approve->submit->confirm->reconcile paths

CI minimum:
- unit tests on all domain clients
- contract integration tests against fixture or fork
- manifest compatibility checks and typegen drift checks

---

## 8) Adoption plan

Phase 1:
- FAO domain first (`FAOToken`, `FAOSale`) + arbitration read clients

Phase 2:
- markets metadata read/write adapters + approvals execution wrapper

Phase 3:
- enforce “no direct contract call” lint rule in app repos
- migrate all existing hooks (`useFutarchy`, `useApproveAndCall`, swap helpers) to package adapters

---

## 9) Acceptance mapping

This plan satisfies acceptance by including:

- **Per-contract interface map**: FAO, arbitration, markets metadata/trade contract surfaces and method families.
- **Versioning + upgrade strategy**: dual semver model (client + manifest), compatibility matrix, staged rollout and rollback.
- **Failure handling + simulation/testing hooks**: normalized error taxonomy, simulation gates, deterministic test/fork hooks.
