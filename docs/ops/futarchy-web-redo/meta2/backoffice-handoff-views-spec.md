# WEBREDO-M2-14 — Backoffice Handoff Views Spec

Date: 2026-02-26 UTC  
Task: T652  
Parent: T597 (META-2)

## Objective

Define backoffice-only handoff views for operational actions and escalation workflows so operators can take ownership, resolve stuck states, and keep user-facing surfaces informed without exposing privileged controls.

---

## 1) Scope and principles

In scope:
- Backoffice views used by moderators, operations, and governance admins
- Operational handoff artifacts (owner, checklist, deadlines, blockers)
- Escalation state progression for stuck lifecycle states
- User-visible status mirroring (read-only, no privileged controls)

Out of scope:
- End-user proposal editing UX
- Market execution mechanics
- Incident management platform internals (PagerDuty/Jira/etc.)

Principles:
1. **Operator actions remain operator-only** (never available in user UI).
2. **Every handoff has one clear accountable owner**.
3. **Stuck state handling is explicit, timed, and auditable**.

---

## 2) Clear operator/user boundary

## 2.1 Surface split

### User-facing surfaces (public/app)
Allowed:
- current lifecycle status (`queued`, `evaluating`, `delayed`, etc.)
- plain-language delay reason category
- expected next update time
- escalation marker (`under operator review`)

Not allowed:
- reassign owner
- override transitions
- force retries
- view private notes/runbooks/incident links
- edit operational checklist

### Backoffice surfaces (ops console)
Allowed:
- claim/reassign ownership
- execute operational actions (retry, pause, unblock, override where policy allows)
- complete/waive checklist items with reason
- create and track escalations
- attach internal notes and incident references

Access policy:
- gated by capabilities (`ops.handoff.view`, `ops.handoff.assign`, `ops.handoff.resolve`, `ops.handoff.override`)
- server-side enforcement mandatory (UI hiding is not sufficient)

## 2.2 Boundary guardrails

- Any privileged action endpoint must reject non-operator roles with `BO_PERMISSION_DENIED`.
- Any object returned to user clients must redact internal fields:
  - `internalNotes`
  - `incidentRef`
  - `ownerContact`
  - `overrideReasonDetailed`
- Public delay reasons must map from internal codes to non-sensitive summaries.

---

## 3) Backoffice handoff views

## 3.1 View A: Handoff Queue (list)

Purpose: triage all open handoffs.

Columns:
- `itemId` (proposal/market/evaluation id)
- `currentState`
- `handoffState` (`new`, `claimed`, `in_progress`, `blocked`, `escalated`, `resolved`)
- `severity` (`low`, `medium`, `high`, `critical`)
- `owner`
- `createdAt`
- `lastActivityAt`
- `SLA due`
- `blockerAge`

Controls:
- filter by owner/severity/state
- quick action: `Claim`
- quick action: `Escalate`
- quick action: `Mark blocked`

## 3.2 View B: Handoff Detail (workbench)

Purpose: perform and document operational handoff resolution.

Panels:
1. **Context**: lifecycle timeline + dependency status snapshot
2. **Owner & SLA**: owner, backup owner, SLA clock, reassignment history
3. **Checklist**: required tasks with completion state
4. **Action log**: immutable event stream (attempts/success/failure)
5. **Escalation panel**: escalation level, incident ref, next checkpoint

Primary actions:
- `Assign owner`
- `Start handoff`
- `Complete checklist item`
- `Request help`
- `Escalate level`
- `Resolve handoff`

## 3.3 View C: Escalation Board (stuck-state control)

Purpose: manage aged/stuck operational items.

Swimlanes:
- `L0 Monitoring`
- `L1 Operator handling`
- `L2 Specialist required`
- `L3 Governance/admin decision`
- `Postmortem required`

Each card shows:
- item id + title
- owner + escalation owner
- blocked duration
- next mandatory action time
- top blocker code
- policy flag (`override required`, `dependency outage`, etc.)

---

## 4) Handoff checklist and owner assignment model

## 4.1 Owner assignment rules

