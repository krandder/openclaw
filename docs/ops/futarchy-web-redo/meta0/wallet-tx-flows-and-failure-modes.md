# WEBREDO-M0-04 — Wallet/Transaction Flow Map + Failure Modes

Date: 2026-03-02  
Task: T607  
Parent: T595 (META-0)

## Objective

Map wallet connection and transaction flows end-to-end across current Futarchy app surfaces, including:

- wallet connection and chain readiness,
- allowance/approval choreography,
- signing and submission,
- confirmation (EOA and Safe branches),
- post-trade/post-action reconciliation.

Also provide:

- explicit failure taxonomy (`user`, `RPC`, `chain`, `indexing`, `UI state`),
- ranked failure hotspots,
- quick-win mitigations for short-cycle reliability gains.

---

## 1) Current app surfaces and flow anchors

Current app surfaces referenced in this map:

- `interface` (legacy swap/trade flow family)
- `futarchy-web` (`app.futarchy.fi` routes including market/detail flows)
- `fao_interface` (approve-and-call governance/treasury actions)

Flow anchors used consistently:

1. Connect wallet
2. Verify/switch chain
3. Preflight reads (allowance/balance/quote/simulation)
4. Approval path (ERC20 and/or Permit2 where applicable)
5. Sign + submit action tx
6. Confirm on-chain
7. Reconcile UI state with indexer/subgraph and direct reads

---

## 2) Unified lifecycle model (canonical state machine)

All app-specific flows normalize to this canonical lifecycle:

1. `wallet_unconnected`
2. `wallet_connected_chain_unready`
3. `preflight_validated`
4. `approval_required` (optional)
5. `approval_submitted`
6. `approval_confirmed`
7. `execution_signing`
8. `execution_submitted`
9. `execution_confirmed_onchain`
10. `reconciliation_pending`
11. terminal: `reconciled` | `reconciliation_degraded` | `execution_failed`

Design rule: terminal `success` is only valid after reconciliation criteria are met.

---

## 3) Sequence maps (core tx paths)

## 3.1 Wallet connect + chain readiness (all surfaces)

```mermaid
sequenceDiagram
  participant U as User
  participant UI as App UI
  participant WL as Wallet Layer
  participant W as Wallet Provider
  participant RPC as Public Client/RPC

  U->>UI: Connect wallet
  UI->>WL: connect()
  WL->>W: eth_requestAccounts

  alt accepted
    W-->>WL: account[]
    WL->>W: eth_chainId
    alt wrong chain
      WL->>W: wallet_switchEthereumChain
      alt unknown chain
        WL->>W: wallet_addEthereumChain
      end
    end
    WL->>RPC: sanity read (blockNumber)
    WL-->>UI: wallet_ready(account, chainId)
  else rejected or provider busy
    W-->>WL: 4001 / -32002 / provider error
    WL-->>UI: connect_failed(errorCode)
  end
```

## 3.2 Trade path (approval + execute), EOA and Safe

```mermaid
sequenceDiagram
  participant U as User
  participant UI as Markets/Interface UI
  participant TX as Tx Orchestrator
  participant W as Wallet (EOA/Safe)
  participant C as Token+Router Contracts
  participant RPC as RPC/Safe Service

  U->>UI: Confirm trade intent
  UI->>TX: begin(intent)

  TX->>RPC: check allowances + balances
  alt approval required
    TX->>W: request approval signature/tx
    W->>C: approve()
    TX->>RPC: wait approval receipt
  end

  TX->>W: request execution signature
  alt EOA path
    W->>C: execute()
    TX->>RPC: wait tx receipt
  else Safe path
    W-->>TX: safeTxHash
    TX->>RPC: poll safe status
    TX->>RPC: resolve canonical txHash + receipt
  end

  TX-->>UI: execution_confirmed_onchain(txHash)
  UI->>TX: enter reconciliation flow
```

## 3.3 FAO approve-and-call action path

```mermaid
sequenceDiagram
  participant U as User
  participant UI as FAO UI
  participant H as Action Hook
  participant W as Wallet
  participant C as FAO Contracts
  participant RPC as RPC
  participant IDX as Indexer/Subgraph

  U->>UI: Submit action
  UI->>H: validate + build params

  H->>RPC: allowance + preconditions
  alt allowance insufficient
    H->>W: sign approve
    W->>C: approve tx
    H->>RPC: wait receipt
  end

  H->>RPC: optional simulation/static call
  alt simulation fails
    H-->>UI: block submit + reason
  else simulation passes
    H->>W: sign execute
    W->>C: execute tx
    H->>RPC: wait receipt
    H-->>UI: confirmed_onchain
    UI->>IDX: reconcile by txHash/account
  end
```

## 3.4 Post-confirmation reconciliation (shared)

```mermaid
sequenceDiagram
  participant UI as UI State
  participant RPC as On-chain Reads
  participant IDX as Indexer/Subgraph

  UI->>RPC: refresh balances/positions directly
  UI->>IDX: fetch activity/position by txHash + account

  alt index updated and coherent
    IDX-->>UI: records visible + derived values aligned
    UI-->>UI: state = reconciled
  else lag/partial mismatch
    IDX-->>UI: missing/stale/timeout
    UI-->>UI: state = reconciliation_pending or reconciliation_degraded
    UI->>IDX: bounded retry backoff
  end
```

---

