# WEBREDO-M4-10 — Safe App Compatibility + Safe-Aware UX Spec

Task: T680  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder  
Reviewer: hermes

## 1) Objective

Specify deterministic Safe compatibility and Safe-aware UX behavior across transaction flows so users never confuse multisig confirmation progress with final on-chain execution.

This specification defines:
- Safe-specific flow variants and routing rules,
- signature/threshold/queue (nonce) semantics,
- degraded-mode behavior for unsupported or uncertain Safe contexts.

Non-goals:
- changing Safe protocol internals,
- owner/threshold governance UX,
- generalized account abstraction behavior outside this product’s Safe compatibility boundary.

---

## 2) Compatibility model

### 2.1 Context classification (required before write actions)

Every write attempt MUST classify runtime context into exactly one class:

- `EOA_CONTEXT`
- `SAFE_CONTEXT_SUPPORTED`
- `SAFE_CONTEXT_PARTIAL`
- `SAFE_CONTEXT_UNSUPPORTED`

Minimum classification inputs:
- connected account type (EOA vs Safe address),
- embedded Safe App context detection,
- chain support matrix,
- ability to fetch Safe owners/threshold/current nonce,
- ability to propose/confirm,
- ability to execute (owner execute or approved relay path),
- indexer/service freshness for Safe tx status.

### 2.2 Compatibility mode resolution

For Safe-detected sessions, system MUST resolve one deterministic compatibility mode:

1. `FULL_LIFECYCLE_ENABLED`
   - propose/confirm/execute/monitor all supported,
   - state freshness within SLA.

2. `CONFIRM_ONLY_ENABLED`
   - propose/confirm path supported,
   - execute path unavailable or non-deterministic from current runtime.

3. `READ_ONLY_SAFE`
   - Safe metadata visible,
   - write lifecycle cannot be guaranteed.

4. `HARD_BLOCKED`
   - safety-critical unknowns or explicit policy disable.

System MUST persist `contextClass` + `compatibilityMode` on each flow attempt for auditability.

### 2.3 Safe runtime profiles

Runtime MUST also map to one profile:

- `SAFE_APP_EMBEDDED_FULL`
- `SAFE_APP_EMBEDDED_CONFIRM_ONLY`
- `SAFE_EXTERNAL_CONNECTED_SAFE`
- `SAFE_EXTERNAL_UNSUPPORTED`

Profiles do not override capability checks; they constrain what can be enabled.

---

## 3) Safe-specific flow variants

### 3.1 Variant A — EOA baseline

`wallet_gate -> approval_gate(if needed) -> sign -> submit -> reconcile -> finalized`

No Safe threshold or nonce queue semantics apply.

### 3.2 Variant B — Safe full lifecycle (`FULL_LIFECYCLE_ENABLED`)

`wallet_gate -> safe_prereq_check -> safe_propose_or_confirm -> safe_confirmation_tracking -> safe_queue_check -> safe_execute -> reconcile -> finalized`

Rules:
- confirmation success != execution success,
- threshold + queue-head eligibility gate execution,
- remote actor updates must re-bind local state.

### 3.3 Variant C — Safe confirm-only (`CONFIRM_ONLY_ENABLED`)

`wallet_gate -> safe_prereq_check -> safe_propose_or_confirm -> safe_monitor_or_handoff`

Rules:
- app MUST expose explicit external handoff (`Continue in Safe`),
- app MUST continue monitoring status updates,
- app MUST NOT enable execute CTA locally.

### 3.4 Variant D — Safe degraded/unsupported (`READ_ONLY_SAFE` or `HARD_BLOCKED`)

Rules:
- write CTAs disabled by policy,
- read/quote/simulation MAY remain available,
- no wallet prompt if deterministic completion is impossible,
- one deterministic remediation CTA must be shown.

---

## 4) Signature + queue semantics (normative)

### 4.1 Signature semantics

Safe signatures represent authorization progress, not final settlement.

UI/API MUST represent separately:
- `confirmationCount`,
- `threshold`,
- `confirmedByCurrentOwner`,
- `isExecutableNow`,
- `canCurrentUserExecute`,
- `isExecuted`.

Copy constraints:
- MUST NOT label confirmation as “executed” or “sent on-chain”,
- SHOULD use language pattern: `Confirmed in Safe (X/Y). Waiting for execution.`

