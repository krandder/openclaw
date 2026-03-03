# WEBREDO-M4-08 — Non-Custodial Transaction Flow E2E Spec

Task: T678  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define the complete non-custodial transaction flow for markets terminal from wallet connection through finalization, including deterministic failure handling and full per-step auditability.

Scope:
- wallet connect/session binding,
- approval/sign/submit/finalize sequence,
- failure modes and user recovery,
- trace IDs and audit records across all steps.

Non-goals:
- custodial signing flows,
- centralized key management,
- chain-specific gas optimization strategy internals.

---

## 2) Wallet/approval/sign/submit/finalize sequence (required)

### 2.1 Canonical step state machine

Transaction flow step states:
- `INIT`
- `WALLET_CONNECTED`
- `PRECHECK_READY`
- `APPROVAL_REQUIRED`
- `APPROVAL_SIGNING`
- `APPROVAL_SUBMITTED`
- `APPROVAL_CONFIRMED`
- `TX_SIGNING`
- `TX_SUBMITTED`
- `TX_PENDING`
- `TX_FINALIZED`
- `TX_FAILED`
- `ABORTED`

Transitions are strictly forward except explicit user restart/reset.

### 2.2 Step 0 — wallet/session binding

Required inputs:
- wallet provider type,
- account address,
- chainId,
- session nonce.

Required checks:
- supported chain validation,
- account permission scope,
- stale session invalidation.

Output:
- `flowId`
- `walletSessionId`
- `traceId.root`

### 2.3 Step 1 — prechecks and quote lock

Prechecks before any signature:
- balance sufficiency,
- allowance sufficiency,
- quote validity (`expiresAt`),
- simulation pass,
- policy/risk checks.

If allowance insufficient:
- transition to `APPROVAL_REQUIRED`.
Else:
- transition directly to `TX_SIGNING`.

### 2.4 Step 2 — approval flow (conditional)

Approval sequence:
1. build approval transaction payload,
2. present deterministic approval summary,
3. request wallet signature,
4. submit to network,
5. wait for required confirmation depth.

Rules:
- approval must be bound to exact token/spender/amount policy,
- approval tx hash recorded before proceeding,
- if approval remains pending beyond timeout, user gets explicit continue/wait/retry choices.

### 2.5 Step 3 — transaction signing

Signing input must include:
- operation payload hash,
- quote/simulation request hash,
- slippage/deadline constraints,
- nonce strategy mode.

User prompt must show:
- operation side + amount,
- max pay/min receive,
- destination contract,
- chain and fee estimate.

### 2.6 Step 4 — submit and pending tracking

On submit:
- capture `txHash` immediately,
- persist `submittedAt`,
- start pending monitor and replacement detection.

Pending tracking states:
- `PENDING_UNMINED`
- `PENDING_REPRICED`
- `PENDING_REPLACED`

### 2.7 Step 5 — finalize

Finalize criteria:
- on-chain success receipt,
- required confirmation threshold met,
- reconciliation pass or acceptable tolerance outcome.

Finalization output:
- `finalStatus` (`success|failed|reverted|unknown`),
- `receiptSummary`,
- `reconciliationResult`,
- user-facing settlement summary.

### 2.8 Deterministic user state persistence

At every step, persist:
- `flowId`
- current step state
- last actionable prompt
- pending tx metadata (if any)

If client refreshes/reconnects, UI must restore exact actionable state.

---

## 3) Failure modes and user recovery paths (required)

### 3.1 Failure taxonomy

Canonical failure classes:
- `WALLET_DISCONNECTED`
- `CHAIN_MISMATCH`
- `USER_REJECTED_SIGNATURE`
- `APPROVAL_REVERTED`
- `TX_REVERTED`
- `TX_DROPPED`
- `QUOTE_EXPIRED`
- `SIMULATION_STALE`
- `NONCE_CONFLICT`
- `RPC_DEGRADED`
- `INDEXER_DELAY`

### 3.2 Recovery path policy by failure class

- `WALLET_DISCONNECTED`:
  - prompt reconnect,
  - resume from last stable step.

- `CHAIN_MISMATCH`:
  - prompt network switch,
  - re-run prechecks before sign.

- `USER_REJECTED_SIGNATURE`:
  - keep flow open in retryable state,
  - no hidden auto-resubmit.

- `APPROVAL_REVERTED` / `TX_REVERTED`:
  - show revert reason key,
  - offer edited retry with fresh simulation.

- `TX_DROPPED` / `NONCE_CONFLICT`:
  - detect replacement candidates,
  - offer rebroadcast or cancel strategy according to wallet capability.

- `QUOTE_EXPIRED` / `SIMULATION_STALE`:
  - hard block submit,
  - force re-quote/re-simulate.

