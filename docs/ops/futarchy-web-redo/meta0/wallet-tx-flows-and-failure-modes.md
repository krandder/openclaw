# WEBREDO-M0-04 — Wallet/Transaction Flow Map + Failure Modes

Date: 2026-03-02  
Task: T607  
Parent: T595 (META-0)  
Status: Execution-ready

## Objective

Map wallet and transaction flows end-to-end across current Futarchy app surfaces, including:

- wallet connection and chain readiness,
- approval choreography,
- signing and submission,
- confirmation (EOA and Safe),
- post-trade reconciliation.

Also define:

- explicit failure taxonomy (user, RPC, chain, indexing, UI state),
- ranked failure hotspots,
- practical quick wins for immediate reliability gains.

---

## 1) Scope and app surfaces

Primary app surfaces evaluated:

- `interface`
- `futarchy-web`
- `fao_interface`

Flow anchors used for this map:

- wallet/provider bootstrapping and chain checks
- allowance + approval paths
- tx execution paths (EOA and Safe)
- receipt waiting and state transitions
- index/subgraph reconciliation after on-chain success

---

## 2) Canonical end-to-end transaction model

All tx flows normalize to this lifecycle:

1. `wallet_unconnected`
2. `wallet_connected_chain_unready`
3. `preflight_validated`
4. `approval_required?`
5. `approval_submitted`
6. `approval_confirmed`
7. `execution_signing`
8. `execution_submitted`
9. `execution_confirmed_onchain`
10. `reconciliation_pending`
11. `reconciled` OR `reconciliation_degraded`

This model should be shared across apps even if UX differs per surface.

---

## 3) Core sequence flows (equivalent diagrams)

## 3.1 Wallet connect + chain readiness

```mermaid
sequenceDiagram
  participant U as User
  participant UI as App UI
  participant WL as Wallet Layer
  participant W as Wallet
  participant RPC as RPC/Public Client

  U->>UI: Connect wallet
  UI->>WL: connect()
  WL->>W: eth_requestAccounts

  alt Accepted
    W-->>WL: account[]
    WL->>W: eth_chainId
    alt Wrong chain
      WL->>W: wallet_switchEthereumChain
      alt Unknown chain
        WL->>W: wallet_addEthereumChain
      end
    end
    WL-->>UI: signer + chain ready
  else Rejected/Pending/Error
    W-->>WL: 4001 / -32002 / provider error
    WL-->>UI: connect_failed(reason)
  end
```

## 3.2 Swap intent path (approval + execution, EOA and Safe)

```mermaid
sequenceDiagram
  participant U as User
  participant UI as Swap UI
  participant TX as Tx Orchestrator
  participant W as Wallet (EOA/Safe)
  participant C as Contracts (ERC20/Permit2/Router)
  participant RPC as RPC + Safe service

  U->>UI: Confirm swap
  UI->>TX: startIntent(intentId)

  TX->>RPC: read allowance(token->Permit2)
  alt allowance insufficient
    TX->>W: sign approve ERC20
    W->>C: approve tx
    TX->>RPC: wait receipt
  end

  TX->>RPC: read Permit2 allowance(owner/token->router)
  alt permit2 insufficient/expired
    TX->>W: sign Permit2 approve
    W->>C: permit2 tx
    TX->>RPC: wait receipt
  end

  TX->>W: sign execute swap
  alt EOA
    W->>C: execute tx
    TX->>RPC: wait tx receipt
  else Safe
    W-->>TX: SAFE_TRANSACTION_SENT(safeTxHash)
    TX->>RPC: poll Safe status
    TX->>RPC: resolve canonical txHash + receipt
  end

  TX-->>UI: confirmed_on_chain(txHash)
  UI->>TX: start reconciliation
```

## 3.3 FAO approve-and-call path

```mermaid
sequenceDiagram
  participant U as User
  participant UI as FAO Panel
  participant H as ApproveAndCall Hook
  participant W as Wallet
  participant C as FAO Contracts
  participant RPC as RPC
  participant IDX as Indexer/Subgraph

  U->>UI: Submit action
  UI->>H: validate + build params

  H->>RPC: allowance check
  alt allowance insufficient
    H->>W: sign approve
    W->>C: approve tx
    H->>RPC: wait receipt
  end

  H->>RPC: optional simulate()
  alt simulation fails
    H-->>UI: block submit + show reason
  else simulation passes
    H->>W: sign execute
    W->>C: execute tx
    H->>RPC: wait receipt
    H-->>UI: confirmed_on_chain
    UI->>IDX: refetch by txHash/account
  end
```

## 3.4 Post-trade reconciliation (common)

```mermaid
sequenceDiagram
  participant UI as App UI
  participant TX as Tx State Layer
  participant RPC as On-chain reads
  participant IDX as Subgraph/Indexer

  TX-->>UI: execution_confirmed_onchain(txHash)
  UI->>RPC: refresh balances/positions directly
  UI->>IDX: query trade/position by txHash + account

  alt index updated
    IDX-->>UI: row visible + derived stats updated
    UI->>TX: state = reconciled
  else index lag/error
    UI->>TX: state = reconciliation_pending/degraded
    UI->>IDX: retry with bounded backoff
  end
```

---

