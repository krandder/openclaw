# WEBREDO-M2-13 — Admin Controls Spec (Retries / Rebindings)

Date: 2026-03-03  
Task: T651  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define strict operational controls for admin-triggered retries and rebindings where policy permits, with:
- permission gates + safe defaults,
- explicit confirmation and rollback requirements,
- complete and tamper-evident administrative action logging.

This spec governs application/control-plane behavior only. It does **not** redefine protocol-level state transition legality.

---

## 1) Scope

In scope:
- retrying failed processing stages (verification, evaluation, indexing/reconciliation, publication)
- rebinding canonical references (snapshot pointer/version, tx linkage, dependency pointer) where policy allows
- cancellation of queued admin operations prior to execution
- rollback/recovery behavior after failed or unsafe admin operations

Out of scope:
- hard deletion or mutation of historical attempt/binding records
- bypassing immutable final-state constraints without explicit emergency policy path
- SIEM implementation details (only required logging contract)

---

## 2) Action taxonomy and risk tiers

### 2.1 Action classes

- **Retry actions** (same intent, new execution attempt)
  - `retry_transition_attempt`
  - `retry_verification_job`
  - `retry_snapshot_fetch`
  - `retry_index_reconciliation`

- **Rebinding actions** (change authoritative linkage/reference)
  - `rebind_transition_evidence`
  - `rebind_snapshot_link`
  - `rebind_outcome_reference`
  - `rebind_canonical_attempt`

### 2.2 Risk tiers

- **Tier 0 (low):** operational retry only; no canonical-state change possible
- **Tier 1 (moderate):** can affect integrity/evidence status but not canonical chain directly
- **Tier 2 (high):** can alter canonical reference graph or user-visible lifecycle interpretation
- **Tier 3 (critical):** can alter canonical current state/outcome binding

Default mapping:
- retry: Tier 0–1
- rebind: Tier 2–3

If policy cannot determine tier, action is blocked (`tier_unresolved`).

---

## 3) Permission gates and safe defaults (required)

### 3.1 Roles

- `viewer`: read-only access to admin history and audit records
- `operator`: execute Tier 0 retries
- `senior_operator`: execute Tier 1 retries; request Tier 2 operations
- `admin`: approve/execute Tier 2 operations
- `guardian`: required independent approver for Tier 3 operations
- `auditor`: read-only access to full audit exports (redaction policy applies in UI)

No self-elevation from the UI is permitted.

### 3.2 Mandatory permission gates

An action must remain disabled/blocked unless **all** gates pass:

1. **Role gate** — actor role meets minimum required role for action+tier
2. **State gate** — target entity state is eligible for requested action
3. **Integrity gate** — prerequisite evidence/checks present and valid
4. **Incident gate** — active Sev1/Sev2 restrictions allow this action class
5. **Rate-limit gate** — per-actor and per-entity limits not exceeded
6. **Concurrency gate** — no conflicting admin lock/workflow in progress
7. **Auth freshness gate** — MFA/session freshness within policy for Tier 2+
8. **Dual-control gate** — Tier 3 has distinct requester + approver
9. **Change-control gate** — required ticket/incident IDs attached for high-risk actions

If any gate fails, API returns `gateFailures[]` reason codes and UI must render explicit disable reason(s).

### 3.3 Safe defaults

Required defaults:
- deny-by-default for all retry/rebind actions
- controls hidden or disabled until eligibility is proven
- `dry_run_preview=true` by default for all Tier 1+
- bulk operations disabled by default (single target only)
- force/override flags disabled by default
- policy load failure => fail-closed (`policy_unavailable`)
- default execution mode is `queued_with_review`; immediate execution only when tier policy explicitly permits
- after any Tier 2+ execution, enforce cooldown lock on same entity/action for configured window (default 5m) unless emergency policy token present

### 3.4 Backend enforcement contract

UI checks are advisory only. Backend must re-evaluate all gates on request/approve/execute endpoints.

