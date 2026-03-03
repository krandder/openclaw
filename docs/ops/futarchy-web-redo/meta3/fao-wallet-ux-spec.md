# WEBREDO-M3-06 FAO Wallet UX Spec (Chain Mismatch, Allowance, Signature, Connection Edge Cases)

Date: 2026-03-03  
Task: T662  
Parent: T598 (META-3)  
Status: Execution-ready  
Owner: META-3 FAO product + wallet/tx experience  
Depends on: WEBREDO-M3-01 app migration, WEBREDO-M3-02 contract integration, WEBREDO-M3-03 quoter panel, META-1 shared wallet/tx/error taxonomy  
Scope: `apps/fao` wallet prerequisite UX for `/sale` and `/holdings` write actions

## 1) Purpose

Define deterministic wallet prerequisite UX before any FAO write transaction so users can safely and predictably move through:
- wallet connection
- network compatibility
- token allowance readiness
- signature requests and outcomes

This spec focuses on UX-state contracts and messaging standards, not connector internals.

## 2) In scope and non-goals

In scope:
- deterministic wallet prerequisite state machine and transition guards
- chain mismatch detection + remediation flow
- allowance UX for exact/buffer approvals and zero-reset tokens
- signature request lifecycle UX and message standards
- edge-case handling for disconnects, account changes, stale prerequisites, and duplicate prompts

Out of scope:
- protocol math/quote logic (covered by quoter spec)
- low-level wallet SDK implementation
- visual design tokens, iconography, and motion details

## 3) Product principles

1. **Fail closed on uncertainty**: if prerequisite confidence is degraded, block submit until remediation is complete.
2. **One active required action at a time**: user sees one primary wallet action (connect/switch/approve/sign) with deterministic next step.
3. **Never imply completion before confirmation**: optimistic labels are allowed only for in-flight states, never terminal success.
4. **No hidden wallet assumptions**: any account/chain/session drift invalidates stale prerequisite checks.
5. **Copy is explicit and actionable**: every blocking state explains what happened and exactly what to do next.

## 4) Deterministic prerequisite state machine

### 4.1 Canonical state model

The wallet prerequisite machine is separate from quote and tx-confirmation machines; tx submission is blocked until this machine reaches `ready_for_submit`.

Canonical states (single active state at a time):
- `idle` — no user intent selected yet
- `needs_connection` — no wallet session available
- `needs_supported_chain` — connected but active chain unsupported
- `needs_chain_switch` — chain supported globally, but not the selected market chain
- `checking_prereqs` — validating account/chain/balance/allowance freshness
- `needs_allowance` — approval transaction required for action token
- `allowance_pending_wallet` — waiting for user to sign approval in wallet
- `allowance_pending_chain` — approval submitted, waiting for inclusion/reconciliation
- `needs_signature` — all non-signature prerequisites passed, ready to request main tx signature
- `signature_pending_wallet` — wallet prompt open/waiting for user decision
- `signature_submitted` — tx hash received, handoff to tx lifecycle
- `blocked_recoverable` — deterministic issue with known user action
- `blocked_terminal` — action unavailable due to policy/system hard stop
- `ready_for_submit` — all prerequisites currently valid; submit CTA enabled

Implementation note:
- `ready_for_submit` is ephemeral and must be recomputed on every relevant change event.

### 4.2 State invariants

State invariants that must hold:
- If wallet disconnected => only `needs_connection` or `idle` allowed.
- If chain unsupported => cannot enter `checking_prereqs` or beyond.
- If chain mismatch => cannot enter `needs_allowance` or beyond.
- If allowance unknown/stale for approval-requiring flow => cannot enter `needs_signature`.
- If prerequisite timestamp exceeds freshness TTL => transition back to `checking_prereqs`.
- At most one wallet request is active (`allowance_pending_wallet` XOR `signature_pending_wallet`).

### 4.3 Trigger events

