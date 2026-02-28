# WEBREDO-M1-05 — Transaction Orchestration State Machine Spec

Date: 2026-02-26  
Task: T625  
Parent: T596 (META-1)

## Objective

Specify a shared deterministic transaction orchestration state machine that all Futarchy web surfaces use for:

- preflight validation,
- approval planning/execution,
- submit + confirmation,
- reconciliation,
- recovery and replay.

This state machine is wallet-agnostic (EOA/Safe) and domain-agnostic (FAO, arbitration, markets), with standardized timeout/retry/idempotency/telemetry behavior.

---

## 1) Core model

Transaction intent = immutable request envelope:

- `intentId` (UUID v7)
- `idempotencyKey` (stable hash of action + args + actor + chain + nonceScope)
- `domain` (`fao|arb|markets`)
- `action` (e.g., `buy`, `ragequit`, `setEvaluator`, `swap`)
- `chainId`
- `walletMode` (`eoa|safe`)
- `createdAt`
- `policy` (timeouts, retry caps, simulation required)

Execution context = mutable runtime data:

- `state`
- `attempt`
- `approvalPlan`
- `simulationResult`
- `submitArtifact` (`txHash` or `safeTxHash`)
- `receipt`
- `reconcileResult`
- `error`

---

## 2) Deterministic states and transitions

States:

1. `IDLE`
2. `PRECHECK`
3. `PRECHECK_FAILED`
4. `SIMULATING`
5. `SIMULATION_FAILED`
6. `APPROVALS_PLANNING`
7. `APPROVAL_REQUIRED`
8. `APPROVAL_SUBMITTING`
9. `APPROVAL_CONFIRMING`
10. `APPROVAL_FAILED`
11. `READY_TO_SUBMIT`
12. `SUBMITTING`
13. `SUBMITTED_EOA`
14. `SUBMITTED_SAFE`
15. `SAFE_PENDING_EXECUTION`
16. `CONFIRMING_ONCHAIN`
17. `CONFIRMED`
18. `RECONCILING`
19. `RECONCILED`
20. `RECOVERABLE_ERROR`
21. `TERMINAL_ERROR`
22. `CANCELLED`

Terminal success state: `RECONCILED`  
Terminal failure states: `TERMINAL_ERROR`, `CANCELLED`

---

## 3) Transition table (high-level)

- `IDLE -> PRECHECK`
- `PRECHECK -> PRECHECK_FAILED` on hard precondition failure
- `PRECHECK -> SIMULATING` when simulation required
- `PRECHECK -> APPROVALS_PLANNING` when simulation optional/skipped
- `SIMULATING -> SIMULATION_FAILED` on revert/invalid quote
- `SIMULATING -> APPROVALS_PLANNING` on success
- `APPROVALS_PLANNING -> APPROVAL_REQUIRED` if any approval gap
- `APPROVALS_PLANNING -> READY_TO_SUBMIT` if no approval needed
- `APPROVAL_REQUIRED -> APPROVAL_SUBMITTING`
- `APPROVAL_SUBMITTING -> APPROVAL_CONFIRMING` on approval tx/safe artifact
- `APPROVAL_CONFIRMING -> APPROVAL_FAILED` on timeout/revert/reject
- `APPROVAL_CONFIRMING -> READY_TO_SUBMIT` on confirmed approvals
- `READY_TO_SUBMIT -> SUBMITTING`
- `SUBMITTING -> SUBMITTED_EOA` if txHash received
- `SUBMITTING -> SUBMITTED_SAFE` if safeTxHash received
- `SUBMITTED_EOA -> CONFIRMING_ONCHAIN`
- `SUBMITTED_SAFE -> SAFE_PENDING_EXECUTION`
- `SAFE_PENDING_EXECUTION -> CONFIRMING_ONCHAIN` when execution txHash appears
- `CONFIRMING_ONCHAIN -> CONFIRMED` on receipt success
- `CONFIRMED -> RECONCILING`
- `RECONCILING -> RECONCILED` on onchain/index reconciliation success
- Any non-terminal state -> `RECOVERABLE_ERROR` when policy allows retry/resume
- Any non-terminal state -> `TERMINAL_ERROR` on policy exhaustion/non-recoverable failure
- User action from pending states -> `CANCELLED` only before submit artifact exists

---

## 4) Timeout and retry policy (deterministic defaults)

Per-phase defaults:

- `PRECHECK`: 10s, retry 1
- `SIMULATING`: 20s, retry 1
- `APPROVAL_SUBMITTING`: 45s, retry 0 (user-sign interaction)
- `APPROVAL_CONFIRMING`: 120s, retry 2 with backoff
- `SUBMITTING`: 60s, retry 0 (avoid duplicate submits)
- `SAFE_PENDING_EXECUTION`: 10 min, poll every 4s, retry windowed
- `CONFIRMING_ONCHAIN`: 180s, retry receipt lookup 3
- `RECONCILING`: 120s, retry 3 (index fallback)

Retry backoff:
- exponential with jitter: `base * 2^n + jitter(0..base/2)`

Retry constraints:
- never auto-retry user signature prompts after rejection
- never auto-resubmit non-idempotent writes without replay token/checkpoint

Timeout escalation:
- when phase timeout exceeds threshold and retry budget exhausted -> `RECOVERABLE_ERROR` if resume possible, else `TERMINAL_ERROR`.

