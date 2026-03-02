# WEBREDO-M1-04 — Shared Wallet Connector Package Plan

Date: 2026-03-02  
Task: T624  
Parent: T596 (META-1)  
Status: Execution-ready

## Objective

Define one shared wallet connector package supporting **MetaMask**, **WalletConnect**, and **Safe** with:

- deterministic connector/session state model,
- consistent error and recovery UX,
- chain-aware guardrails before writes,
- Safe-specific behavior that cannot silently degrade into unsafe execution paths.

---

## 1) Package strategy and boundaries

Target package: `packages/wallet-connector`

Internal modules:

- `core/`
  - connector interface contract
  - lifecycle reducer/state machine
  - capability model
- `connectors/`
  - `metamask.ts`
  - `walletconnect.ts`
  - `safe.ts`
- `orchestration/`
  - selection + fallback policy engine
  - reconnect/session restore logic
  - signing request coordinator
- `errors/`
  - normalized wallet error taxonomy + mapper
- `ux/`
  - shared state-to-message/CTA mapping
- `testing/`
  - deterministic connector fixtures and contract tests

Boundary rule:

- app code must not call connector SDKs directly,
- all connect/sign/send/switch behavior goes through this package.

---

## 2) Connector capability model

Each connector reports runtime capabilities:

- `connectorType`: `metamask | walletconnect | safe`
- `accountKind`: `EOA | SMART_ACCOUNT_SAFE | UNKNOWN`
- `supportsSwitchChain`
- `supportsAddChain`
- `supportsSignTypedData`
- `supportsPersonalSign`
- `supportsSendTransaction`
- `supportsBatchOrMultisigFlow`
- `safeContextLevel`: `none | supported | partial | unsupported`
- `health`: `healthy | degraded | unavailable`

Policy:

- write-path entrypoints require capability checks,
- unsupported capability returns deterministic recoverable/blocking state (no silent no-op).

---

## 3) Connector state model and fallback behavior (required)

## 3.1 Session lifecycle states

- `idle`
- `selecting_connector`
- `connecting`
- `connected`
- `reconnecting`
- `disconnecting`
- `disconnected`
- `read_only`
- `blocked_recoverable`
- `blocked_terminal`

## 3.2 Write prerequisite substates

- `needs_supported_chain`
- `needs_chain_switch`
- `checking_prereqs`
- `needs_allowance` (when relevant)
- `needs_signature`
- `signature_pending_wallet`
- `signature_submitted`
- `safe_waiting_other_owners`
- `safe_queue_blocked_by_nonce`
- `safe_ready_to_execute`

Invariant:

- only one in-flight wallet prompt at a time (`connect` OR `switch` OR `sign`).

## 3.3 Fallback behavior

Fallback order:

1. same connector retry for transient transport errors,
2. suggest connector switch (`Try WalletConnect`, `Open MetaMask`, `Open Safe`),
3. degrade to `read_only`,
4. `blocked_terminal` when policy/safety forbids continuation.

Rules:

- no automatic connector switching after explicit user rejection,
- no silent Safe -> EOA write fallback,
- read-only mode must preserve context and expose deterministic recovery CTA.

---

## 4) Chain mismatch and signing edge cases (required)

## 4.1 Chain mismatch reasons

- `CHAIN_UNSUPPORTED_GLOBAL`
- `CHAIN_UNSUPPORTED_BY_CONNECTOR`
- `CHAIN_MISMATCH_ROUTE_CONTEXT`
- `SWITCH_CHAIN_REJECTED`
- `SWITCH_CHAIN_FAILED`
- `SWITCH_CHAIN_TIMED_OUT`
- `SWITCH_CHAIN_NOT_SUPPORTED`

Behavior:

- detect mismatch before approval/sign prompts,
- block write flow with explicit current vs required chain,
- offer `Switch network` if supported; otherwise manual guidance,
- successful switch always returns to `checking_prereqs`.