- Every new handoff starts `owner = unassigned` and must be claimed before privileged actions.
- Exactly one **primary owner** is accountable at a time.
- Optional **secondary owner** for coverage; cannot replace primary accountability.
- Reassignment requires reason code and creates audit event.

Reason codes:
- `OWNER_SHIFT_CHANGE`
- `OWNER_SKILL_MISMATCH`
- `OWNER_CAPACITY`
- `OWNER_ESCALATED`

## 4.2 Required checklist template

Minimum checklist items:
1. Validate current state freshness (`<2 min` data age or explain stale read)
2. Verify dependency health (oracle/indexer/pipeline)
3. Confirm policy constraints before any override/retry
4. Execute remediation action with result capture
5. Post status update for user-facing mirror
6. Set next checkpoint ETA or resolve

Checklist behavior:
- item can be `todo`, `done`, `waived`
- `waived` requires reason + role with waive permission
- resolution is blocked until all required items are `done|waived`

## 4.3 Ownership and SLA cues in UI

- owner chip always visible in queue + detail views
- if unassigned > 5 min for high/critical, auto-page on-call operator
- SLA bar color:
  - green (<50% elapsed)
  - amber (50–85%)
  - red (>85%)
  - flashing red when breached

---

## 5) Stuck-state resolution workflow

## 5.1 Stuck-state detection

An item enters `blocked` when any condition holds:
- no state progress for configured threshold (default 15 min high severity, 30 min medium)
- repeated remediation failures beyond retry budget
- dependency outage prevents forward transition
- required owner action overdue

System emits `handoff.blocked_detected` with blocker metadata.

## 5.2 Resolution state machine

`in_progress -> blocked -> escalated(L1/L2/L3) -> mitigated -> resolved`  
or  
`in_progress -> blocked -> cancelled` (with reason, admin only)

State requirements:
- `blocked`: must include blocker code + next step
- `escalated`: must include escalation owner + deadline
- `mitigated`: mitigation applied, waiting for confirmation
- `resolved`: success criteria met, user mirror updated

## 5.3 Escalation workflow steps

1. **Detect + classify blocker** (`dependency_down`, `policy_conflict`, `data_divergence`, `manual_approval_needed`, `unknown`)
2. **Assign escalation owner** within SLA window
3. **Run level-specific runbook action** (L1/L2/L3)
4. **Record outcome** (`success`, `partial`, `failed`) and evidence
5. **Decide next branch**:
   - if success -> `mitigated` then `resolved`
   - if failed and escalation budget remains -> raise level
   - if failed at max level -> governance/admin decision required

## 5.4 Exit criteria for resolved

All required conditions:
- lifecycle can progress or was safely closed
- checklist complete (`done|waived` with justifications)
- accountable owner signs off
- user-facing status updated with non-sensitive summary
- final audit event written

---

## 6) Auditability and data contract

Every operator action writes immutable audit events with:
- `eventId`
- `timestampUtc`
- `itemId`
- `actorUserId`
- `actorRole`
- `action`
- `fromHandoffState`
- `toHandoffState`
- `ownerBefore`
- `ownerAfter`
- `reasonCode`
- `incidentRef` (internal, optional)
- `result`
- `correlationId`

Public mirror contract (safe fields only):
- `itemId`
- `publicStatus`
- `publicDelayReason`
- `escalated` (bool)
- `nextUpdateEta`
- `updatedAt`

---

## 7) Failure modes and guard behavior

- If assignment fails due to race condition: reject with `BO_OWNER_STALE`, prompt refresh.
- If owner missing for privileged action: reject with `BO_OWNER_REQUIRED`.
- If checklist incomplete on resolve: reject with `BO_CHECKLIST_INCOMPLETE`.
- If escalation deadline passes: auto-advance severity + notify on-call.
- If backoffice data unavailable: show degraded banner and freeze mutating actions, allow read-only last-known snapshot.

---

## 8) Acceptance mapping (T652)

- **Clear operator/user boundary:** explicit surface split, capability gating, and redaction rules.
- **Handoff checklist and owner assignment:** required template, owner accountability model, reassignment reasons, SLA cues.
- **Stuck-state resolution workflow:** formal stuck detection, escalation state machine, level-based workflow, and resolve exit criteria.