---

## 5) Idempotency and replay handling

## 5.1 Idempotency key

`idempotencyKey = hash(domain, action, canonicalArgs, actor, chainId, intentNonceScope)`

Rules:
- same idempotency key cannot produce two concurrent submit attempts.
- repeated user click resumes existing active intent instead of creating new one.

## 5.2 Replay-safe checkpoints

Persisted checkpoints:

- `cp.precheck.ok`
- `cp.simulation.ok`
- `cp.approvals.confirmed`
- `cp.submit.artifact` (`txHash` or `safeTxHash`)
- `cp.confirmed.receiptHash`
- `cp.reconcile.ok`

On restart/reload:
- resume from highest valid checkpoint.
- if `cp.submit.artifact` exists, skip submission and move to confirmation path.

## 5.3 Replacement/reorg handling

- tx replacement detection maps old->new hash; state remains `CONFIRMING_ONCHAIN` with updated artifact.
- reorg invalidation after temporary confirmation re-enters `CONFIRMING_ONCHAIN` with bounded retries.

---

## 6) Recovery paths

Recoverable classes:
- RPC transient unavailable
- indexing lag after confirmed receipt
- Safe indexing delay (safeTxHash not yet discoverable)
- chain changed mid-flow (resume after chain correction)

Non-recoverable classes:
- user rejected signing
- deterministic simulation revert with unchanged inputs
- unauthorized/permission revert
- malformed intent/configuration

Recovery actions:
- `resume(intentId)` from checkpoint
- `retryPhase(intentId, phase)` if phase marked retryable
- `abort(intentId)` if still pre-submit
- `forkNewIntentFrom(intentId)` for parameter changes

---

## 7) Telemetry hooks

Mandatory hook on each transition:

`onTransition(event)` payload:
- `intentId`, `idempotencyKey`
- `fromState`, `toState`
- `domain`, `action`, `walletMode`, `chainId`
- `attempt`, `durationMs`, `phaseTimeoutMs`
- `errorCode` (if any)
- `txHash`/`safeTxHash` (if available)

Aggregate metrics:
- conversion funnel by phase
- timeout rates by phase/connector/chain
- retry success rate
- reconciliation lag distribution
- Safe pending duration percentiles

---

## 8) User messaging hooks

State -> message key mapping contract:

- `PRECHECK`: `tx.precheck.in_progress`
- `SIMULATING`: `tx.simulation.in_progress`
- `APPROVAL_REQUIRED`: `tx.approval.required`
- `APPROVAL_CONFIRMING`: `tx.approval.confirming`
- `SUBMITTING`: `tx.submit.awaiting_signature`
- `SAFE_PENDING_EXECUTION`: `tx.safe.pending_execution`
- `CONFIRMING_ONCHAIN`: `tx.confirming.onchain`
- `RECONCILING`: `tx.reconciling`
- `RECONCILED`: `tx.success.reconciled`
- `RECOVERABLE_ERROR`: `tx.error.recoverable`
- `TERMINAL_ERROR`: `tx.error.terminal`

Message policy:
- no raw provider error strings shown directly; map via error taxonomy.
- each recoverable error must include explicit CTA (`retry`, `resume`, `switch_chain`, `open_wallet`, `view_safe_tx`).

---

## 9) Safe-specific branch behavior

Safe path overrides:

- `SUBMITTING -> SUBMITTED_SAFE` when `safeTxHash` returned
- enter `SAFE_PENDING_EXECUTION` and poll Safe service
- move to `CONFIRMING_ONCHAIN` only after execution txHash appears
- separate timeout/error codes for Safe indexing vs Safe execution

Safe replay rule:
- `safeTxHash` is authoritative checkpoint for resume; never re-submit write if safeTxHash already exists.

---

## 10) Reference pseudocode

```text
start(intent):
  assert unique(idempotencyKey)
  transition(IDLE, PRECHECK)
  precheck()
  if fail -> PRECHECK_FAILED -> TERMINAL_ERROR

  if policy.simulationRequired:
    transition(PRECHECK, SIMULATING)
    simulate()
    if fail -> SIMULATION_FAILED -> TERMINAL_ERROR

  transition(*, APPROVALS_PLANNING)
  plan = approvalPlan()
  if plan.required:
    run approval sub-flow until APPROVAL_CONFIRMING success

  transition(*, READY_TO_SUBMIT)
  transition(READY_TO_SUBMIT, SUBMITTING)
  artifact = submit()

  if artifact.safeTxHash:
    transition(SUBMITTING, SUBMITTED_SAFE)
    waitSafeExecution()
  else:
    transition(SUBMITTING, SUBMITTED_EOA)

  transition(*, CONFIRMING_ONCHAIN)
  waitReceipt()
  transition(CONFIRMING_ONCHAIN, CONFIRMED)

  transition(CONFIRMED, RECONCILING)
  reconcile()
  if ok -> RECONCILED else -> RECOVERABLE_ERROR/TERMINAL_ERROR by policy
```

---

## 11) Acceptance mapping

This spec satisfies T625 acceptance:

- **Deterministic states/transitions with timeout/retry**: explicit state list, transition logic, phase policies.
- **Idempotency + replay handling**: stable idempotency key, checkpoints, resume/replacement rules.
- **Telemetry + user messaging hooks**: mandatory transition telemetry payload and state-to-message contract.