Minimum event set driving transitions:
- `INTENT_SELECTED(actionType, marketChainId, token, amount)`
- `WALLET_CONNECTED(account, walletType)`
- `WALLET_DISCONNECTED`
- `ACCOUNT_CHANGED(account)`
- `CHAIN_CHANGED(chainId)`
- `CONNECT_REJECTED`
- `SWITCH_CHAIN_REQUESTED(targetChainId)`
- `SWITCH_CHAIN_SUCCEEDED(chainId)`
- `SWITCH_CHAIN_REJECTED`
- `PREREQ_CHECK_STARTED`
- `PREREQ_CHECK_PASSED(prereqSnapshot)`
- `PREREQ_CHECK_FAILED(reasonCode)`
- `ALLOWANCE_REQUIRED(requiredAmount, currentAllowance)`
- `ALLOWANCE_NOT_REQUIRED`
- `ALLOWANCE_SIGN_REQUESTED`
- `ALLOWANCE_SIGN_REJECTED`
- `ALLOWANCE_TX_SUBMITTED(txHash)`
- `ALLOWANCE_TX_CONFIRMED`
- `ALLOWANCE_TX_FAILED(errorCode)`
- `SIGN_REQUESTED`
- `SIGN_REJECTED`
- `SIGN_TX_SUBMITTED(txHash)`
- `SIGN_FAILED(errorCode)`
- `TIMEOUT(stage)`

### 4.4 Transition contract (deterministic)

Required deterministic transitions:
- `idle` + `INTENT_SELECTED` -> `needs_connection` if disconnected else chain gate states.
- `needs_connection` + `WALLET_CONNECTED` -> `needs_supported_chain` or `needs_chain_switch` or `checking_prereqs`.
- `needs_supported_chain` + `CHAIN_CHANGED` to supported chain -> `checking_prereqs` if market chain matches else `needs_chain_switch`.
- `needs_chain_switch` + `SWITCH_CHAIN_SUCCEEDED` -> `checking_prereqs`.
- `checking_prereqs` + `ALLOWANCE_REQUIRED` -> `needs_allowance`.
- `checking_prereqs` + `ALLOWANCE_NOT_REQUIRED` -> `needs_signature` then `ready_for_submit`.
- `needs_allowance` + user CTA -> `allowance_pending_wallet`.
- `allowance_pending_wallet` + `ALLOWANCE_TX_SUBMITTED` -> `allowance_pending_chain`.
- `allowance_pending_chain` + `ALLOWANCE_TX_CONFIRMED` -> `checking_prereqs` (revalidate, do not skip).
- `needs_signature` + user CTA -> `signature_pending_wallet`.
- `signature_pending_wallet` + `SIGN_TX_SUBMITTED` -> `signature_submitted`.
- Any in-flight state + `WALLET_DISCONNECTED|ACCOUNT_CHANGED|CHAIN_CHANGED` -> `checking_prereqs` or earlier required gate state.

Blocking transitions:
- Any `*_REJECTED` event returns to prior actionable state (`needs_connection`, `needs_chain_switch`, `needs_allowance`, or `needs_signature`) with non-terminal guidance copy.
- Non-recoverable policy errors (`ACTION_DISABLED`, `CHAIN_UNSUPPORTED_GLOBAL`, `REGION_RESTRICTED`) -> `blocked_terminal`.

### 4.5 Prerequisite freshness policy

Prereq snapshot includes:
- `account`
- `chainId`
- `marketChainId`
- `allowanceRaw` + `requiredRaw`
- `balanceRaw` (when used for immediate gate copy)
- `checkedAtMs`
- `sourceBlock`

Freshness defaults:
- allowance/balance used for write gating: fresh <= 30s
- chain/account binding: immediate invalidation on any provider event

If stale:
- set state `checking_prereqs`
- disable submit
- show `Refresh prerequisites` CTA (auto-trigger + manual retry)

### 4.6 Deterministic guard precedence (must-implement)

