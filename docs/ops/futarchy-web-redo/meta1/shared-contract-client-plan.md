# WEBREDO-M1-03 — Shared Contract Client Package Plan

Date: 2026-03-02  
Task: T623  
Parent: T596 (META-1)  
Status: Execution-ready

## Objective

Define a shared, typed, chain-aware contract client package as the single onchain access layer for:

- FAO sale/treasury flows,
- arbitration/evaluation lifecycle,
- market metadata and trading execution.

Goals:

- remove ad-hoc direct contract calls from app UI layers,
- standardize read/write/simulate/confirm contracts,
- provide deterministic failure handling and test hooks,
- support controlled manifest/version upgrades across chains.

---

## 1) Package boundary and architecture

Target package: `packages/contract-client`

Proposed structure:

- `src/chains/`
  - chain registry + transport profiles + fallback policy
- `src/manifest/`
  - versioned address/ABI manifest loader and compatibility guard
- `src/types/`
  - ABI-generated typed read/write/event interfaces
- `src/domains/fao/`
  - FAO token/sale/treasury clients
- `src/domains/arbitration/`
  - arbitration lifecycle and evaluator clients
- `src/domains/markets/`
  - market metadata and trade execution clients
- `src/simulate/`
  - preflight simulation and policy gates
- `src/errors/`
  - normalized error taxonomy + mapper
- `src/testing/`
  - mocks, fixtures, fork/replay helpers

Boundary rule:

- app surfaces (`townhall`, `markets`, `fao`) consume domain clients only,
- app code must not call public/wallet contract methods directly.

---

## 2) Per-contract interface map (required)

## 2.1 FAO domain

### FAOToken contract client

Read methods:
- `balanceOf(account)`
- `allowance(owner, spender)`
- `decimals()`, `symbol()`, `totalSupply()`

Write methods:
- `approve(spender, amount)`
- admin-gated methods (if exposed) in separated admin client surface

Events:
- `Transfer`
- `Approval`

Typed API surface:
- `fao.token.getBalance(...)`
- `fao.token.getAllowance(...)`
- `fao.token.approve(...)`

### FAOSale contract client

Read methods:
- quote and sale phase/state reads
- participant purchase/exit state reads

Write methods:
- `buy(...)`
- `ragequit(...)`

Events:
- buy/purchase events
- ragequit/exit events

Typed API surface:
- `fao.sale.quoteBuy(...)`
- `fao.sale.quoteExit(...)`
- `fao.sale.buy(...)`
- `fao.sale.ragequit(...)`

## 2.2 Arbitration domain

### FutarchyArbitration contract client

Read methods:
- evaluator address/role state
- proposal evaluation status
- resolution status/outcome view

Write methods:
- evaluator/lifecycle admin writes (admin client only)

Events:
- evaluator changed
- evaluation lifecycle transitions
- resolution finalized

Typed API surface:
- `arb.getEvaluator(...)`
- `arb.getProposalStatus(...)`
- `arb.getResolution(...)`
- `arb.admin.setEvaluator(...)`

## 2.3 Markets domain

### Metadata contracts (aggregator/org/proposal)

Read methods:
- metadata/title/context labels
- relationship traversal (aggregator -> org -> proposals)

Write methods:
- metadata updates (role-gated)

Events:
- metadata created/updated
- ownership/editor changes

Typed API surface:
- `markets.meta.getAggregator(...)`
- `markets.meta.getOrganization(...)`
- `markets.meta.getProposal(...)`
- `markets.meta.updateProposalMetadata(...)`

### Trade execution contracts (router/pool/permit path)

Read methods:
- allowance and preflight reads
- pool state reads for quote/simulation

Write methods:
- token approvals
- swap/execute entrypoints

Events:
- swap execution and decoded logs

Typed API surface:
- `markets.trade.prepareApprovalPlan(...)`
- `markets.trade.approveIfNeeded(...)`
- `markets.trade.executeSwap(...)`
- `markets.trade.waitAndDecodeReceipt(...)`

---

