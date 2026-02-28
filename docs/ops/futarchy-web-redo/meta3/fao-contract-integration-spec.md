# WEBREDO-M3-02 — FAO Live Contract Integration Spec (Sale + Holdings)

Date: 2026-02-26  
Task: T658  
Parent: T598 (META-3)

## Objective

Define an implementation-ready contract integration plan for FAO sale and holdings flows with chain-aware preflight safety checks, deterministic failure/retry/confirmation handling, and explicit event reconciliation requirements.

---

## 1) Scope and principles

In scope:
- read paths needed for sale quoting/eligibility and holdings surfaces,
- write paths for buy/sell/ragequit (or equivalent exit action),
- allowance/approval orchestration,
- transaction confirmation and post-confirmation reconciliation.

Principles:
- chain-aware safety checks are mandatory before any write.
- no silent failures; every failure maps to a typed user-visible state.
- reconcile UI state from authoritative on-chain events, not optimistic assumptions.
- preserve raw token precision end-to-end (base units/wei).

---

## 2) Chain-aware integration model

Supported chain set is runtime-configured and explicit (no implicit fallback).

Per-chain runtime contract map must define:
- chain id
- contract addresses (sale, token, treasury, optional ragequit adapter)
- ABI version id
- block confirmation policy
- finality/reorg tolerance settings

Safety gates by chain:
- reject writes on unsupported chain id.
- enforce expected contract bytecode hash or deployment version marker (where available).
- block writes when chain health is `critical` unless operator override policy explicitly allows degraded operation.

---

## 3) Read/write method matrix with preconditions (required)

## 3.1 Read methods

- `readSaleConfig()`
  - purpose: fetch sale parameters and status windows
  - preconditions: supported chain + configured sale contract
  - failure handling: degrade panel; disable writes if config unavailable

- `readQuote(side, amountRaw)`
  - purpose: deterministic quote for buy/sell/ragequit preview
  - preconditions: valid side; amount > 0; sale active (or explicit post-sale behavior)
  - failure handling: show `quote_unavailable` and guard submit

- `readAccountBalances(account)`
  - purpose: base token/stable balance, FAO token balance
  - preconditions: connected account (or anonymous read mode if supported)
  - failure handling: show stale/unknown balances with timestamp

- `readAllowance(owner, spender)`
  - purpose: determine approval requirement
  - preconditions: token + spender known
  - failure handling: treat as unknown; block direct submit until resolved

- `readHoldingsSnapshot(account)`
  - purpose: holdings breakdown, cost basis inputs, claimable/locked amounts
  - preconditions: connected account for private detail
  - failure handling: switch to aggregate fallback and stale indicator

- `readClaimableOrExitPreview(account, amountRaw)`
  - purpose: preview output for ragequit/exit flow
  - preconditions: account + amount valid; action enabled by config
  - failure handling: disable confirmation and show retry CTA

## 3.2 Write methods

- `approve(spender, amountRaw)`
  - purpose: set token allowance
  - preconditions:
    - wallet connected
    - supported chain
    - allowance insufficient
    - amountRaw > 0
  - guardrails:
    - require explicit approval scope display (`exact` vs `max`)
    - warn for unlimited approval

- `buy(amountInRaw, minOutRaw, deadline?)`
  - purpose: execute buy on sale contract
  - preconditions:
    - all chain/account gates pass
    - allowance sufficient (or native path exempt)
    - quote freshness within threshold
    - slippage bounds set
  - guardrails:
    - if quote stale, require refresh before submit
    - enforce minOut from latest accepted quote

- `sell(amountInRaw, minOutRaw, deadline?)`
  - purpose: execute sell
  - preconditions: same as buy + sufficient token balance
  - guardrails:
    - show realized/unrealized impact estimate pre-submit

- `ragequit(amountInRaw, minOutRaw?, deadline?)` (if enabled)
  - purpose: controlled exit path
  - preconditions:
    - feature flag enabled
    - explicit risk disclosure acknowledged
    - sufficient balance and valid preview
  - guardrails:
    - second confirmation step for irreversible/impactful exits

- `claim(...)` (if sale/vesting model supports)
  - purpose: claim claimable allocations/rewards
  - preconditions: claimable > 0, account eligible
  - guardrails: idempotent submit protections in UI

---

## 4) Transaction state machine and confirmation handling

Canonical tx states:
- `idle`
- `preflight_blocked`
- `awaiting_signature`
- `signature_rejected`
- `submitted_pending`
- `safe_pending_execution` (safe-specific)
- `confirming`
- `confirmed`
- `reconcile_pending`
- `reconcile_ok`
- `reconcile_mismatch`
- `failed`

Rules:
- transition from `submitted_pending` to `confirmed` requires chain receipt success.
- transition to `reconcile_ok` requires event/state reconciliation (Section 6), not just receipt.
- Safe path must preserve `safe_pending_execution` sentinel behavior until on-chain execution hash is confirmed.