To avoid race-condition ambiguity, all events must be reduced with this fixed precedence before transition logic runs:
1. **Session integrity guards**: `WALLET_DISCONNECTED`, `ACCOUNT_CHANGED`, `CHAIN_CHANGED`
2. **Policy hard-block guards**: `CHAIN_UNSUPPORTED_GLOBAL`, `ACTION_DISABLED`, region/compliance blocks
3. **Chain-target guards**: `needs_supported_chain` / `needs_chain_switch`
4. **Freshness guards**: stale prereq snapshot forces `checking_prereqs`
5. **Allowance guards**: `ALLOWANCE_REQUIRED` gate
6. **Signature guards**: `needs_signature` / `ready_for_submit`

Reducer requirements:
- For one input event batch, evaluate guards exactly once in precedence order and emit one resulting state.
- If multiple guards match, highest-precedence guard wins deterministically.
- Lower-precedence state transitions in the same cycle are ignored and must be retried by the next event tick after the winning guard resolves.
- Implementations must log `winningGuard` for each state transition to aid audit/debug.

### 4.7 Deterministic decision matrix (normative)

When evaluating a user intent tick, apply the first matching rule below and stop (first-match-wins):

1. If `wallet.connected === false` -> `needs_connection`
2. Else if `chain.supported === false` -> `needs_supported_chain`
3. Else if `wallet.chainId !== intent.marketChainId` -> `needs_chain_switch`
4. Else if `policy.blockedReason != null` -> `blocked_terminal`
5. Else if `prereqSnapshot.missingOrStale === true` -> `checking_prereqs`
6. Else if `allowance.required === true` -> `needs_allowance`
7. Else -> `ready_for_submit`

Normative constraint:
- A state transition caused by a higher rule MUST clear lower-stage pending artifacts (`pendingPromptId`, stale quote pointer, staged action copy) before rendering the next frame.

### 4.8 Transition map (normative quick-reference)

Use this table as the deterministic contract for QA snapshots and reducer unit tests.

- `*` means “any state”
- `->` target is mandatory unless a higher-precedence guard in §4.6 fires first

- `idle` + `INTENT_SELECTED` -> `needs_connection | needs_supported_chain | needs_chain_switch | checking_prereqs`
- `needs_connection` + `WALLET_CONNECTED` -> `needs_supported_chain | needs_chain_switch | checking_prereqs`
- `needs_connection` + `CONNECT_REJECTED` -> `needs_connection`
- `needs_supported_chain` + `CHAIN_CHANGED(supported)` -> `needs_chain_switch | checking_prereqs`
- `needs_supported_chain` + `CHAIN_CHANGED(unsupported)` -> `needs_supported_chain`
- `needs_chain_switch` + `SWITCH_CHAIN_REQUESTED` -> `needs_chain_switch` (show in-progress UI)
- `needs_chain_switch` + `SWITCH_CHAIN_SUCCEEDED` -> `checking_prereqs`
- `needs_chain_switch` + `SWITCH_CHAIN_REJECTED` -> `needs_chain_switch`
- `checking_prereqs` + `ALLOWANCE_REQUIRED` -> `needs_allowance`
- `checking_prereqs` + `ALLOWANCE_NOT_REQUIRED` -> `needs_signature`
- `checking_prereqs` + `PREREQ_CHECK_FAILED(recoverable)` -> `blocked_recoverable`
- `checking_prereqs` + `PREREQ_CHECK_FAILED(terminal)` -> `blocked_terminal`
- `needs_allowance` + `ALLOWANCE_SIGN_REQUESTED` -> `allowance_pending_wallet`
- `allowance_pending_wallet` + `ALLOWANCE_SIGN_REJECTED` -> `needs_allowance`
- `allowance_pending_wallet` + `ALLOWANCE_TX_SUBMITTED` -> `allowance_pending_chain`
- `allowance_pending_chain` + `ALLOWANCE_TX_CONFIRMED` -> `checking_prereqs`
- `allowance_pending_chain` + `ALLOWANCE_TX_FAILED` -> `needs_allowance`
- `needs_signature` + `SIGN_REQUESTED` -> `signature_pending_wallet`
- `signature_pending_wallet` + `SIGN_REJECTED` -> `needs_signature`
- `signature_pending_wallet` + `SIGN_TX_SUBMITTED` -> `signature_submitted`
- `signature_pending_wallet` + `SIGN_FAILED(ambiguous)` -> `blocked_recoverable`
- `signature_submitted` + `TX_LIFECYCLE_HANDOFF_ACK` -> `signature_submitted` (terminal for prerequisite machine)
- `blocked_recoverable` + `INTENT_SELECTED|RETRY` -> `checking_prereqs`
- `blocked_terminal` + `INTENT_SELECTED|RETRY` -> `blocked_terminal` unless blocking condition cleared
- `ready_for_submit` + `SIGN_REQUESTED` -> `signature_pending_wallet`
- `ready_for_submit` + `TIMEOUT(prereqStale)` -> `checking_prereqs`
- `*` + `WALLET_DISCONNECTED` -> `needs_connection`
- `*` + `ACCOUNT_CHANGED` -> `checking_prereqs`
- `*` + `CHAIN_CHANGED` -> `needs_supported_chain | needs_chain_switch | checking_prereqs`