- `RPC_DEGRADED` / `INDEXER_DELAY`:
  - continue with conservative pending state,
  - show delayed finality banner and periodic refresh.

### 3.3 User recovery UX constraints

- recovery actions must be explicit and deterministic,
- never auto-change economic parameters without user confirmation,
- preserve user-entered inputs where safe,
- provide “start new flow” option without losing historical audit.

### 3.4 Timeouts and retries

- signature prompt timeout: 90s soft reminder, 5m hard expiry.
- submit timeout: retry transport up to 3 times with same signed payload.
- confirmation timeout: configurable by chain profile; after timeout mark `unknown` and escalate tracking.

### 3.5 Escalation on stuck/unknown state

Escalate when:
- pending > SLA window,
- conflicting receipts detected,
- reconciliation cannot resolve within SLA.

Escalation actions:
- freeze dependent automated actions,
- emit incident event,
- provide operator context package and user-safe status copy.

---

## 4) Auditability and trace IDs per step (required)

### 4.1 Trace ID model

Every flow must have:
- `traceId.root` (flow-level)
- `traceId.step` (per-state transition)
- `traceId.walletRequest` (per wallet prompt)
- `traceId.networkSubmit` (per tx submission)
- `traceId.reconcile` (post-trade compare)

Trace IDs are immutable and linked by parent-child references.

Propagation requirement:
- every network call, wallet prompt callback, and reconciliation event must include `traceId.root` and the active `traceId.step`; missing trace propagation marks event `UNTRACED_STEP` and blocks terminal success labeling until repaired.

### 4.2 Mandatory audit record per step

Each state transition records:
- `flowId`
- `fromState` / `toState`
- timestamp
- actor (`user|system|operator`)
- trigger (`user_action|wallet_event|network_event|timeout|retry`)
- relevant hashes (`requestHash`, `txHash`, `receiptHash`)
- trace IDs

Fail-closed audit rule:
- if transition audit write fails for any signing/submission/finalization step, flow must move to safe `ABORTED`/`TX_FAILED` path with explicit user message and no further automated progression.

### 4.3 Signed payload and request audit fields

For approval and main tx steps retain:
- payload hash,
- signer address,
- chainId,
- nonce (if available),
- maxFee/maxPriority (if available),
- deadline and slippage constraints.

### 4.4 Privacy and retention constraints

- do not store private keys or raw seed material,
- redact sensitive wallet provider internals from user-visible logs,
- retain structured audit timeline for policy-defined retention window.

### 4.5 Operator/debug retrieval contract

Given `flowId` or `traceId.root`, system must return:
- ordered step timeline,
- wallet prompts and outcomes,
- submission/replacement history,
- reconciliation summary,
- final disposition and open blockers.

---

## 5) Error codes and deterministic messaging

Canonical error codes:
- `FLOW_PRECHECK_FAILED`
- `FLOW_APPROVAL_REQUIRED`
- `FLOW_SIGNATURE_REJECTED`
- `FLOW_SUBMIT_TIMEOUT`
- `FLOW_TX_REVERTED`
- `FLOW_FINALITY_DELAYED`
- `FLOW_RECONCILIATION_PENDING`

Each error must include:
- `errorCode`
- `messageKey`
- `flowId`
- relevant trace ID
- current step state
- suggested recovery action

---

## 6) Telemetry and monitoring events

Required events:
- `tx_flow_started`
- `tx_flow_step_transitioned`
- `tx_flow_wallet_prompted`
- `tx_flow_submitted`
- `tx_flow_replaced`
- `tx_flow_finalized`
- `tx_flow_failed`
- `tx_flow_recovery_action_taken`

Core dimensions:
- marketId
- operation
- chainId
- finalStatus
- failureClass
- totalFlowDurationMs

---

## 7) Validation scenarios

1. Approval-required happy path:
   - connect -> precheck -> approval -> sign -> submit -> finalize success.
2. User rejects signature:
   - deterministic recovery prompt, no silent retries.
3. Dropped tx then replacement:
   - replacement detected and flow audit chain preserved.
4. Quote expires before sign:
   - hard block submit and force re-quote/simulate.
5. Finality delayed with indexer lag:
   - conservative pending state + escalation after SLA.

---

## 8) Acceptance mapping

- **Wallet/approval/sign/submit/finalize sequence** → Section 2 defines complete step model and deterministic transitions.
- **Failure modes and user recovery paths** → Section 3 defines taxonomy, explicit recovery behavior, timeout/retry, and escalation.
- **Auditability and trace IDs per step** → Section 4 defines trace model, mandatory audit fields, retention/privacy, and retrieval contract.