### 4.2 Queue (nonce) semantics

Safe execution is nonce-serial:
- each proposal bound to immutable `safeNonce`,
- transaction executable only when all lower nonces are resolved.

If queue-blocked:
- flow state MUST be `SAFE_QUEUE_BLOCKED_BY_NONCE`,
- include `blockingSafeNonce` and references if available,
- primary CTA MUST switch to deterministic queue action (`View blocking tx`, `Open Safe queue`, or `Wait`).

Deterministic queue refresh rule:
- queue-head checks must use a bounded freshness window; stale queue data cannot be treated as executable eligibility,
- if queue state cannot be refreshed within timeout, transition to degraded mode reason `SAFE_QUEUE_STATE_UNCERTAIN`.

### 4.3 Replacement/cancellation handling

For same-nonce replacement:
- previous candidate marked `SAFE_TX_REPLACED`,
- stale execute actions disabled,
- user must refresh/re-bind before any action.

For cancellation:
- state reason `SAFE_TX_CANCELLED`,
- user can restart from proposal-ready state with fresh intent binding.

For remote execution:
- local state MUST jump to execution/reconciliation states once detected,
- action CTA replaced by status CTA.

### 4.4 Freshness safeguards

Because Safe state can change outside session:
- snapshots older than `safeStatusMaxAgeMs` are stale,
- stale state MUST disable execute CTA until refresh,
- payload must include `statusObservedAt` + `statusSource`,
- execute attempt MUST be rejected if latest state says non-executable.

On refresh timeout (`safeStatusRefreshTimeoutMs` exceeded):
- downgrade to degraded mode with explicit reason,
- do not allow speculative execution attempts.

---

## 5) Safe lifecycle state contract

### 5.1 Canonical states

- `SAFE_PREREQ_CHECKING`
- `SAFE_READY_TO_PROPOSE`
- `SAFE_CONFIRM_PENDING`
- `SAFE_CONFIRM_RECORDED`
- `SAFE_WAITING_OTHER_OWNERS`
- `SAFE_THRESHOLD_REACHED`
- `SAFE_QUEUE_BLOCKED_BY_NONCE`
- `SAFE_READY_TO_EXECUTE`
- `SAFE_EXECUTE_PENDING`
- `SAFE_EXECUTE_SUBMITTED`
- `SAFE_EXECUTED_RECONCILING`
- terminal: `FINALIZED_SUCCESS | FINALIZED_WITH_WARNING | FAILED_RECOVERABLE | FAILED_TERMINAL | ESCALATED_MANUAL_REVIEW`

### 5.2 Required transitions

1. `SAFE_PREREQ_CHECKING -> SAFE_READY_TO_PROPOSE`
2. `SAFE_READY_TO_PROPOSE -> SAFE_CONFIRM_PENDING`
3. `SAFE_CONFIRM_PENDING -> SAFE_CONFIRM_RECORDED`
4. `SAFE_CONFIRM_RECORDED -> SAFE_WAITING_OTHER_OWNERS` when `confirmationCount < threshold`
5. `SAFE_CONFIRM_RECORDED -> SAFE_THRESHOLD_REACHED` when `confirmationCount >= threshold`
6. `SAFE_THRESHOLD_REACHED -> SAFE_QUEUE_BLOCKED_BY_NONCE` if lower nonce unresolved
7. `SAFE_THRESHOLD_REACHED -> SAFE_READY_TO_EXECUTE` if queue head
8. `SAFE_READY_TO_EXECUTE -> SAFE_EXECUTE_PENDING`
9. `SAFE_EXECUTE_PENDING -> SAFE_EXECUTE_SUBMITTED`
10. `SAFE_EXECUTE_SUBMITTED -> SAFE_EXECUTED_RECONCILING`
11. `SAFE_EXECUTED_RECONCILING -> terminal`

### 5.3 Illegal transitions (MUST reject)

- confirm-recorded directly to finalized-success,
- waiting-other-owners directly to execute-pending,
- queue-blocked directly to execute-pending,
- confirm-pending to execute-pending unless external refresh proves threshold+queue readiness.

---

## 6) Safe-aware UX behavior

### 6.1 Primary CTA mapping

