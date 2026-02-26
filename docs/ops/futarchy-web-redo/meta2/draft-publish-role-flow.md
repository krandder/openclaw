# T641 — Draft/Publish Flow with Role Checks and Auditability

Date: 2026-02-26 UTC  
Parent: T597 (META-2)

## Objective
Define Townhall draft/publish lifecycle with explicit role-based access checks, transition guards, rejection semantics, and full action audit requirements.

Scope surface:
- `townhall.futarchy.ai`

---

## 1) Lifecycle state machine (authoring path)

Authoring lifecycle states:
1. `draft`
2. `submitted_for_review`
3. `published`
4. `queued`
5. `evaluating`
6. `settled`

Core authoring transitions in scope for this spec:
- `draft -> submitted_for_review`
- `submitted_for_review -> draft` (changes requested)
- `submitted_for_review -> published`
- `published -> queued`
- `queued -> evaluating`
- `evaluating -> settled`

Out-of-scope for this doc:
- settlement business logic details (covered in lifecycle/state docs)
- market execution mechanics (covered in Markets docs)

---

## 2) Role/capability matrix

Roles used:
- `proposer`
- `reviewer`
- `moderator`
- `governance-admin`
- `auditor` (read-only)

Capabilities:
- `proposal.create_draft`
- `proposal.edit_own_draft`
- `proposal.submit_for_review`
- `proposal.review`
- `proposal.request_changes`
- `proposal.publish`
- `proposal.queue`
- `proposal.force_state_transition`
- `proposal.settle`
- `proposal.view_audit_log`

| Capability | proposer | reviewer | moderator | governance-admin | auditor |
|---|---|---|---|---|---|
| create draft | ✅ | ❌ | ✅ | ✅ | ❌ |
| edit own draft | ✅ | ❌ | ✅ | ✅ | ❌ |
| submit for review | ✅ (own) | ❌ | ✅ | ✅ | ❌ |
| review (approve/reject) | ❌ | ✅ | ✅ | ✅ | ❌ |
| request changes | ❌ | ✅ | ✅ | ✅ | ❌ |
| publish | ❌ | ❌ | ✅ | ✅ | ❌ |
| queue | ❌ | ❌ | ✅ | ✅ | ❌ |
| force transition | ❌ | ❌ | ❌ | ✅ | ❌ |
| settle | ❌ | ❌ | ✅ | ✅ | ❌ |
| view audit log | ✅ (own proposals summary) | ✅ | ✅ | ✅ | ✅ |

Rules:
1. `proposer` cannot publish own submission directly.
2. `reviewer` cannot publish without moderator/admin role.
3. `governance-admin` can override transition guards only with reason code and incident link.

---

## 3) Transition guards and rejection reasons

## 3.1 `draft -> submitted_for_review`

Guards:
- proposal has required fields populated:
  - title
  - summary
  - rationale
  - impact section
  - linked market metadata (or explicit “none” justification)
- author has `proposal.submit_for_review`
- no active lock conflict

Rejection reason codes:
- `TP_GUARD_MISSING_REQUIRED_FIELDS`
- `TP_GUARD_PERMISSION_DENIED`
- `TP_GUARD_EDIT_CONFLICT`

## 3.2 `submitted_for_review -> draft` (changes requested)

Guards:
- actor has review privilege
- at least one structured change request is provided

Rejection reason codes:
- `TP_GUARD_PERMISSION_DENIED`
- `TP_GUARD_MISSING_CHANGE_REQUEST`

## 3.3 `submitted_for_review -> published`

Guards:
- actor has publish privilege (`moderator` or `governance-admin`)
- review checklist complete
- legal/risk copy requirements attached
- proposal state still `submitted_for_review` at write time

Rejection reason codes:
- `TP_GUARD_PERMISSION_DENIED`
- `TP_GUARD_REVIEW_INCOMPLETE`
- `TP_GUARD_COMPLIANCE_BLOCKED`
- `TP_GUARD_STATE_STALE`