## 4) Failure taxonomy (explicit)

## 4.1 User-domain failures

- `USER_REJECTED_CONNECTION`
- `USER_REJECTED_APPROVAL`
- `USER_REJECTED_SIGNATURE`
- `USER_REJECTED_EXECUTION`
- `WALLET_DISCONNECTED_MID_FLOW`

## 4.2 RPC/provider failures

- `RPC_TIMEOUT`
- `RPC_RATE_LIMIT`
- `RPC_UNAVAILABLE`
- `PROVIDER_STATE_MISMATCH` (wallet provider vs app public client divergence)
- `FEE_DATA_UNAVAILABLE`
- `NONCE_FETCH_FAILED`

## 4.3 Chain/execution failures

- `TX_REVERT`
- `INSUFFICIENT_FUNDS_FOR_GAS`
- `TX_UNDERPRICED_OR_REPLACED`
- `TX_DROPPED`
- `ALLOWANCE_CONFIRMED_EXECUTION_FAILED` (partial-completion class)

## 4.4 Indexing/reconciliation failures

- `INDEX_LAG`
- `INDEX_INCONSISTENT_WITH_RECEIPT`
- `TX_CONFIRMED_NOT_VISIBLE_IN_ACTIVITY`
- `INDEX_QUERY_TIMEOUT`

## 4.5 UI/state orchestration failures

- `STEP_STATE_DESYNC`
- `DUPLICATE_SUBMIT`
- `STALE_INTENT_REUSED`
- `SAFE_STATUS_GAP`
- `SUCCESS_SHOWN_BEFORE_RECONCILIATION`

## 4.6 Failure policy expectations

For every failure class, UI should emit:

- stable `errorCode`,
- recoverability class (`retryable`, `user_action_required`, `non_retryable`),
- recommended action CTA,
- telemetry with `intentId` and current tx step.

---

## 5) Ranked failure hotspots + quick wins

Scoring model:

- Impact: 1–5
- Frequency: 1–5
- Score = Impact × Frequency

## 5.1 Hotspot ranking

1. **Multi-step approval/execution orchestration drift** — Score **25** (5×5)
   - Symptom: duplicate approval prompts, wrong step labels, partial completion confusion.
2. **Safe branch async complexity** — Score **20** (5×4)
   - Symptom: safeTxHash known but canonical txHash/receipt delayed; user sees ambiguous pending.
3. **Post-confirmation reconciliation lag** — Score **16** (4×4)
   - Symptom: success toast appears but balances/history still stale.
4. **Chain readiness inconsistency across apps** — Score **12** (4×3)
   - Symptom: submit enabled in one surface, blocked/rejected in another.
5. **Simulation-to-execution state drift (FAO)** — Score **9** (3×3)
   - Symptom: simulation passes, execution fails due to changed state.
6. **RPC/provider split-brain behavior** — Score **9** (3×3)
   - Symptom: wallet network/account differs from app assumptions.

## 5.2 Quick wins (0–2 sprints)

1. **Shared tx state machine package** (highest ROI)
   - unify state transitions and error mapping across all apps.
2. **Deterministic approval checkpoint cache**
   - key by `{chainId, owner, token, spender, permitVersion}` to avoid redundant prompts.
3. **Explicit Safe statuses in UI**
   - `queued`, `awaiting_signers`, `executing`, `confirmed_onchain`.
4. **Split success into two phases**
   - `confirmed_on_chain` and `reconciled` (never collapse these).
5. **Single preflight gate (`canSubmitTx`)**
   - enforce wallet connected + correct chain + provider health + intent freshness.
6. **Bounded reconciliation retries with visible degraded state**
   - avoid silent stale UI after confirmed tx.

---

## 6) Recommended minimum telemetry contract

Per intent/step event:

- `intentId`
- `appSurface` (`interface|futarchy-web|fao_interface`)
- `walletType` (`EOA|SAFE`)
- `flowType` (`SWAP|BUY|SELL|RAGEQUIT|APPROVAL`)
- `step` (`CONNECT|CHAIN_READY|APPROVE|SIMULATE|SIGN|SUBMIT|CONFIRM|RECONCILE`)
- `chainId`
- `txHash` (when available)
- `safeTxHash` (when Safe)
- `errorDomain` (`USER|RPC|CHAIN|INDEX|UI_STATE`)
- `errorCode`
- `latencyMs`

Without this, hotspot ranking cannot be validated empirically.

---

## 7) Operational definition of tx UX completion

A transaction flow is considered complete only when one is true:

1. on-chain receipt confirmed **and** direct state delta validated, or
2. on-chain receipt confirmed **and** indexed activity/position reconciliation completed.

Until then, UI state must remain `reconciliation_pending` or `reconciliation_degraded`.

---

## 8) Acceptance mapping (T607)

- **Sequence diagrams or equivalent for core tx paths**
  - Covered in Section 3 (wallet readiness, swap EOA/Safe, FAO approve-and-call, reconciliation).

- **Explicit failure taxonomy (user, RPC, chain, indexing, UI state)**
  - Covered in Section 4 with stable failure classes and handling expectations.

- **Ranked failure hotspots with suggested quick wins**
  - Covered in Section 5 with scored ranking and prioritized remediation steps.
