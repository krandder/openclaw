# WEBREDO-M4-10 — Safe App Compatibility + Safe-Aware UX Spec

Task: T680  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Define Safe-compatible transaction flows and Safe-aware UX behavior across market operations.

Scope:
- Safe-specific flow variants vs EOA flow,
- signature and queue semantics in multisig context,
- degraded-mode guidance for unsupported/partial contexts.

Non-goals:
- replacing Safe protocol internals,
- implementing Safe backend indexers,
- supporting unsupported chains/contracts without explicit gating.

---

## 2) Safe-specific flow variants (required)

### 2.1 Actor/context detection

Flow must detect and classify context as:
- `EOA_DIRECT`
- `SAFE_APP_EMBEDDED`
- `SAFE_CONNECTED_EXTERNAL`
- `SAFE_UNSUPPORTED_CONTEXT`

Detection inputs:
- wallet provider capabilities,
- Safe app SDK context (if embedded),
- account type and ownership model,
- network/chain compatibility.

### 2.2 Flow variants by context

#### EOA_DIRECT
- standard single-signer path.

#### SAFE_APP_EMBEDDED
- Safe transaction proposal path,
- collect Safe tx metadata (safeAddress, safeNonce, operationType),
- submit to Safe queue for confirmations.

#### SAFE_CONNECTED_EXTERNAL
- show reduced capabilities mode,
- allow proposal generation when signer can route to Safe service,
- block paths requiring unsupported embedded APIs.

#### SAFE_UNSUPPORTED_CONTEXT
- block execution actions,
- provide deterministic guidance and fallback options.

### 2.3 Safe transaction envelope requirements

Each Safe-bound action must produce envelope fields:
- `safeAddress`
- `safeTxHash`
- `safeNonce`
- `to`
- `value`
- `dataHash`
- `operation` (CALL/DELEGATECALL where allowed)
- `proposerAddress`
- `threshold`

### 2.4 Variant-specific prechecks

Before proposal/queue:
- module/guard compatibility check,
- threshold and signer-role availability,
- nonce conflict check,
- chain support check,
- allowance/approval compatibility for Safe owner context.

### 2.5 UX state model for Safe variants

- `SAFE_READY`
- `SAFE_PROPOSAL_BUILDING`
- `SAFE_AWAITING_SIGNATURES`
- `SAFE_QUEUED`
- `SAFE_EXECUTING`
- `SAFE_EXECUTED`
- `SAFE_REJECTED`
- `SAFE_UNSUPPORTED`

---

## 3) Signature/queue semantics handling (required)

### 3.1 Signature semantics

- Signatures may be partial relative to threshold.
- A locally signed proposal is not equivalent to executed transaction.
- UI must distinguish:
  - `signed_by_me`
  - `signed_count/threshold`
  - `executable_now`.

### 3.2 Queue semantics

Safe proposal lifecycle states:
- `PROPOSED`
- `PARTIALLY_CONFIRMED`
- `READY_TO_EXECUTE`
- `EXECUTION_SUBMITTED`
- `EXECUTED_SUCCESS`
- `EXECUTED_REVERTED`
- `CANCELLED`
- `REPLACED`

Queue rules:
- proposals grouped by `safeNonce`,
- only one canonical executable proposal per nonce,
- nonce collisions require explicit conflict resolution UI.

### 3.3 Nonce and replacement handling

When same nonce has competing proposals:
- mark lower-priority entries as `REPLACED` candidate,
- require explicit user/operator selection of canonical proposal,
- block ambiguous auto-execution.

### 3.4 Signature freshness and policy checks

Before execution:
- verify threshold still satisfied,
- verify signer set changes since proposal creation,
- verify proposal payload hash unchanged,
- verify expiration/policy TTL not violated.

Any failure transitions proposal to non-executable state with deterministic reason.

### 3.5 Safe-aware user copy constraints

Must clearly separate:
- “proposal created”
- “signature collected”
- “queued and waiting”
- “executed on-chain”

Never show execution success based on proposal creation alone.

---

## 4) Degraded-mode guidance for unsupported contexts (required)

### 4.1 Degraded/unsupported classes

- `SAFE_SDK_UNAVAILABLE`
- `SAFE_SERVICE_UNREACHABLE`
- `SAFE_CHAIN_UNSUPPORTED`
- `SAFE_MODULE_INCOMPATIBLE`
- `SAFE_GUARD_RESTRICTED`

### 4.2 Behavior policy per class

- `SAFE_SDK_UNAVAILABLE`:
  - disable embedded-safe actions,
  - offer external proposal export path.

- `SAFE_SERVICE_UNREACHABLE`:
  - allow local draft/proposal payload generation,
  - defer queue submission and show retry policy.

- `SAFE_CHAIN_UNSUPPORTED`:
  - hard block execution/proposal,
  - show supported chain list guidance.

- `SAFE_MODULE_INCOMPATIBLE` / `SAFE_GUARD_RESTRICTED`:
  - block affected operations,
  - present module/guard mismatch reason key,
  - suggest governance/operator remediation.

### 4.3 Degraded-mode UX requirements

- persistent banner with deterministic reason code,
- clear CTA hierarchy (`Retry`, `Switch chain`, `Export proposal`, `Open Safe app`),
- read-only views remain available where safe,
- no hidden fallback that changes economic behavior.

### 4.4 Retry and escalation policy

Retry schedule for transient Safe service/sdk errors:
- 1s -> 2s -> 4s -> 8s (max 4 immediate retries),
- then manual retry mode.

Escalate when:
- degraded state persists > 10 minutes,
- repeated nonce conflicts > threshold,
- execution mismatch between queue and chain observed.

### 4.5 Operator guidance payload

On escalation include:
- safeAddress, chainId
- safeNonce and competing proposal hashes
- signature counts vs threshold
- degraded class and firstSeen/lastSeen
- affected operation type and user impact level

---

## 5) Auditability and traceability

Every Safe flow records:
- `flowId`
- `traceId.root`
- `safeAddress`
- `safeTxHash`
- `safeNonce`
- proposal state transitions
- signature events (who/when/count)
- execution txHash (if executed)

Events:
- `safe_flow_detected`
- `safe_proposal_created`
- `safe_signature_recorded`
- `safe_queue_state_changed`
- `safe_execution_submitted`
- `safe_execution_finalized`
- `safe_degraded_mode_entered`

---

## 6) Validation scenarios

1. Embedded Safe happy path:
   - proposal -> signatures -> queue ready -> execute success.
2. Partial signatures only:
   - clearly non-executable until threshold met.
3. Nonce conflict:
   - canonical proposal selection required.
4. Safe service outage:
   - degraded banner + export/retry path.
5. Unsupported chain context:
   - hard block with deterministic guidance.

---

## 7) Acceptance mapping

- **Safe-specific flow variants** → Section 2 defines context variants, envelopes, and state model.
- **Signature/queue semantics handling** → Section 3 defines proposal lifecycle, threshold semantics, nonce conflicts, and execution guards.
- **Degraded-mode guidance for unsupported contexts** → Section 4 defines degraded classes, behavior policies, retry/escalation, and operator payload.
