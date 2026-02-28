# WEBREDO-M2-13 — Admin Controls Spec (Retries / Rebindings)

Date: 2026-02-26  
Task: T651  
Parent: T597 (META-2)

## Objective

Specify administrative controls for retry and rebind operations with strict permission gates, safe defaults, explicit rollback/confirmation requirements, and complete action logging/auditability.

---

## 1) Scope

Admin operations in scope:
- retrying failed workflow stages (verification, evaluation, reconciliation, publication)
- rebinding references (snapshot link/version, tx hash binding, dependency pointer) where policy allows
- cancelling queued retries before execution

Out of scope:
- direct mutation of immutable historical records
- silent force-complete transitions without evidentiary trail

---

## 2) Permission gates and safe defaults (required)

## 2.1 Role model

Minimum roles:
- `viewer` — read-only
- `operator` — can initiate safe retries in allowed windows
- `admin` — can perform controlled rebindings and high-impact retries
- `security_approver` — second-party approval for high-risk actions

## 2.2 Permission matrix

- retry non-destructive failed stage:
  - allowed: `operator`, `admin`
  - blocked: `viewer`

- retry with override flags (skip non-critical check, force re-evaluate):
  - allowed: `admin` + dual approval

- rebind source reference (snapshot/tx linkage):
  - allowed: `admin` + dual approval

- rebind after terminal/finalized state:
  - default blocked; only emergency policy with dual approval and incident reference

## 2.3 Safe defaults

- all admin controls default to disabled until eligibility checks pass.
- default action mode is `dry-run preview`.
- high-risk actions require explicit two-step confirmation and second approver.
- no bulk retries/rebindings by default.

---

## 3) Eligibility and guardrail checks

Before enabling any action, system must validate:
- target record exists and is not corrupted
- current state is eligible for requested action
- action does not violate terminal-state policy
- no concurrent conflicting admin action lock exists
- dependency health meets minimum threshold (`critical` blocks unless emergency override policy)
- incident/ticket reference is attached for rebind or force override

If any check fails, action remains blocked with explicit reason code.

---

## 4) Retry control semantics

## 4.1 Retry modes

- `safe_retry` (default): rerun same stage with same inputs + latest dependencies
- `retry_from_checkpoint`: rerun from designated checkpoint boundary
- `retry_with_refresh`: rerun with re-fetched external dependencies

Disallowed by default:
- `force_success`
- retry skipping mandatory validation stages

## 4.2 Retry idempotency

- each retry request includes deterministic idempotency key.
- duplicate retries for same target + stage + inputs are deduplicated.
- retry execution lock prevents overlapping attempts on same target.

## 4.3 Retry limits

- per-stage retry cap configurable (e.g., max 3 automatic + 1 manual admin retry)
- exceeding cap requires escalation and explicit override justification.

---

## 5) Rebinding control semantics

## 5.1 Allowed rebind classes

- `snapshot_reference_rebind`
- `transaction_hash_rebind` (replacement tx linkage)
- `dependency_pointer_rebind` (e.g., index key mapping)

## 5.2 Rebind constraints

- rebind is append-only (old binding preserved in history)
- must record prior value, new value, and reason
- rebind cannot erase prior audit artifacts
- rebind after finalization requires emergency gate + second approver

## 5.3 Rebind validation

- target new reference must pass integrity checks (format, chain/context match, existence where queryable)
- cross-entity mismatch blocks operation

---

## 6) Rollback and confirmation requirements (required)

## 6.1 Confirmation requirements

Low-risk retry:
- one confirm step with summary

High-risk retry/rebind:
- two-step confirm:
  1. typed acknowledgment (`I UNDERSTAND`)
  2. second-party approval (security_approver/admin)

Confirmation summary must include:
- target id and current state
- requested action and risk level
- expected impact
- rollback availability
- linked incident/ticket id

## 6.2 Rollback requirements

Each action must define rollback plan before execution:
- rollback strategy (`revert_binding`, `restore_checkpoint`, `cancel_retry_queue`, `manual_reconciliation`)
- rollback owner and escalation target
- rollback window/SLO

If rollback strategy is unavailable for high-risk action, action is blocked.

## 6.3 Automatic rollback triggers

For eligible operations, system may auto-rollback when:
- post-action integrity check fails,
- state enters forbidden transition,
- dependency mismatch exceeds threshold.

Auto-rollback must itself be logged as admin action with linkage to parent operation.

---

## 7) Full administrative action logging contract (required)

## 7.1 Mandatory audit event schema

Every admin action emits immutable audit records with:
- `auditId`
- `timestamp`
- `actorId`
- `actorRole`
- `approverId` (if dual approval)
- `actionType` (`retry|rebind|cancel|rollback`)
- `targetType`
- `targetId`
- `oldState`
- `newState` (or expected state transition)
- `oldValue` / `newValue` (for rebind)
- `reasonCode`
- `freeformJustification`
- `riskLevel`
- `idempotencyKey`
- `incidentRef`
- `result` (`requested|approved|executed|failed|rolled_back`)
- `errorCode` (if failed)
- `correlationId`

## 7.2 Dual-sink logging requirement

Admin actions must be written to both:
1. primary administrative audit log
2. incident/change log sink

Fail-closed policy:
- if either sink write fails, execution is blocked (or marked failed pre-execution).
- failure to log generates immediate operator alert.

## 7.3 Log integrity

- append-only storage with tamper-evident hashing/chain.
- retention policy aligned with governance/compliance requirements.
- authorized read access only; edits/deletes prohibited.

---

## 8) UX behavior for admin controls

- controls hidden or disabled when user lacks permission.
- disabled controls show reason tooltip (`insufficient_role`, `state_ineligible`, `missing_approval`, etc.).
- risk badge shown for each action (`low|moderate|high|critical`).
- preview pane shows before/after diff for rebind actions.
- execution result panel links to audit records and incident reference.

---

## 9) Escalation and incident obligations

Escalate immediately when:
- high-risk action fails,
- rollback fails,
- dual-sink logging fails,
- repeated retries exceed configured caps.

Escalation payload minimum:
- action summary
- affected target/state
- failure reason
- audit id(s)
- recommended next step

---

## 10) QA acceptance checklist

Must verify:
- permission matrix enforcement for each action type,
- safe defaults (controls disabled + dry-run preview first),
- two-step + dual-approval requirements for high-risk actions,
- rollback prerequisites enforced and rollback path exercised,
- full audit schema emitted for requested/approved/executed/failed/rollback stages,
- fail-closed behavior when one audit sink fails.

---

## 11) Acceptance mapping

This spec satisfies T651 acceptance by defining:

- **Permission gates and safe defaults**: explicit role matrix, eligibility checks, and conservative defaults.
- **Rollback and confirmation requirements**: risk-tiered confirmation flow, rollback prerequisites, and automatic rollback triggers.
- **Full administrative action logging contract**: mandatory audit schema, dual-sink fail-closed logging, and integrity/retention constraints.