## 4.2 Signing edge cases

- `SIGN_REJECTED_BY_USER`
- `SIGN_REQUEST_EXPIRED`
- `SIGN_PROVIDER_DISCONNECTED`
- `SIGN_CHAIN_CHANGED_MID_REQUEST`
- `SIGN_ACCOUNT_CHANGED_MID_REQUEST`
- `SIGN_DUPLICATE_REQUEST_BLOCKED`
- `TX_REPLACED`
- `TX_DROPPED`
- `TX_TIMEOUT`

Behavior:

- no auto re-prompt after user rejection,
- chain/account drift invalidates request and re-enters prereq checks,
- ambiguous outcomes must surface wallet-activity CTA,
- if tx hash exists, hand off to shared tx state machine (T625).

---

## 5) Safe-specific constraints (required)

## 5.1 Safe context requirements

Before enabling write CTA, classify:

- `SAFE_CONTEXT_SUPPORTED`
- `SAFE_CONTEXT_PARTIAL`
- `SAFE_CONTEXT_UNSUPPORTED`

Safe write flow constraints:

- Safe confirmation != execution success,
- threshold and owner progression must be visible,
- nonce queue blocking must be surfaced,
- unknown Safe metadata degrades to `read_only` or `blocked_recoverable`.

## 5.2 Safe reason codes

- `SAFE_UNSUPPORTED_CHAIN`
- `SAFE_METADATA_UNAVAILABLE`
- `SAFE_THRESHOLD_UNKNOWN`
- `SAFE_NONCE_UNKNOWN`
- `SAFE_QUEUE_BLOCKED`
- `SAFE_TX_SERVICE_UNREACHABLE`
- `SAFE_TX_REPLACED`
- `SAFE_TX_CANCELLED`

## 5.3 Safe fallback rules

- supported Safe: propose/confirm/execute lifecycle with status updates,
- partial Safe: no writes; clear remediation actions,
- unsupported Safe: explicit blocked/read-only state.

Hard rule:

- Safe flow never silently executes as EOA fallback.

---

## 6) Error normalization contract

Normalized error shape:

- `code`
- `category`: `connect | session | chain | signature | transaction | safe | policy | unknown`
- `severity`: `info | warning | critical_confirm | critical_block`
- `retryable`
- `connectorType`
- `chainId`
- `account`
- `raw` provider details

All connector-specific errors map into this shape before reaching UI.

---

## 7) Test matrix (required)

## 7.1 Cross-connector baseline

- connect success/failure/reject for MetaMask, WalletConnect, Safe
- reconnect restore success/failure
- disconnect during idle and in-flight states
- account/chain change invalidates stale prereqs

## 7.2 Chain mismatch matrix

- mismatch blocked before sign
- switch success path
- switch rejected path
- switch unsupported path
- chain change during signing

## 7.3 Signing matrix

- user reject
- expired/timed-out prompt
- ambiguous submission outcome
- replaced/dropped/timeout tx outcomes

## 7.4 Safe matrix

- supported happy path (confirm -> threshold -> execute)
- threshold not reached state
- queue blocked by nonce
- metadata unavailable path
- unsupported chain path
- tx replaced/cancelled path

## 7.5 Error normalization matrix

- provider-native errors map to stable shared codes
- critical-blocking errors include deterministic remediation CTA

---

## 8) Rollout strategy

1. implement connector interfaces + capability model
2. ship MetaMask/WalletConnect/Safe adapters
3. integrate lifecycle reducer + fallback engine
4. pilot in one app under feature flag
5. run matrix tests and compare telemetry baseline
6. migrate remaining apps and remove local wallet branching

---

## 9) Acceptance mapping (T624)

- **Connector state model and fallback behavior**
  - Covered in Section 3.

- **Chain mismatch and signing edge cases covered**
  - Covered in Section 4.

- **Safe-specific constraints and test matrix listed**
  - Covered in Sections 5 and 7.