## 5) Chain mismatch remediation flow

### 5.1 Mismatch taxonomy

Use deterministic reason codes:
- `CHAIN_UNSUPPORTED_GLOBAL` — current chain not supported by app
- `CHAIN_UNAVAILABLE_FOR_ROUTE` — supported chain, but current route/action unavailable
- `CHAIN_MISMATCH_MARKET_CONTEXT` — route targets different chain than connected wallet
- `SWITCH_CHAIN_REJECTED_BY_USER`
- `SWITCH_CHAIN_FAILED_PROVIDER`
- `SWITCH_CHAIN_PENDING_TIMEOUT`

### 5.2 UX flow steps

1. Detect mismatch before any approval/sign prompt.
2. Block write CTA and show mismatch banner with current + required network names and chain IDs.
3. Primary CTA: `Switch network`.
4. Secondary CTA: `Change market` (if multi-chain market selector exists).
5. If wallet cannot switch programmatically, show `Open wallet and switch manually` fallback.
6. On successful switch, run `checking_prereqs` before enabling any next action.

### 5.3 Copy standards for chain mismatch

Required copy patterns:
- Title: `Wrong network for this action`
- Body: `This action is on {requiredNetwork} (chain {requiredChainId}), but your wallet is on {currentNetwork} (chain {currentChainId}). Switch network to continue.`
- Recovery on rejection: `Network switch was canceled. Your funds are unchanged.`
- Recovery on provider failure: `Could not switch automatically. Switch to {requiredNetwork} in your wallet and retry.`

Disallowed copy:
- “Something went wrong” without action guidance
- ambiguous “Try again” without target network context

### 5.4 Safety rules

- Never auto-switch network without explicit user click.
- Never queue approval/signature request while mismatch exists.
- Clear stale wallet prompts when chain changes during pending request.
- If chain changes after quote generation, require quote/prereq refresh before submit.

Remediation determinism requirements:
- repeated `Switch network` attempts must target the same `requiredChainId` until intent changes,
- if wallet reports switch success but provider event does not reflect required chain within timeout, state becomes `blocked_recoverable` with reason `SWITCH_CHAIN_PENDING_TIMEOUT`.

## 6) Allowance UX contract

### 6.1 Allowance decision policy

For approval-based actions, determine required approval mode:
- `none` (allowance already sufficient)
- `exact` (`approve(requiredRaw)`)
- `bounded_buffer` (`approve(requiredRaw + policyBuffer)` when enabled by policy)
- `zero_reset_then_set` for non-standard ERC-20s requiring reset

Expose selected mode in telemetry and internal audit object.

### 6.2 Allowance step UX

When `needs_allowance`:
- show required amount, current allowance, token symbol, spender label
- primary CTA: `Approve {token}`
- helper copy: `Approval lets the sale contract spend up to the approved amount for this action.`
- include link/tooltip to spender address and network

After signature prompt opened:
- state `allowance_pending_wallet`
- copy: `Confirm approval in your wallet`

After tx hash:
- state `allowance_pending_chain`
- copy: `Approval submitted. Waiting for network confirmation.`
- show explorer link + non-destructive `Continue waiting` action