## 3.4 `published -> queued`

Guards:
- queue window open
- proposal includes evaluation schedule metadata
- linked market reference valid (if required by policy)

Rejection reason codes:
- `TP_GUARD_QUEUE_WINDOW_CLOSED`
- `TP_GUARD_MISSING_SCHEDULE`
- `TP_GUARD_INVALID_MARKET_LINK`

## 3.5 `queued -> evaluating`

Guards:
- evaluation start time reached
- linked market available and healthy

Rejection reason codes:
- `TP_GUARD_EVAL_WINDOW_NOT_STARTED`
- `TP_GUARD_DEPENDENCY_UNHEALTHY`

## 3.6 `evaluating -> settled`

Guards:
- settlement prerequisites satisfied (policy-defined)
- final outcome payload complete

Rejection reason codes:
- `TP_GUARD_SETTLEMENT_PRECONDITION_FAILED`
- `TP_GUARD_MISSING_OUTCOME_PAYLOAD`

## 3.7 Forced transition (admin override)

Guards:
- actor has `proposal.force_state_transition`
- mandatory reason code
- mandatory incident/change-ticket reference
- step-up auth freshness <= 5 minutes

Rejection reason codes:
- `TP_GUARD_OVERRIDE_PERMISSION_DENIED`
- `TP_GUARD_MISSING_REASON_CODE`
- `TP_GUARD_MISSING_CHANGE_REFERENCE`
- `TP_GUARD_STEP_UP_REQUIRED`

---

## 4) Action audit trail requirements

Every transition attempt (success or failure) must produce an immutable audit event.

Required fields:
- `event_id`
- `timestamp_utc`
- `proposal_id`
- `from_state`
- `to_state_requested`
- `to_state_applied` (nullable on reject)
- `actor_user_id`
- `actor_roles`
- `capability_used`
- `result` (`allowed` / `rejected`)
- `rejection_reason_code` (nullable if allowed)
- `reason_text` (required for change requests and admin overrides)
- `correlation_id`
- `request_ip_hash`
- `session_id`
- `step_up_auth_used` (bool)
- `change_ticket_ref` (required for override/admin transitions)

Retention and integrity:
- retention minimum: 180 days online (longer archive per policy)
- write-once append semantics for audit table/topic
- no hard delete allowed for audit events

Visibility rules:
- proposer can see audit summary for own proposals
- moderator/admin/auditor can see full history
- sensitive fields (IP/session) masked in non-admin UI views

---

## 5) Rejection UX contract

For every rejection:
1. Show user-facing explanation mapped from rejection reason code.
2. Include next action guidance (fix fields, request reviewer, retry later, etc.).
3. Preserve unsaved draft data where possible.
4. Emit telemetry event with reason code and flow step.

Blocking rejection presentation:
- modal or inline blocking card near action controls
- include `error_ref` (`TP_*` code + correlation id)

---

## 6) Threat and abuse considerations

1. **Unauthorized publish escalation**
- Mitigation: strict capability checks + server-side enforcement + audit log.

2. **State race conditions**
- Mitigation: optimistic concurrency with stale-state guard (`TP_GUARD_STATE_STALE`).

3. **Silent admin overrides**
- Mitigation: mandatory reason + ticket + step-up auth + high-priority audit event.

4. **Reviewer abuse or arbitrary blocking**
- Mitigation: structured change-request requirement and moderation visibility.

---

## 7) Test requirements for implementation handoff

Minimum test suite:
1. role matrix permission tests for every transition
2. stale-state race tests for publish and queue operations
3. rejection reason coverage tests (all `TP_GUARD_*` codes)
4. audit event completeness tests (required fields present)
5. admin override tests (must fail without reason/ticket/step-up)

---

## 8) Acceptance check for T641

- Explicit role/capability matrix: **Yes**
- Transition guards and rejection reasons: **Yes**
- Full action audit trail requirements: **Yes**