- policy version used by API responses must be logged
- if policy versions mismatch between request and execution, execution is blocked (`stale_policy_snapshot`)
- environment replay protection required (non-prod approval tokens cannot execute in prod)

---

## 4) Retry controls requirements

### 4.1 Eligible retry states

Retry controls are allowed only when prior attempt ended in retriable status:
- `timeout`
- `transient_upstream_failure`
- `index_lag`
- `nonce_conflict_recoverable`
- `quorum_data_not_ready`

Non-retriable statuses (`invalid_input`, `policy_denied`, `fraud_suspected`) must not expose retry execution controls.

### 4.2 Retry safety rules

- retry must preserve `attemptGroupKey` and create a new `attemptId`
- historical failed attempts are immutable and never overwritten/deleted
- deterministic idempotency key required for each retry request
- duplicate retry requests for same target/action/input are deduplicated
- entity lock prevents overlapping retries on same stage/target
- if outcome is uncertain, result remains `pending_confirmation` (no success copy)

### 4.3 Retry limits

Policy-bounded limits are required (default baseline):
- max 3 retries / 60 minutes / entity / action
- further retries require escalation + explicit override justification

---

## 5) Rebinding controls requirements

### 5.1 Allowed rebind reasons

Rebind requests must include a reason code + free-text justification:
- `reorg_correction`
- `index_reconciliation`
- `snapshot_relink`
- `evidence_pointer_corruption`
- `manual_override_authorized`

### 5.2 Rebind safety rules

- rebind is append-only: new binding record + previous marked superseded
- old and new references must be displayed in explicit diff before execution
- preflight validation required:
  - target existence and ownership/context consistency
  - chain/entity integrity checks
  - hash/signature checks where applicable
  - no conflicting in-flight admin workflow
- potential canonical-state mutation auto-promotes to Tier 3

### 5.3 Post-finalization restriction

Rebinding after terminal/finalized state is blocked by default.
Allowed only via emergency policy path with:
- Tier 3 dual control,
- incident reference,
- change ticket,
- explicit irreversible-risk acknowledgment.

---

## 6) Rollback and confirmation requirements (required)

### 6.1 Confirmation requirements

No single-click execution for Tier 1+ actions.

- **Tier 0:** single confirmation
- **Tier 1:** typed confirmation (`RETRY <entity-id>`) + attempt reference review
- **Tier 2:** typed confirmation (`REBIND <entity-id>`) + mandatory change ticket
- **Tier 3:** requester + distinct approver confirmations with independent auth challenge; incident ID required

Confirmation modal must include:
- target + current state
- action type + tier/risk
- expected side effects
- rollback class + rollback availability
- attached ticket/incident references
- immutable payload digest prior to final submit
- explicit policy snapshot version and gate decision summary used for this confirmation

Confirmation copy must be deterministic and non-ambiguous:
- include exact action verb (`Retry` vs `Rebind`),
- include whether canonical reference graph may change,
- include whether action is reversible under declared rollback class.

### 6.2 Rollback classes (must be known pre-execution)

Each action must declare one class:
- `auto_rollback`
- `manual_rollback_supported`
- `no_rollback`

If rollback class is unknown, action is blocked (`rollback_plan_missing`).

### 6.3 Rollback plan contract

Before execution, system must persist immutable `rollbackPlanId` containing:
- rollback class
- reversal target(s)
- owner + escalation contact
- rollback SLO/window
- runbook link (for manual rollback)

### 6.4 Rollback triggers

Post-action verification must trigger rollback/escalation on:
- integrity mismatch
- forbidden state transition
- canonical sequence invariant violation
- partial write / timeout failures

Required behavior:
1. `auto_rollback` => rollback immediately, set status `rolled_back`
2. `manual_rollback_supported` => open incident, lock high-risk actions on entity until cleared
3. `no_rollback` => force critical incident + banner `admin_intervention_required`

---

## 7) Full administrative action logging contract (required)

