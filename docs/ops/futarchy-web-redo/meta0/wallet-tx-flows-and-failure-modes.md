# WEBREDO-M0-04 — Wallet/Transaction Flow Map + Failure Modes

## Goal

Map wallet connection and transaction flows end-to-end across current Futarchy apps, including:

- approval flows
- signing
- submission
- confirmation
- post-trade reconciliation

And provide:

- explicit failure taxonomy
- ranked hotspots + quick wins

---

## Scope and source surfaces

Current apps examined:

- `futarchy-web` (`/home/ubuntu/repos/futarchy-fi/futarchy-web/src`)
- `interface` (`/home/ubuntu/repos/futarchy-fi/interface/src`)
- `fao_interface` (`/home/ubuntu/repos/futarchy-fi/fao_interface/src`)

Key implementation anchors:

- Wallet/provider readiness
  - `interface/src/providers/providers.jsx`
  - `interface/src/hooks/useMetaMask.js`
  - `interface/src/hooks/useChainValidation.js`
  - `futarchy-web/src/providers/providers.jsx`
  - `futarchy-web/src/hooks/useMetaMask.js`
- Swap + approvals + execution
  - `futarchy-web/src/utils/uniswapSdk.js`
  - `futarchy-web/src/hooks/useAllowance.js`
  - `futarchy-web/src/components/futarchyFi/marketPage/ConfirmSwapModal.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/ShowcaseSwapComponent.jsx`
- Safe confirmation branch
  - `futarchy-web/src/utils/waitForSafeTxReceipt.js`
- Data/reconciliation
  - `futarchy-web/src/hooks/usePoolData.js`
  - `futarchy-web/src/components/futarchyFi/marketPage/RecentTradesDataLayer.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/SubgraphTradesDataLayer.jsx`
  - `fao_interface/src/hooks/useSubgraphData.js`
- FAO approve+action path
  - `fao_interface/src/hooks/useApproveAndCall.js`
  - `fao_interface/src/components/SwapPanel.js`

---

## Cross-app flow inventory

## `interface`

- Legacy MetaMask-centric flow (`eth_requestAccounts`, chain switch/add, retry wrappers).
- Provider reliability logic is partially local to hooks (vs globally centralized FSM).

## `futarchy-web`

- Most advanced multi-step tx pipeline:
  - ERC20 approval -> Permit2 approval -> Universal Router execution.
- Explicit Safe branch (`SAFE_TRANSACTION_SENT`) and Safe service polling.
- Confirmation can complete before indexers catch up, requiring reconciliation state handling.

## `fao_interface`

- `useApproveAndCall` patterns:
  - allowance check
  - exact-amount approval when required
  - action tx submit + receipt wait
- Includes simulation-oriented approach in buy/ragequit flow, but still exposed to state drift between simulation and mined block.

---

## 1) Sequence flows (core tx paths)

### A) Wallet connect + chain readiness

```mermaid
sequenceDiagram
  participant U as User
  participant UI as App UI
  participant WL as Wallet Layer (MetaMask/Wagmi)
  participant W as Wallet
  participant RPC as Public RPC

  U->>UI: Connect wallet
  UI->>WL: request connection
  WL->>W: eth_requestAccounts

  alt accepted
    W-->>WL: account(s)
    WL->>W: eth_chainId
    alt wrong chain
      WL->>W: wallet_switchEthereumChain
      alt chain unknown
        WL->>W: wallet_addEthereumChain
      end
    end
    WL-->>UI: signer+chain ready
  else rejected/pending/error
    W-->>WL: 4001 / -32002 / provider error
    WL-->>UI: connection failure state
  end
```

Failure points:

- user rejection or pending request deadlock
- provider mismatch/multi-provider ambiguity
- chain switch/add failure paths not normalized across apps

---

### B) Market swap path (EOA and Safe)

```mermaid
sequenceDiagram
  participant U as User
  participant UI as Swap UI
  participant TX as Tx Orchestrator
  participant W as Wallet (EOA/Safe)
  participant UR as Permit2 + Universal Router
  participant RPC as Public RPC + Safe Service

  U->>UI: Confirm swap
  UI->>TX: start intent

  TX->>RPC: check ERC20 allowance (owner->Permit2)
  alt insufficient
    TX->>W: sign approve ERC20
    W->>UR: approve tx
    TX->>RPC: wait receipt
  end

  TX->>RPC: check Permit2 allowance (owner/token->router)
  alt insufficient/expired
    TX->>W: sign Permit2 approve
    W->>UR: permit2 tx
    TX->>RPC: wait receipt
  end

  TX->>W: sign execute swap
  alt EOA
    W->>UR: execute tx
    TX->>RPC: wait receipt
  else Safe
    W-->>TX: SAFE_TRANSACTION_SENT
    TX->>RPC: poll Safe tx service
    TX->>RPC: waitForSafeTxReceipt(real txHash)
  end

  TX-->>UI: tx confirmed
  UI->>UI: trigger reconcile (balances + indexed trade row)
```

Failure points:

- multi-step approval choreography and UI desync
- Safe indexing/confirmation delay before canonical hash is available
- replace/dropped tx ambiguity during pending states

---

### C) FAO buy/ragequit action path