## 3) Typed client contract and chain-aware adapters

## 3.1 Result envelope policy

All public client methods return discriminated results:

- success: `{ ok: true, data, txHash?, receipt?, meta }`
- failure: `{ ok: false, error: ContractClientError, meta }`

No raw provider exceptions should leak into app layers.

## 3.2 Chain-aware creation

Factory entrypoint:

- `createContractClient({ chainId, walletMode, environment, manifestVersion? })`

Adapter requirements:

- resolve addresses from manifest (no hardcoded app addresses)
- support `walletMode` variants (`eoa`, `safe`)
- reject unsupported chain/config with deterministic error code

## 3.3 Admin segregation

Admin and public operations are separated:

- `client.public.*`
- `client.admin.*`

Admin writes require explicit capability context and are unavailable in default public clients.

---

## 4) Versioning and upgrade strategy (required)

## 4.1 Manifest versioning

Manifest format:

- `contracts-manifest/v{major}.{minor}.{patch}.json`
- per-chain entries:
  - contract addresses
  - ABI checksum/version
  - activation block (optional)

Semver policy:

- patch: metadata fix / non-breaking adjustments
- minor: additive methods/events
- major: breaking method/event/semantic changes

## 4.2 Client package versioning

- package semver covers public TS API contract
- manifest semver covers deployment surface
- compatibility matrix published in docs:
  - client `x.y.z` supports manifest ranges

## 4.3 Upgrade workflow

1. deployment emits candidate manifest
2. CI validates ABI/type compatibility
3. generate and review typed diff report
4. canary app rollout via feature flag
5. promote as default after smoke/replay checks

Rollback:

- pin previous manifest version with no app code rewrite

---

## 5) Failure handling model (required)

## 5.1 Normalized error classes

Mandatory codes:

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

## 5.2 Error payload shape

Each error includes:

- `code`
- `domain` (`fao|arbitration|markets`)
- `contract`
- `method`
- `chainId`
- `phase` (`prepare|simulate|submit|confirm|reconcile`)
- `retryable`
- `raw` provider/revert metadata (diagnostic-only)
- `messageKey` for UI copy layer

## 5.3 Fail-fast guardrails

- missing manifest/address => fail before submit
- chain mismatch => fail before sign/approval prompts
- simulation-required writes cannot execute after failed simulation (unless explicit admin override)

---

## 6) Simulation and testing hooks (required)

## 6.1 Simulation hooks

Every write operation exposes:

- `simulateX(...)`
- `executeX(...)`

Execution gate:

- `executeX` requires successful simulation token/context,
- or explicit `unsafeBypassSimulation=true` (admin-only path).

Simulation result envelope must include:

- estimated gas
- precondition snapshot (allowance, balances, chain)
- revert classification if available
- policy checks (slippage/minReceived, stale quote constraints)

## 6.2 Testing hooks

Required harnesses:

- deterministic fixtures for each contract/domain method
- mock transport adapter with scripted responses
- fork test helpers (mainnet/gnosis where relevant)
- receipt decoder golden tests
- stateful integration tests for `approve -> submit -> confirm -> reconcile`

CI minimum:

- unit tests (domain clients + error mapper)
- integration tests (read/write flows with mocks/forks)
- manifest compatibility and typegen drift checks

---

## 7) Adoption strategy

Phase 1:
- implement FAO domain clients + arbitration reads

Phase 2:
- implement markets metadata + trade execution clients

Phase 3:
- enforce lint rule banning direct app-level contract calls
- migrate existing hooks/utilities to shared client package

---

## 8) Acceptance mapping (T623)

- **Per-contract interface map**
  - Covered in Section 2 (FAO, arbitration, markets with typed method/event surfaces).

- **Versioning and upgrade strategy**
  - Covered in Section 4 (manifest semver, client semver, compatibility matrix, rollout/rollback workflow).

- **Failure handling and simulation/testing hooks defined**
  - Covered in Sections 5 and 6 (normalized errors, fail-fast policy, simulate/execute contract, CI test hooks).
