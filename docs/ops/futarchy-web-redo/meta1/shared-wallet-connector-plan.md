# WEBREDO-M1-04 Shared Wallet Connector Package Plan

Status: Draft for execution  
Task: T624  
Parent: T596 (META-1)  
Applies to: `apps/townhall`, `apps/fao`, `apps/markets`, and shared transaction packages

## 1) Goals

Define one shared wallet connector package that provides:
- deterministic connection/session lifecycle for **MetaMask**, **WalletConnect**, and **Safe**
- consistent UX state model across all apps for connect, chain-gate, signing, and recovery
- standardized connector error taxonomy + copy contract
- capability-aware fallback behavior (connector switch, read-only degrade, Safe-aware restrictions)

Non-goals:
- redesigning wallet SDK internals
- changing unrelated app UI/auth/theme code

Scope guardrail:
- WEBREDO-M1-04 is docs-only. No dashboard/layout/auth/css changes are in scope.

## 2) Package architecture

Proposed package: `packages/wallet-connector`

Internal modules:
- `core/`
  - connector interfaces
  - wallet session reducer + state machine
  - capability model (`supportsSwitchChain`, `supportsSignTypedData`, `safeContextLevel`, etc.)
- `connectors/`
  - `metamask.ts`
  - `walletconnect.ts`
  - `safe.ts`
  - each implements one adapter contract and maps native SDK errors -> shared `WalletError`
- `orchestration/`
  - connector selection + fallback policy engine
  - reconnect/session restore policy
  - signing request coordinator (single in-flight request guarantee)
- `ux-contract/`
  - normalized UI state descriptors
  - message keys/severity and primary/secondary CTAs
- `telemetry/`
  - structured wallet lifecycle events

Design rule:
- apps do not call wallet SDKs directly; all wallet actions route through this package.

## 3) Connector capability model

Each connector reports a capability descriptor at runtime:
- `connectorType`: `metamask | walletconnect | safe`
- `accountKind`: `EOA | SMART_ACCOUNT_SAFE | UNKNOWN`
- `supportsConnect`: boolean
- `supportsDisconnect`: boolean
- `supportsSwitchChain`: boolean
- `supportsAddChain`: boolean
- `supportsPersonalSign`: boolean
- `supportsSignTypedData`: boolean
- `supportsSendTransaction`: boolean
- `supportsBatchOrMultisigFlow`: boolean
- `safeContextLevel`: `none | supported | partial | unsupported`
- `health`: `healthy | degraded | unavailable`

Policy:
- capability checks gate UX states before prompting signatures.
- unsupported capabilities fail closed with explicit remediation (never silent no-op).

## 4) Canonical connector state model

All apps use one shared, deterministic state model.

### 4.1 Session states

- `idle` — no connector selected
- `selecting_connector` — user selecting wallet method
- `connecting` — connector handshake in progress
- `connected` — session established, account/chain resolved
- `reconnecting` — attempting known prior session restore
- `disconnecting` — explicit disconnect in progress
- `disconnected` — no active session
- `read_only` — fallback mode with write disabled
- `blocked_recoverable` — deterministic issue with clear remediation
- `blocked_terminal` — hard stop (unsupported policy/safety context)

### 4.2 Write-prerequisite states (nested under connected)

- `needs_supported_chain`
- `needs_chain_switch`
- `checking_prereqs`
- `needs_allowance` (when token approval is relevant)
- `needs_signature`
- `signature_pending_wallet`
- `signature_submitted`
- `safe_waiting_other_owners`
- `safe_queue_blocked_by_nonce`
- `safe_ready_to_execute`

Invariant:
- at most one active wallet prompt (`connect` OR `sign` OR `approve`) at a time.

### 4.3 Transition guards

Required guards:
- cannot enter `needs_signature` when chain is mismatched/unsupported
- provider `disconnect` transitions immediately to `disconnected` or `reconnecting`
- account/chain/connector changes invalidate stale prerequisite checks
- Safe confirmation (`safe_waiting_other_owners`) is not execution success

## 5) Fallback behavior

### 5.1 Connector selection order

Default ordering:
1. last successful connector (if healthy)
2. MetaMask (browser-injected)
3. WalletConnect
4. Safe (when in Safe App context)

Rules:
- after explicit user rejection, do not auto-connect to a different connector.
- connector switching must be user-initiated.

### 5.2 Runtime fallback policy

Fallback levels:
1. **same-connector retry** for transient transport/session errors (bounded retries)
2. **connector switch suggestion** (`Try WalletConnect`, `Open MetaMask`, `Continue in Safe`)
3. **read-only degrade** when no safe write path is available
4. **blocked_terminal** for unsupported or policy-hard-stop conditions

Critical Safe rule:
- never fallback from Safe write path to EOA write path silently.

### 5.3 Read-only fallback contract

On `read_only`:
- preserve known account + chain context
- allow quote/simulation/read operations
- disable all write CTAs
- expose one deterministic remediation action (`Reconnect wallet`, `Switch chain`, `Open Safe`, `Choose another connector`)

## 6) Chain mismatch handling

### 6.1 Reason codes

- `CHAIN_UNSUPPORTED_GLOBAL`
- `CHAIN_UNSUPPORTED_BY_CONNECTOR`
- `CHAIN_MISMATCH_ROUTE_CONTEXT`
- `SWITCH_CHAIN_REJECTED`
- `SWITCH_CHAIN_FAILED`
- `SWITCH_CHAIN_TIMED_OUT`
- `SWITCH_CHAIN_NOT_SUPPORTED`

### 6.2 Required behavior