```mermaid
sequenceDiagram
  participant U as User
  participant UI as SwapPanel
  participant H as useApproveAndCall
  participant W as Wallet
  participant C as FAO contracts
  participant RPC as Public RPC
  participant IDX as Indexer/Subgraph

  U->>UI: submit action (buy/sell/ragequit)
  UI->>H: validate and build parameters

  H->>RPC: read allowance
  alt allowance insufficient
    H->>W: sign approve exact amount
    W->>C: approve tx
    H->>RPC: wait receipt
  end

  H->>RPC: (optional) simulate action
  alt simulate fails
    H-->>UI: fail-fast (no submit)
  else simulate passes
    H->>W: sign action tx
    W->>C: execute tx
    H->>RPC: wait receipt
    RPC-->>UI: on-chain confirmed
    UI->>IDX: refetch indexed state
    IDX-->>UI: reconciled view
  end
```

Failure points:

- simulation-to-execution drift window
- allowance tx success but action tx failure (partial completion)
- stale index view after receipt

---

## 2) Failure taxonomy (explicit)

## A. User-driven failures

- `USER_REJECTED_CONNECTION`
- `USER_REJECTED_APPROVAL`
- `USER_REJECTED_EXECUTION`
- `WALLET_DISCONNECTED_MID_FLOW`

## B. RPC/provider failures

- `RPC_TIMEOUT`
- `RPC_RATE_LIMIT`
- `PROVIDER_MISMATCH` (wallet provider vs public client divergence)
- `NONCE_FETCH_OR_FEE_DATA_ERROR`

## C. Chain/execution failures

- `TX_REVERT`
- `INSUFFICIENT_FUNDS_OR_GAS`
- `ALLOWANCE_OK_EXECUTION_FAILED` (partial intent completion)
- `REPLACED_OR_DROPPED_TX`

## D. Indexing/reconciliation failures

- `SUBGRAPH_LAG`
- `SUBGRAPH_STALE_OR_PARTIAL`
- `RECEIPT_CONFIRMED_NOT_VISIBLE_IN_ACTIVITY`
- `INDEXER_TIMEOUT`

## E. UI/orchestration failures

- `STEP_STATE_DESYNC`
- `DUPLICATE_SUBMIT`
- `MODAL_RACE_CONDITION`
- `SAFE_BRANCH_STATUS_GAP`

---

## 3) Ranked failure hotspots + quick wins

Ranking scale:

- **Impact (1-5)**: user harm / blocked conversion
- **Frequency (1-5)**: expected incidence
- **Score = Impact x Frequency**

## 1) Approval + execution orchestration fragmentation (**Score 25 = 5x5**)

Problem:

- One user intent spans 2-3 transactions.
- Current logic split across hooks/modals; duplicate approval prompts and stale step states can occur.

Quick wins:

- Ship shared tx FSM (`idle -> preflight -> approval_token -> approval_permit2 -> sign_execute -> pending -> confirmed -> reconciled`).
- Persist approval checkpoints per `{chainId, owner, token, spender}`.
- Normalize user-cancel copy vs protocol/runtime errors.

## 2) Safe confirmation branch complexity (**Score 20 = 5x4**)

Problem:

- Safe has an extra async leg (Safe service + execution stage) before canonical on-chain receipt waiting.

Quick wins:

- Explicit Safe status states in UI (`queued`, `awaiting-signers`, `executing`, `confirmed`).
- Timeout fallback CTA with deep-link to Safe transaction page.
- Unify telemetry fields for EOA and Safe (`intentId`, `safeTxHash`, `txHash`).

## 3) Post-trade reconciliation lag (**Score 16 = 4x4**)

Problem:

- Chain confirmation arrives before indexers; users can see “success” while balances/activity remain stale.

Quick wins:

- Immediately perform direct on-chain balance read after receipt.
- Display explicit intermediate state `confirmed_on_chain / indexing_pending`.
- Bounded backoff retries by `txHash` before showing durable error.

## 4) Chain readiness heterogeneity across apps (**Score 12 = 4x3**)

Problem:

- Chain checks and switch/add behavior differ between hooks and apps.

Quick wins:

- One shared `canSubmitTx()` preflight gate consumed by all submit CTAs.
- Standard chain mismatch modal + deterministic recovery path.
- Consolidate provider capability checks (EOA/Safe/mobile).

## 5) Simulation-to-execution drift in FAO path (**Score 9 = 3x3**)

Problem:

- Simulations reduce errors but cannot guarantee state at inclusion time.

Quick wins:

- Add simulation TTL + mandatory re-simulate after expiry/user edits.
- Classify drift as dedicated error (`STATE_DRIFT`) instead of generic failure.
- Add guardrails for max slippage/state constraints in action pre-submit.

---

## 4) Recommended telemetry contract (minimum)

Emit at each transaction step:

- `intentId` (stable across all steps)
- `appSurface` (`interface|futarchy-web|fao_interface`)
- `walletType` (`EOA|SAFE`)
- `flowType` (`SWAP|BUY|SELL|RAGEQUIT|APPROVAL`)
- `step` (`CONNECT|CHAIN_READY|APPROVE|SIMULATE|SIGN|SUBMIT|CONFIRM|RECONCILE`)
- `chainId`
- `rpcLabel`
- `txHash` (when known)
- `safeTxHash` (when Safe)
- `errorClass` (`USER|RPC|CHAIN|INDEXING|UI_STATE`)
- `errorCode` (taxonomy code)
- `latencyMs`

This is the minimum needed to verify hotspot reduction after fixes.

---

## 5) Definition of “done” for tx UX (recommended)

Treat transaction UX as complete only when one of the following is true:

1. `receipt_confirmed` + direct on-chain state delta validated, **or**
2. `receipt_confirmed` + indexed activity row reconciled by `txHash`.

Until then, show explicit `pending_reconciliation` state (not silent success).
