# WEBREDO-M1-04 — Shared Wallet Connector Package Plan

Date: 2026-02-26  
Task: T624  
Parent: T596 (META-1)

## Objective

Define a shared wallet connector package for all Futarchy web apps that provides:

- consistent connection UX across Safe, MetaMask, WalletConnect,
- unified state + error model for connect/sign/submit flows,
- deterministic chain switching/fallback behavior,
- Safe-aware transaction and confirmation semantics.

---

## 1) Package boundary

Target package: `packages/wallet-connector`

Modules:

- `src/connectors/`
  - `metamaskConnector`
  - `walletConnectConnector`
  - `safeConnector`
- `src/state/`
  - shared state machine and selectors
- `src/chains/`
  - supported chain registry + switch/add-chain policy
- `src/errors/`
  - normalized wallet/connect/signing error taxonomy
- `src/ux/`
  - provider-agnostic message keys and recovery hints
- `src/testing/`
  - connector mocks and deterministic fixtures

App rule:
- app code consumes only package hooks/services (`useWalletSession`, `useWalletActions`, `useSigningFlow`), not raw connector SDK APIs directly.

---

## 2) Connector state model (single source of truth)

Top-level states:

- `UNINITIALIZED`
- `IDLE`
- `CONNECTING`
- `CONNECTED`
- `CHAIN_MISMATCH`
- `SIGNING`
- `SIGNATURE_PENDING`
- `TX_SUBMITTED`
- `TX_CONFIRMING`
- `TX_CONFIRMED`
- `SAFE_PENDING_EXECUTION`
- `ERROR`
- `DISCONNECTED`

Core state shape:

- `walletType`: `metamask | walletconnect | safe | unknown`
- `account`
- `chainId`
- `requiredChainId`
- `sessionId` (walletconnect/safe session trace)
- `lastAction`: `connect|switch_chain|sign|send_tx|wait_receipt`
- `txContext`: `{ txHash?, safeTxHash?, step, startedAt }`
- `error`: normalized envelope

Transition guardrails:

- no tx signing if `CHAIN_MISMATCH`
- no receipt wait without `txHash` OR `safeTxHash`
- no duplicate pending connect requests (`CONNECTING` re-entry blocked)

---

## 3) Fallback behavior model

## 3.1 Connector fallback order

Default order:
1. previously successful connector for this device/session
2. Safe (if embedded/iframe context detects Safe)
3. MetaMask (if extension detected)
4. WalletConnect

Notes:
- fallback only between **connect methods**, not silent auto-signing fallback.
- explicit user opt-in required when switching connector families.

## 3.2 RPC/provider fallback behavior

- use chain-specific transport fallback list (from shared runtime config)
- for read-only preflight calls: retries + exponential backoff
- for signing calls: no automatic replay after user-signature prompts unless idempotency key present

## 3.3 Pending-request fallback

- detect provider pending error (e.g., `-32002`); show recoverable UI state (`request_already_pending`) with CTA to open wallet
- do not spawn parallel connect/sign requests while pending.

---

## 4) Chain mismatch and signing edge cases

## 4.1 Chain mismatch policy

When `currentChainId != requiredChainId`:

1. enter `CHAIN_MISMATCH`
2. attempt `wallet_switchEthereumChain`
3. if unknown chain error (4902), attempt `wallet_addEthereumChain`
4. revalidate network + account + signer
5. proceed to requested action only after successful revalidation

Failure path:
- remain in `CHAIN_MISMATCH`
- expose explicit manual steps + retry action

## 4.2 Signing edge cases (all connectors)

Handled cases:

- user rejection (`4001`) → `USER_REJECTED`
- request already pending (`-32002`) → `REQUEST_PENDING`
- malformed params / unsupported method → `SIGN_METHOD_UNSUPPORTED`
- insufficient funds / gas estimation fail → `INSUFFICIENT_FUNDS` or `SIMULATION_REVERT`
- nonce / replacement / dropped tx errors → `TX_REPLACED_OR_DROPPED`
- receipt timeout → `CONFIRMATION_TIMEOUT`