- detect mismatch before any approval/sign prompt
- block write flow and show current + required chain
- offer `Switch network` when supported; else manual switch guidance
- on successful switch: mandatory transition to `checking_prereqs`
- on rejection/failure: return to actionable state with explicit “no funds changed” copy

Safety rules:
- no automatic chain switch without explicit user action
- if chain changes during pending signature, cancel in-flight request and revalidate

## 7) Signing edge cases + recovery

### 7.1 Edge-case taxonomy

- `SIGN_REJECTED_BY_USER`
- `SIGN_REQUEST_EXPIRED`
- `SIGN_AMBIGUOUS_NO_HASH`
- `SIGN_PROVIDER_DISCONNECTED`
- `SIGN_CHAIN_CHANGED_MID_REQUEST`
- `SIGN_ACCOUNT_CHANGED_MID_REQUEST`
- `SIGN_DUPLICATE_REQUEST_BLOCKED`
- `TX_REPLACED`
- `TX_DROPPED`
- `TX_TIMEOUT`

### 7.2 Signing contract

- only one sign request active per connector session
- no automatic sign-prompt reopen after rejection
- ambiguous outcomes move to `blocked_recoverable` with `Check wallet activity` guidance
- account/chain drift during signing invalidates request and resets to prerequisite checks
- once tx hash exists, hand off to shared tx lifecycle engine (`submitted -> included -> reconciled`)

### 7.3 UX copy minimums

- rejection: `Signature canceled. No on-chain change was made.`
- chain/account drift: `Wallet context changed. Re-checking requirements before retry.`
- ambiguous state: `We could not confirm whether the wallet submitted this request. Check wallet activity, then retry.`

## 8) Safe-specific constraints

Safe connector path must comply with META-4 Safe compatibility contracts.

### 8.1 Safe constraints

- Safe context classification required before enabling write CTA:
  - `SAFE_CONTEXT_SUPPORTED`
  - `SAFE_CONTEXT_PARTIAL`
  - `SAFE_CONTEXT_UNSUPPORTED`
- confirmation is authorization progress, not execution finality
- nonce queue semantics must be surfaced when execution is blocked
- write flow requires threshold, owners metadata, and Safe nonce
- unknown threshold/nonce/service health must degrade to `read_only` or `blocked_recoverable`

### 8.2 Safe reason codes

- `SAFE_UNSUPPORTED_CHAIN`
- `SAFE_METADATA_UNAVAILABLE`
- `SAFE_THRESHOLD_UNKNOWN`
- `SAFE_NONCE_UNKNOWN`
- `SAFE_QUEUE_BLOCKED`
- `SAFE_TX_SERVICE_UNREACHABLE`
- `SAFE_TX_REPLACED`
- `SAFE_TX_CANCELLED`

### 8.3 Safe fallback behavior

- supported Safe: propose/confirm -> threshold tracking -> execute flow
- partial Safe: disable writes and provide deterministic remediation (`Open Safe App`, `Refresh Safe metadata`, `Switch to supported chain`)
- unsupported Safe: explicit `blocked` or `read_only`; no silent EOA execution fallback

## 9) Shared wallet error taxonomy

Normalized `WalletError` shape:
- `code` (stable machine code)
- `category`: `connect | session | chain | signature | transaction | safe | policy | unknown`
- `severity`: `info | warning | critical_confirm | critical_block`
- `retryable`: boolean
- `connectorType`
- `account`
- `chainId`
- `raw` (provider metadata)

All connectors must map native SDK/provider errors into this structure.

## 10) Test matrix

### 10.1 Cross-connector baseline

- connect success/failure/reject per connector
- reconnect restore success/failure
- disconnect during idle and in-flight flow
- account change and chain change invalidation
- duplicate sign-request prevention
- read-only fallback entry/exit

### 10.2 Chain mismatch matrix

- mismatch detected before sign/approve
- switch-chain success path
- switch rejected path
- switch unsupported/manual fallback path
- chain change during pending sign path

### 10.3 Signing matrix

- user rejects signature
- provider timeout/expired prompt
- ambiguous no-hash outcome
- tx submitted -> lifecycle handoff
- tx replaced/dropped/timeout recovery

### 10.4 Safe-specific matrix

- Safe supported happy path: confirm -> wait owners -> execute -> reconcile
- threshold not reached state + CTA
- queue blocked by nonce with blocking nonce surfaced
- Safe metadata unavailable (partial mode)
- Safe unsupported chain (blocked/read-only)
- Safe tx replaced/cancelled path
- execution by another owner (remote update invalidates stale CTA)

### 10.5 Error-normalization contract tests

- native provider errors map to deterministic `WalletError.code`
- all `critical_block` errors include explicit remediation action
- snapshot checks for key chain/sign/Safe message mappings

## 11) Rollout plan

1. Implement connector interfaces + capability descriptors.
2. Implement MetaMask, WalletConnect, Safe adapters with error normalization.
3. Implement shared reducer + fallback policy engine.
4. Integrate into one pilot app (`apps/markets`) behind feature flag.
5. Run matrix in CI + staging and compare telemetry with baseline.
6. Roll out to `apps/townhall` and `apps/fao`; remove app-local wallet branching.

## 12) Acceptance mapping (T624)

- connector state model + fallback behavior: **Sections 4 and 5**
- chain mismatch + signing edge cases: **Sections 6 and 7**
- Safe-specific constraints + explicit test matrix: **Sections 8 and 10**

Deliverable path:
- `docs/ops/futarchy-web-redo/meta1/shared-wallet-connector-plan.md`
