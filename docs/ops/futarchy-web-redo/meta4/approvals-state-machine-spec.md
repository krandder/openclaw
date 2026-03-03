# WEBREDO-M4-09 — Approvals State Machine Spec (dedupe/redundancy prevention)

Task: T679  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define an explicit approvals state machine that prevents duplicate and redundant approvals in non-custodial transaction flows.

Scope:
- approval lifecycle states and deterministic transitions,
- dedupe keys and uniqueness constraints,
- concurrent action handling,
- approval invalidation and reuse policy.

Non-goals:
- replacing wallet provider signing UX,
- chain-specific allowance optimization internals,
- changing token contract semantics.

---

## 2) Explicit states/transitions and dedupe keys (required)

### 2.1 Canonical approval states

- `UNNEEDED`
- `REQUIRED`
- `PENDING_LOCAL`
- `SIGNING`
- `SUBMITTED`
- `CONFIRMING`
- `CONFIRMED_ACTIVE`
- `FAILED`
- `REVOKED`
- `EXPIRED`
- `SUPERSEDED`

State machine invariant:
- only one active approval intent per dedupe key may be in `PENDING_LOCAL|SIGNING|SUBMITTED|CONFIRMING` at a time.

### 2.2 Dedupe key contract

Canonical dedupe key:
- `approvalKey = hash(chainId + owner + token + spender + allowancePolicy + approvalMode + nonceDomain)`

Where:
- `allowancePolicy` encodes exact amount or policy class (`exact`, `bounded`, `max_uint`),
- `approvalMode` distinguishes one-shot vs reusable approval strategy,
- `nonceDomain` isolates independent tx queues where applicable.

Normalization requirements (deterministic):
- addresses lowercased and checksum-stripped before hashing,
- numeric fields serialized as canonical decimal strings,
- field order fixed and versioned (`approvalKeySchemaVersion`).

Uniqueness rules:
- dedupe key must be stable for semantically identical approval intents,
- key changes when any economically relevant field changes.

### 2.3 Required transitions

- `UNNEEDED -> REQUIRED` when allowance check fails.
- `REQUIRED -> PENDING_LOCAL` when approval intent created.
- `PENDING_LOCAL -> SIGNING` when wallet prompt opened.
- `SIGNING -> SUBMITTED` on signature + network submit success.
- `SUBMITTED -> CONFIRMING` when tx hash observed in mempool/receipt polling.
- `CONFIRMING -> CONFIRMED_ACTIVE` when required confirmations reached.
- `SIGNING|SUBMITTED|CONFIRMING -> FAILED` on rejection/revert/timeout.
- `CONFIRMED_ACTIVE -> REVOKED|EXPIRED|SUPERSEDED` via policy-driven invalidation.
- any non-terminal state -> `SUPERSEDED` when stricter/newer intent for same logical target replaces it.

### 2.4 Transition guards

- cannot enter `SIGNING` if another in-flight approval with same dedupe key exists.
- cannot enter `SUBMITTED` without wallet signature artifact.
- cannot enter `CONFIRMED_ACTIVE` without on-chain receipt + allowance verification.
- `SUPERSEDED` requires reference to `supersedingApprovalId`.

### 2.5 Deterministic records per transition

Each transition stores:
- `approvalId`
- `approvalKey`
- `fromState`, `toState`
- timestamp
- actor/event trigger
- txHash (if present)
- reason code

---

## 3) Concurrent action handling (required)

### 3.1 Concurrency model

Concurrency must be handled per `approvalKey` with single-flight semantics:
- one mutable in-flight intent per key,
- competing requests either attach to same in-flight intent or are deterministically rejected/superseded.

### 3.2 Race handling policy

When two requests for same key arrive concurrently:
1. first request acquires key lock and proceeds,
2. second request receives one of:
   - `ATTACHED_TO_INFLIGHT` (if semantically identical), or
   - `REJECTED_DUPLICATE` (if unsafe to attach), or
   - `SUPERSEDE_REQUESTED` (if higher-priority policy).

Fail-closed concurrency rule:
- if lock ownership cannot be determined conclusively, state must remain non-signing (`PENDING_LOCAL` or `FAILED`) and emit `APPROVAL_LOCK_CONFLICT`; duplicate signing prompts are prohibited.

### 3.3 Locking and timeout behavior