UX requirement:
- map each error to deterministic message key + retry/recover action, not raw provider text.

## 4.3 Session edge cases

- account changed during flow
- chain changed during modal open
- connector disconnect mid-sign

Policy:
- invalidate active signing context and require explicit user reconfirmation.

---

## 5) Safe-specific constraints

Safe differences to model explicitly:

- submission may produce `safeTxHash` before onchain `txHash`
- execution can be delayed pending confirmations/owners
- receipt waiting must bridge via Safe Transaction Service poll
- UI state should show `SAFE_PENDING_EXECUTION` distinctly from generic pending

Safe constraints:

- no assumption that `walletClient.writeContract` implies immediate onchain inclusion
- timeout policies split:
  - Safe API indexing timeout
  - Safe execution timeout
  - onchain receipt timeout after execution hash exists

Safe action model:

- `submitSafeTx` -> returns `safeTxHash`
- `watchSafeStatus` -> emits `pending_confirmations | executable | executed`
- `waitOnchainReceiptFromSafeExecution` -> standard receipt wait after execution hash

---

## 6) Unified error taxonomy

Connector-level normalized error codes:

- `WALLET_NOT_FOUND`
- `CONNECT_REJECTED`
- `REQUEST_PENDING`
- `CHAIN_MISMATCH`
- `CHAIN_SWITCH_FAILED`
- `SIGN_REJECTED`
- `SIGN_METHOD_UNSUPPORTED`
- `RPC_UNAVAILABLE`
- `SAFE_TX_PENDING`
- `SAFE_INDEXING_TIMEOUT`
- `CONFIRMATION_TIMEOUT`
- `UNKNOWN_PROVIDER_ERROR`

Each error includes:
- `walletType`, `chainId`, `action`, `rawCode`, `rawMessage`, `recoverability`

---

## 7) API surface for consumers

- `useWalletSession()`
  - returns account, walletType, chainId, requiredChainId, state, error
- `useWalletActions()`
  - `connect(preferred?)`
  - `disconnect()`
  - `switchChain(chainId)`
- `useSigningFlow()`
  - `signMessage(...)`
  - `signTypedData(...)`
  - `sendTransaction(...)`
  - `writeContract(...)`
  - emits standardized progress states including Safe-specific stages

---

## 8) Test matrix (required)

## 8.1 Connector compatibility matrix

- MetaMask (desktop extension)
- WalletConnect (mobile wallet pairing)
- Safe App context

Across chains:
- Gnosis (primary)
- Mainnet (where supported)
- testnet/sandbox chain used by QA

## 8.2 Scenario matrix

Connection:
- first connect success
- connect reject
- pending connect request
- reconnect previous session

Chain handling:
- matching chain
- switch success
- add-chain then switch
- switch reject

Signing:
- message sign success/reject
- tx sign success/reject
- gas estimation failure
- replacement/dropped tx path

Safe-specific:
- safeTxHash returned, not yet indexed
- indexed but awaiting owner confirmations
- executed with onchain receipt success
- safe API timeout path
- execution timeout path

## 8.3 Deterministic fixtures

- mock provider responses for known error codes (`4001`, `4902`, `-32002`)
- Safe API fixture states progression
- synthetic latency + timeout fixtures for retry policy tests

---

## 9) Adoption strategy

Phase 1:
- replace existing app-level `useMetaMask` and connector wrappers with package hooks in one app (canary)

Phase 2:
- migrate `interface` and `futarchy-web` to shared package
- remove direct wagmi/provider custom branching from app code

Phase 3:
- enforce lint rule: no raw `window.ethereum` usage outside package
- enforce standardized error-to-copy mapping via package exports

---

## 10) Acceptance mapping

This plan satisfies T624 acceptance by including:

- **Connector state model + fallback behavior**: explicit state machine and connector/provider fallback policies.
- **Chain mismatch + signing edge cases**: switch/add-chain flow and detailed signing/session error handling.
- **Safe constraints + test matrix**: Safe-specific state/timeout semantics and scenario coverage matrix.