On confirmation:
- mandatory transition to `checking_prereqs` then `needs_signature/ready_for_submit`

### 6.3 Allowance message standards

Minimum copy requirements:
- Distinguish **approval** from **purchase/sale** (“This does not complete your buy/sell yet.”)
- On rejection: `Approval canceled. No tokens were spent.`
- On failure: `Approval failed on-chain. You can retry approval.`
- On insufficient allowance after confirmation (race/account change): `Allowance changed before submit. Re-approve to continue.`

### 6.4 Approval safety constraints

- Default to least-privilege approval mode allowed by product policy.
- If unlimited approval is ever offered, it must be explicit opt-in with separate warning copy.
- Prevent duplicate approval transactions for same `(account, chainId, token, spender)` while pending.
- Recheck allowance from fresh read after approval confirmation; never trust optimistic local increment alone.

Messaging requirement:
- approval UI must explicitly label spender contract and network every time approval is requested,
- if spender contract changes from prior session snapshot, force re-acknowledgement before opening wallet approval prompt.

## 7) Signature UX contract

### 7.1 Signature phases

Main transaction signature phases:
- `needs_signature` — preconditions satisfied, user can start signing
- `signature_pending_wallet` — wallet prompt waiting user action
- `signature_submitted` — tx hash issued; tx lifecycle spec takes over

### 7.2 Signature messaging standards

Required copy:
- Pre-sign prompt: `Review and confirm this transaction in your wallet.`
- Pending wallet: `Waiting for wallet confirmation…`
- User reject: `Transaction signature canceled. No on-chain change was made.`
- Submitted: `Transaction submitted to {network}.`

If values changed since last preview before opening wallet:
- block sign
- show interstitial `Transaction details changed. Review updated values before signing.`

### 7.3 Normative message catalog for allowance + signature

Every allowance/signature state MUST map to one stable message code and template:

Allowance path:
- `WALLET_ALLOWANCE_REQUIRED`: `Approve {token} to continue. This does not execute the trade.`
- `WALLET_ALLOWANCE_PENDING_WALLET`: `Confirm the approval in your wallet.`
- `WALLET_ALLOWANCE_PENDING_CHAIN`: `Approval submitted. Waiting for network confirmation.`
- `WALLET_ALLOWANCE_REJECTED`: `Approval canceled. No tokens were spent.`
- `WALLET_ALLOWANCE_FAILED`: `Approval failed on-chain. You can retry approval.`
- `WALLET_ALLOWANCE_STALE_AFTER_CONFIRM`: `Allowance changed before submit. Re-approve to continue.`

Signature path:
- `WALLET_SIGN_READY`: `Review and confirm this transaction in your wallet.`
- `WALLET_SIGN_PENDING_WALLET`: `Waiting for wallet confirmation…`
- `WALLET_SIGN_REJECTED`: `Transaction signature canceled. No on-chain change was made.`
- `WALLET_SIGN_SUBMITTED`: `Transaction submitted to {network}.`
- `WALLET_SIGN_AMBIGUOUS`: `Wallet result is unclear. Check wallet activity before retrying.`

Contract:
- Message code stability is required for analytics, QA snapshots, and support runbooks.
- Copy substitutions are limited to named placeholders (`{token}`, `{network}`, amounts, chain names); do not alter semantic meaning per locale.
- All rejection/failure messages MUST include an explicit funds-impact statement (`No tokens were spent` / `No on-chain change was made`) when true.

### 7.4 Signature timeout and duplicate-prompt policy

- Never auto-reopen wallet signature prompt after rejection.
- For long wallet wait (>60s configurable), show recovery options:
  - `I already confirmed` (re-check pending hash)
  - `Re-open wallet`
  - `Cancel`
- If provider returns ambiguous result (no hash, no explicit reject), enter `blocked_recoverable` with `Check wallet activity` guidance.

### 7.5 Post-sign handoff contract