- lock scope: `approvalKey`
- lock TTL: 60s renewable while state is in active signing/submission path
- stale lock recovery:
  - if holder heartbeat absent > TTL and no txHash recorded, lock can be stolen with audit reason
  - if txHash exists, lock remains tied to confirmation monitor

### 3.4 Multi-tab / multi-device coordination

- state backend is source of truth; client tabs subscribe to same approval state stream.
- duplicate wallet prompts across tabs for same key are prohibited.
- if different devices start same approval, only first successful submit remains canonical; others marked `SUPERSEDED`.

### 3.5 Concurrent with changed parameters

If parameters differ but target token/spender are same:
- compute new dedupe key,
- evaluate overlap risk:
  - if new policy strictly supersedes old policy, mark prior as `SUPERSEDED`,
  - otherwise allow separate flow only when nonce domain isolation is guaranteed.

### 3.6 User-visible concurrent behavior

- show explicit “approval already in progress” state,
- offer actions: `track current`, `cancel local attempt`, `request supersede` (if allowed),
- never hide concurrent conflict outcomes.

---

## 4) Approval invalidation/reuse policy (required)

### 4.1 Reuse eligibility rules

Approval in `CONFIRMED_ACTIVE` is reusable only if:
- chainId/owner/token/spender match,
- allowance policy still satisfies required amount,
- no explicit revocation observed,
- policy TTL not exceeded,
- security posture has not tightened since approval issuance.

### 4.2 Invalidation triggers

Move approval to `REVOKED|EXPIRED|SUPERSEDED` on:
- on-chain allowance reduced below required threshold,
- explicit revoke tx confirmed,
- token/spender risk policy update invalidates previous approval,
- approval max-age exceeded,
- chain reorg invalidates confirmation beyond safety window.

### 4.3 Supersession policy

New approval may supersede prior active approval if:
- new policy is strictly safer/equal and operationally compatible, or
- old approval flagged by risk engine.

Supersession record must include:
- prior `approvalId`
- new `approvalId`
- supersession reason code
- operator/user actor context

### 4.4 Revalidation before reuse

Before reusing active approval:
- fetch latest allowance snapshot,
- verify spender contract identity,
- verify policy checksum/version,
- verify no pending revoke for same key.

Failure of any check forces transition to `REQUIRED` and new approval flow.

### 4.5 Partial consumption behavior

For exact/bounded approvals:
- track remaining allowance after each consuming tx,
- if remaining < required next amount, mark as effectively `REQUIRED` for next action.

For max approvals:
- still subject to risk-policy TTL and invalidation triggers.

---

## 5) Error taxonomy and deterministic responses

Canonical error codes:
- `APPROVAL_DUPLICATE_INFLIGHT`
- `APPROVAL_LOCK_CONFLICT`
- `APPROVAL_SIGN_REJECTED`
- `APPROVAL_SUBMIT_FAILED`
- `APPROVAL_CONFIRM_TIMEOUT`
- `APPROVAL_REUSE_INVALIDATED`
- `APPROVAL_SUPERSEDED`

All errors must include:
- `errorCode`
- `approvalId` (if allocated)
- `approvalKey`
- state at failure
- suggested remediation action

---

## 6) Auditability and observability

Required audit fields:
- approvalId
- approvalKey
- token, spender, owner, chainId
- allowancePolicy
- from/to state transitions with timestamps
- txHash + confirmation depth
- invalidation/supersession reason

Required events:
- `approval_intent_created`
- `approval_sign_requested`
- `approval_submitted`
- `approval_confirmed`
- `approval_failed`
- `approval_reused`
- `approval_invalidated`
- `approval_superseded`

---

## 7) Validation scenarios

1. Duplicate click same action:
   - one in-flight approval, second request attached/rejected deterministically.
2. Two tabs same approval key:
   - single wallet prompt path; no duplicate submit.
3. Approval confirmed then reused:
   - revalidation passes, no redundant approval requested.
4. Active approval invalidated by revoke:
   - next action returns to `REQUIRED`.
5. Safer policy update supersedes active approval:
   - prior approval marked `SUPERSEDED`, new flow created.

---

## 8) Acceptance mapping

- **Explicit states/transitions and dedupe keys** → Section 2 defines canonical states, guarded transitions, and dedupe key contract.
- **Concurrent action handling** → Section 3 defines single-flight concurrency, races, locking, and multi-client behavior.
- **Approval invalidation/reuse policy** → Section 4 defines eligibility, invalidation triggers, supersession, and revalidation rules.