## 4) Explicit failure taxonomy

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
- `RPC_FEE_ESTIMATE_FAILED`
- `RPC_NONCE_READ_FAILED`
- `PROVIDER_CLIENT_SPLIT_BRAIN` (wallet provider state diverges from app public client)

## 4.3 Chain/execution failures

- `TX_REVERT`
- `INSUFFICIENT_GAS_FUNDS`
- `UNDERPRICED_OR_REPLACED`
- `TX_DROPPED_FROM_MEMPOOL`
- `APPROVAL_CONFIRMED_EXECUTION_FAILED` (partial completion class)
- `SAFE_EXECUTION_STALLED`

## 4.4 Indexing/reconciliation failures

- `INDEX_LAG`
- `INDEX_TIMEOUT`
- `INDEX_ONCHAIN_MISMATCH`
- `CONFIRMED_TX_NOT_RENDERED`

## 4.5 UI/state-orchestration failures

- `STEP_STATE_DESYNC`
- `DUPLICATE_SUBMIT`
- `STALE_INTENT_REUSED`
- `PREMATURE_SUCCESS_TOAST`
- `SAFE_STATUS_GAP`

## 4.6 Mandatory error payload contract

Every failure shown in UI should include:

- stable `errorCode`,
- `errorDomain` (`USER|RPC|CHAIN|INDEX|UI_STATE`),
- recoverability (`retryable|user_action_required|non_retryable`),
- recommended CTA,
- correlation fields (`intentId`, `chainId`, `txHash`/`safeTxHash` if present).

---

## 5) Ranked failure hotspots (impact × frequency)

Scoring scale:

- Impact: 1–5
- Frequency: 1–5
- Priority score = Impact × Frequency

1. **Approval/execution orchestration drift** — score **25** (5×5)
   - Typical symptom: duplicate prompts, wrong step progression, stale intent reuse.

2. **Safe async confirmation gap** — score **20** (5×4)
   - Typical symptom: `safeTxHash` exists but canonical `txHash`/receipt not surfaced clearly.

3. **Post-confirmation reconciliation lag** — score **16** (4×4)
   - Typical symptom: success appears, but balances/activity remain stale or contradictory.

4. **Chain readiness inconsistency across surfaces** — score **12** (4×3)
   - Typical symptom: one app allows submit while another blocks the same account/chain state.

5. **Simulation-to-execution drift in FAO actions** — score **9** (3×3)
   - Typical symptom: simulation passes, execution later reverts from state movement.

6. **Provider/public-client split-brain** — score **9** (3×3)
   - Typical symptom: wallet/network account indicators mismatch backend reads.

---

## 6) Quick wins (ranked, short-cycle)

1. **Shared tx state machine package (highest ROI)**
   - Enforce one transition graph and one error mapping across all apps.

2. **Single preflight gate (`canSubmitTx`)**
   - Block execution until wallet, chain, preconditions, and intent freshness all pass.

3. **Two-phase success model in UI**
   - Separate `confirmed_on_chain` from `reconciled`; never collapse into one “done” state.

4. **Deterministic approval checkpoint cache**
   - Cache key: `{chainId, owner, token, spender, permitVersion}` to avoid duplicate approval prompts.

5. **Explicit Safe status ladder**
   - `queued -> awaiting_signers -> executing -> confirmed_onchain -> reconciled`.

6. **Bounded reconciliation retries + degraded banner**
   - Make lag visible and actionable; avoid silent stale views after confirmations.

---

## 7) Recommended telemetry minimum (for validation)

Per step event:

- `intentId`
- `appSurface` (`interface|futarchy-web|fao_interface`)
- `walletType` (`EOA|SAFE`)
- `flowType` (`TRADE|APPROVAL|GOV_ACTION`)
- `step` (`CONNECT|CHAIN_READY|PREFLIGHT|APPROVE|SIGN|SUBMIT|CONFIRM|RECONCILE`)
- `chainId`
- `txHash` (when available)
- `safeTxHash` (Safe branch)
- `errorDomain`, `errorCode`
- `latencyMs`

Without this telemetry contract, hotspot ranking quality degrades to anecdotal.

---

## 8) Risks, unknowns, and validation method

Known unknowns:

- exact per-surface connector fallback behavior under WalletConnect relay degradation,
- exact Safe service lag profile under production load,
- real-world frequency distribution per failure class (needs telemetry normalisation).

Primary risks:

- reconciliation ambiguity driving false “success” perception,
- duplicate prompts causing abandonment,
- inconsistent chain gating creating cross-app trust loss.

Validation method:

1. Run deterministic fixture-based E2E flow checks for canonical states.
2. Replay failure injections per taxonomy domain (`USER/RPC/CHAIN/INDEX/UI_STATE`).
3. Correlate telemetry funnel drop-offs with failure classes to re-rank hotspots.
4. Confirm quick-win impact via pre/post metrics:
   - duplicate approval prompt ratio,
   - submit->confirm p95,
   - confirm->reconcile completion rate.

---

## 9) Acceptance mapping (T607)

- **Sequence diagrams or equivalent for core tx paths**
  - Covered in Section 3 (connect/readiness, trade EOA+Safe, FAO approve-and-call, reconciliation).

- **Explicit failure taxonomy (user, RPC, chain, indexing, UI state)**
  - Covered in Section 4 with stable domain-specific failure classes.

- **Ranked failure hotspots with suggested quick wins**
  - Covered in Sections 5 and 6 with prioritized scores and mitigations.