Confirmation policy:
- chain-specific confirmation depth (e.g., N blocks) before marking durable confirmed.
- if tx is replaced/cancelled, emit explicit replacement state and rebind tracking to replacement hash.
- on app reload, recover tx state from persisted tx reference + chain receipts/events.

---

## 5) Failure and retry handling (required)

## 5.1 Failure taxonomy

- `wallet_not_connected`
- `wrong_chain`
- `insufficient_balance`
- `allowance_required`
- `quote_stale`
- `simulation_failed`
- `user_rejected_signature`
- `rpc_submit_failed`
- `tx_reverted`
- `confirmation_timeout`
- `reorg_detected`
- `reconciliation_failed`
- `indexer_lag_critical`

Each failure class must map to:
- stable error code
- user-facing explanation
- retryability (`retryable`/`non_retryable`)
- recommended next action

## 5.2 Retry policy

- pre-submit failures (`quote_stale`, transient RPC read failure): immediate retry allowed after refresh.
- submit failures (`rpc_submit_failed`): bounded exponential backoff with jitter.
- confirmation timeout: continue background tracking and offer “resume tracking”.
- reconciliation failures: retry reconciliation job up to configured cap before escalating to operator path.

Never auto-resubmit write transactions after user signature rejection.

## 5.3 Idempotency and duplicate protection

- maintain per-action idempotency key for UI submission session.
- disable duplicate submit while tx in `awaiting_signature|submitted_pending|confirming`.
- if duplicate detected from external wallet race, reconcile to latest canonical tx hash and warn user.

---

## 6) Event reconciliation requirements (required)

## 6.1 Reconciliation sources

Primary:
- on-chain logs for sale/token/ragequit contracts.

Secondary:
- indexer/subgraph materialized views.

Policy:
- on-chain event/receipt truth is authoritative when conflict exists.
- indexer may lag; lag must be surfaced with freshness state.

## 6.2 Reconciliation checkpoints

For each write tx, reconcile at minimum:
- expected event emitted with matching account and amounts,
- balance/allowance deltas align with emitted event,
- holdings snapshot updated to include transaction effect,
- activity feed entry created with tx hash and outcome.

## 6.3 Reconciliation outcome states

- `reconcile_ok`: all required checks pass.
- `reconcile_partial`: on-chain confirmed but indexer lag prevents full materialization; show degraded freshness.
- `reconcile_mismatch`: contradictory deltas or missing critical event; operator escalation required.

## 6.4 Reorg handling

- monitor finalized depth window for reorg signals.
- if reorg invalidates prior confirmed tx, rollback optimistic holdings mutation and emit `reorg_detected` + recompute snapshots.

---

## 7) Holdings model and update contract

Holdings panel must be derived from:
- on-chain balances (authoritative value)
- contract-derived claimable/locked values
- event-derived activity timeline
- optional cost-basis source for PnL approximation (explicitly labeled)

Update cadence:
- immediate refresh on tx state transition to `confirmed`
- deferred reconciliation refresh for indexer-dependent fields
- periodic background refresh with freshness indicators (`fresh|stale|degraded|unknown`)

---

## 8) Safety guard checklist before write

Must pass all before enabling submit:
- wallet connected and account present
- chain supported and matches configured deployment
- contracts resolved and healthy
- amount valid and within user balance constraints
- quote/simulation fresh and within slippage limits
- allowance satisfied (or approval step complete)
- dependency health not `critical` for required services

If any check fails, submit action remains disabled with explicit reason.

---

## 9) Telemetry and audit requirements

Required events:
- `fao.contract.read_failed`
- `fao.tx.preflight_blocked`
- `fao.tx.submitted`
- `fao.tx.confirmed`
- `fao.tx.reconciled`
- `fao.tx.reconcile_mismatch`
- `fao.tx.retry_invoked`

Payload minimum:
- chain id
- action type (`approve|buy|sell|ragequit|claim`)
- tx hash (when available)
- correlation id
- freshness/health state
- error code (if failed)

Privacy:
- never log secrets or full sensitive wallet metadata beyond required on-chain identifiers.

---

## 10) Implementation handoff checklist

- typed contract adapters generated/validated per chain.
- method matrix mapped to feature hooks/services.
- tx state machine implemented with persisted resume support.
- reconciliation workers/checkpoints implemented and tested.
- failure taxonomy integrated into UX copy/state components.
- E2E scenarios cover approve/buy/sell/ragequit success + key failure classes.

---

## 11) Acceptance mapping

This spec satisfies T658 acceptance by defining:

- **Read/write method matrix with preconditions**: explicit read and write operation matrix with guardrails and preflight criteria.
- **Failure/retry/confirmation handling**: canonical tx state machine, failure taxonomy, retry policy, and confirmation rules.
- **Event reconciliation requirements**: authoritative source policy, reconciliation checkpoints/outcomes, and reorg-aware recovery behavior.