Upon `SIGN_TX_SUBMITTED(txHash)`:
- freeze prerequisite machine into `signature_submitted`
- persist submit context `{account, chainId, actionType, quoteId, allowanceSnapshotId, txHash}`
- delegate to tx lifecycle state machine (`submitted -> included -> reconciling -> finalized|failed|unknown`)

## 8) Connection and session edge cases

### 8.1 Edge-case taxonomy

Must handle and message these deterministically:
- `CONNECT_REJECTED_BY_USER`
- `CONNECTOR_UNAVAILABLE`
- `PROVIDER_LOCKED`
- `SESSION_EXPIRED`
- `ACCOUNT_CHANGED_DURING_FLOW`
- `CHAIN_CHANGED_DURING_FLOW`
- `WALLET_DISCONNECTED_DURING_FLOW`
- `MULTI_TAB_STATE_DRIFT`

### 8.2 Required behavior

- Any disconnect/account/chain drift invalidates `ready_for_submit` immediately.
- If account changes during allowance/signature stages:
  - cancel in-flight stage
  - reset to `checking_prereqs`
  - show `Active wallet account changed. Re-checking requirements.`
- If connector unavailable, offer deterministic alternatives (`Retry connect`, `Choose different wallet`, `Use read-only mode` where allowed).
- Multi-tab drift detection (snapshot mismatch) must trigger refresh banner before next write.

## 9) Shared messaging and severity model

### 9.1 Severity levels

Wallet prerequisite messages use:
- `info` — status/progress
- `warning` — recoverable friction or degraded confidence
- `critical_confirm` — explicit user acknowledgment required before proceeding
- `critical_block` — submit disabled until resolved

`critical_block` examples:
- unsupported chain
- unresolved chain mismatch
- stale/unknown allowance for approval-required action
- missing wallet session

### 9.2 Message schema

Each surfaced message must include:
- `code` (stable machine code)
- `severity`
- `title`
- `body`
- `primaryAction` (label + handler)
- optional `secondaryAction`
- optional `learnMoreUrl`

Copy requirements:
- plain language
- no blame language
- explicit statement whether funds/tokens changed

## 10) Telemetry and audit requirements

Emit at minimum:
- `fao_wallet_state_entered`
- `fao_wallet_chain_mismatch_detected`
- `fao_wallet_chain_switch_requested`
- `fao_wallet_chain_switch_result`
- `fao_wallet_allowance_required`
- `fao_wallet_allowance_sign_requested`
- `fao_wallet_allowance_confirmed`
- `fao_wallet_signature_requested`
- `fao_wallet_signature_rejected`
- `fao_wallet_signature_submitted`
- `fao_wallet_prereq_invalidated`

Required dimensions:
- `chainId`, `requiredChainId`, `account`, `walletType`, `actionType`, `state`, `reasonCode`, `quoteId`, `allowanceMode`

Audit snapshot per attempt:
- prerequisite state transition trail with timestamps
- chain/account values at each critical transition
- allowance required/observed values
- signature request outcomes

## 11) Test and acceptance requirements

Must pass before review sign-off:
- deterministic state machine transition tests for all canonical states/events
- chain mismatch remediation tests:
  - mismatch detect before approval/sign
  - switch success path
  - switch reject path
  - manual-switch fallback path
- allowance flow tests:
  - allowance sufficient skip approval
  - exact approval required
  - zero-reset token flow
  - approval reject/fail recovery
- signature flow tests:
  - reject handling
  - timeout/ambiguous provider handling
  - duplicate prompt prevention
- session drift tests for disconnect/account/chain change mid-flow
- copy snapshot tests for required chain mismatch/allowance/signature wording

## 12) Acceptance mapping for WEBREDO-M3-06

- **Deterministic state machine for wallet prerequisites**  
  Covered in section 4 with canonical states, invariants, events, and transition contract.

- **Chain mismatch remediation flow**  
  Covered in section 5 with reason taxonomy, step-by-step remediation, copy standards, and safety rules.

- **Allowance and signature messaging standards**  
  Covered in sections 6, 7, and 9 with required message copy, phase semantics, severity model, and schema.