### 7.1 Logging principles

- append-only records
- every attempt logged (requested/denied/rejected/cancelled/failed/succeeded/rolled back)
- correlation across UI/API/worker/incident systems
- tamper-evident hash chain

### 7.2 Required AdminActionLog schema

Each emitted event must include:

- `logId` (UUID)
- `occurredAt` (RFC3339 UTC)
- `sequence` (monotonic per workflow)
- `eventType` (`admin_action_requested`, `admin_action_preflight_failed`, etc.)
- `actionType`
- `actionTier`
- `entityType`
- `entityId`
- `proposalId` / `marketId` (when applicable)
- `requestId`
- `workflowId`
- `actor.userId`
- `actor.role`
- `actor.sessionId`
- `actor.authMethod`
- `approver.userId` (nullable)
- `approver.role` (nullable)
- `approver.approvedAt` (nullable)
- `reasonCode`
- `reasonText`
- `changeTicketId` (required Tier 2+)
- `incidentId` (required Tier 3 and rollback failures)
- `preStateRef` (hash/digest)
- `postStateRef` (nullable on rejected/failed pre-exec)
- `payloadDigest` (sha256 canonical payload)
- `result.status` (`requested|approved|executed|rejected|failed|rolled_back|cancelled`)
- `result.errorCode` (nullable)
- `result.errorDetail` (nullable, redaction policy applies)
- `policySnapshot.policyVersion`
- `policySnapshot.featureFlags`
- `policySnapshot.gateDecisions[]`
- `client.ipHash`
- `client.userAgentHash`
- `client.appVersion`
- `integrity.prevLogHash`
- `integrity.entryHash`
- `integrity.auditSinkId` (identifier returned by durable audit sink)

### 7.3 Required lifecycle events

At minimum:
- `admin_action_requested`
- `admin_action_preflight_passed|failed`
- `admin_action_approved|rejected`
- `admin_action_executed|failed`
- `admin_action_postcheck_passed|failed`
- `admin_action_rollback_started|completed|failed` (when applicable)

All records in one workflow share `workflowId`.

### 7.4 Fail-closed audit write requirement

- Tier 2+ execution is blocked if audit write fails (`audit_write_failed`)
- Tier 0–1 may queue writes only with durable retry semantics; dropped logs prohibited
- any hash-chain gap or missing digest triggers immediate alert/on-call page

### 7.5 Retention and access

- minimum retention: 1 year hot + 6 years archive
- signed JSONL export with hash verification manifest required
- UI redaction allowed for sensitive fields by role; raw records preserved in secured audit store

---

## 8) UX obligations

- hidden/disabled controls when unauthorized or ineligible
- explicit disable reason tags (e.g., `insufficient_role`, `state_ineligible`, `missing_approval`, `policy_unavailable`)
- risk badge (`low|moderate|high|critical`) for each action
- before/after diff panel for all rebind actions
- result panel links to audit workflow and incident/change artifacts

---

## 9) Acceptance mapping (T651)

This spec satisfies T651 acceptance criteria:

- **Permission gates and safe defaults**
  - Sections 3.1–3.4 define role gates, hard eligibility checks, deny-by-default behavior, and backend fail-closed enforcement.

- **Rollback and confirmation requirements**
  - Sections 6.1–6.4 define tiered confirmations, dual control, mandatory rollback planning, and rollback trigger behavior.

- **Full administrative action logging contract**
  - Sections 7.1–7.5 define required schema, lifecycle events, fail-closed audit writes, tamper evidence, retention, and export requirements.

---

## 10) Verification checklist

Review should validate:
- unauthorized users cannot execute retry/rebind actions via UI or direct API
- safe defaults hold when policy/feature metadata is missing
- Tier 2/3 actions enforce ticket/incident + dual-control requirements
- rollback plan exists and is immutable before execution
- audit events are complete for success and failure paths
- Tier 2+ execution blocks if audit write fails