- `SAFE_READY_TO_PROPOSE` → `Confirm in Safe`
- `SAFE_WAITING_OTHER_OWNERS` → `Waiting for other owners (X/Y)`
- `SAFE_THRESHOLD_REACHED` + queue clear → `Execute transaction`
- `SAFE_QUEUE_BLOCKED_BY_NONCE` → `Blocked by earlier Safe transaction`
- `SAFE_EXECUTE_SUBMITTED` → `Execution pending on-chain`

Only one primary CTA may be active at a time.

### 6.2 Required terminology distinctions

UX MUST clearly distinguish:
- **Confirmed** (owner signature/confirmation recorded),
- **Queued** (threshold met but blocked by nonce ordering),
- **Ready to execute** (threshold + queue satisfied),
- **Executed** (on-chain inclusion),
- **Finalized** (post-trade reconciliation complete).

### 6.3 Cross-actor transparency

Because other owners can act externally, refresh logic MUST:
- invalidate stale local CTA,
- show update notices (`Another owner confirmed`, `Threshold reached`, `Executed by another owner`),
- preserve lineage (`flowId`, `safeTxId`).

### 6.4 UX by compatibility mode

- `FULL_LIFECYCLE_ENABLED`
  - full progress rail + deterministic action panel.
- `CONFIRM_ONLY_ENABLED`
  - monitoring + handoff panel; no execute CTA.
- `READ_ONLY_SAFE`
  - no write controls; reason + remediation CTA.
- `HARD_BLOCKED`
  - critical blocking banner with explicit reason code and acknowledgement flow.

---

## 7) Degraded-mode policy for unsupported contexts

### 7.1 Degraded classes

- `DEGRADED_READ_ONLY`
- `DEGRADED_EXTERNAL_HANDOFF`
- `DEGRADED_BLOCKED`

### 7.2 Required behavior

In degraded mode, system MUST:
- disable ambiguous write CTAs,
- keep continuity artifacts (`intentId`, `quoteId`, simulation references),
- expose one deterministic remediation CTA,
- surface explicit reason code + severity.

### 7.3 Minimum reason code set

- `SAFE_UNSUPPORTED_CHAIN`
- `SAFE_METADATA_UNAVAILABLE`
- `SAFE_THRESHOLD_UNKNOWN`
- `SAFE_QUEUE_STATE_UNCERTAIN`
- `SAFE_TX_SERVICE_UNREACHABLE`
- `SAFE_EXECUTION_PATH_UNAVAILABLE`
- `SAFE_POLICY_DISABLED`

### 7.4 Fallback rules

- If EOA fallback is safe, offer explicit account-switch CTA with warning.
- MUST NOT silently fall through from Safe context into EOA write path.
- If neither path is safe, remain blocked/read-only.

---

## 8) Auditability + observability

### 8.1 Required IDs

- `flowId`, `intentId`, `quoteId`, `simulationId`
- `safeAddress`, `safeTxId`, `safeNonce`
- `confirmationCount`, `threshold`
- `executionTxHash` (if present)
- reconciliation/audit bundle identifiers

### 8.2 Required events

- `safe_context_classified`
- `safe_profile_resolved`
- `safe_tx_proposed_or_confirmed`
- `safe_confirmation_progress`
- `safe_threshold_reached`
- `safe_queue_blocked`
- `safe_execute_requested`
- `safe_execute_submitted`
- `safe_execute_included`
- `safe_finalize_result`
- `safe_degraded_mode_entered`

Every event MUST include `reasonCode` and `attemptIndex`.

Trace propagation requirement:
- all Safe events must include `flowId` + root trace correlation id; missing trace linkage is `SAFE_EVENT_UNTRACED` and blocks terminal “finalized success” labeling until repaired.

---

## 9) Acceptance mapping

- **Safe-specific flow variants**
  - Covered in Sections 2 and 3 (classification, compatibility modes, A/B/C/D variants).

- **Signature/queue semantics handling**
  - Covered in Sections 4 and 5 (confirmation vs execution semantics, threshold/nonce queue logic, replacement/cancel, required and illegal transitions).

- **Degraded-mode guidance for unsupported contexts**
  - Covered in Section 7 (degraded classes, reason codes, gating and fallback rules).

---

## 10) Out of scope

- Safe owner management and threshold governance UX,
- relayer/sponsorship business policy,
- generic AA orchestration outside this Safe compatibility contract.