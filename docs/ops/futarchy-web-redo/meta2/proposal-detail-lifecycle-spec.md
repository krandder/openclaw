# WEBREDO-M2-06 — Proposal Detail Lifecycle Timeline Spec

Date: 2026-02-26  
Task: T644  
Parent: T597 (META-2)

## Objective

Define the proposal detail page as the canonical lifecycle source of truth, including:

- full timeline of proposal state transitions,
- evidence and audit-trail rendering requirements,
- robust handling for rebind/retry/resolution-dispute edge cases.

---

## 1) Lifecycle timeline model (all states)

State groups and canonical order:

1. `draft_local`
2. `draft_saved`
3. `submitted_pending_ack`
4. `submitted_acknowledged`
5. `snapshot_link_pending` (if applicable)
6. `snapshot_verified_ok|warning|mismatch`
7. `voting_scheduled`
8. `voting_live`
9. `voting_ended_pending_tally`
10. `tallied`
11. `execution_pending` (if executable governance action)
12. `executed|execution_failed`
13. `resolution_pending` (market-linked proposals)
14. `resolved`
15. `contested` (dispute open)
16. `dispute_resolved`
17. terminal:
   - `closed_success`
   - `closed_rejected`
   - `closed_void`

Timeline event model:
- `eventId`
- `stateFrom`
- `stateTo`
- `timestamp`
- `actor` (user/system/operator)
- `source` (townhall/snapshot/chain/indexer/operator)
- `evidenceRefs[]`
- `status` (`confirmed|pending|failed|reverted`)

Rules:
- timeline is append-only (no deletion of history)
- corrections are represented as new compensating events (not mutation of past events)
- pending events visibly differentiated from confirmed events

---

## 2) Timeline rendering requirements

## 2.1 Visual structure

- vertical chronological timeline with grouped milestones:
  - Authoring
  - Verification
  - Voting
  - Execution
  - Resolution/Dispute
- each node shows:
  - state label
  - relative + absolute timestamp
  - actor/source badge
  - status badge

## 2.2 Interaction requirements

- click node to open evidence drawer scoped to that transition
- filtering toggles:
  - `all`
  - `governance`
  - `snapshot`
  - `chain execution`
  - `disputes`
- collapse/expand minor system events

## 2.3 Data quality indicators

- stale data banner if timeline freshness SLA breached
- mismatch badge if cross-source state conflict detected
- “last verified at” metadata at top-level

---

## 3) Evidence/audit-trail panel requirements

Panel sections per selected transition:

1. **Transition summary**
   - from/to state
   - decision reason / trigger
2. **Source evidence**
   - tx hash / block / log index
   - snapshot proposal link + verification status
   - indexer/subgraph checkpoint references
3. **Actor and authorization**
   - actor id (pseudonymous where needed)
   - role/permission context at action time
4. **Integrity checks**
   - content hash comparison
   - snapshot link verification status
   - signature or attestation metadata if available
5. **Audit metadata**
   - eventId
   - traceId/incidentId links
   - retry/rebind markers

Evidence panel behavior:
- read-only for most users
- operators can append remediation notes (audited)
- all external links open in safe target with host allowlist checks

---

## 4) Edge cases and resolution behavior

## 4.1 Rebind edge case (snapshot/market re-link)

Trigger:
- original external link invalid/mismatched and approved relink required.

Handling:
- timeline adds `rebind_requested` then `rebind_applied` or `rebind_rejected`
- previous link retained in history (never hidden)
- affected verification state recalculated and shown as new timeline branch event

UI:
- explicit “rebound from X to Y” event row
- operator reason required and visible in evidence panel

## 4.2 Retry edge case (submission/execution retries)

Trigger:
- timeout/transient failure in submission, tally fetch, execution, or verification.

Handling:
- retries create explicit `retry_attempted` events with attempt number
- idempotency key ties retries to original action intent
- if eventual success, timeline shows retry chain then successful transition

UI:
- grouped retries under parent event with expandable attempt details

## 4.3 Resolution dispute edge case

Trigger:
- proposal outcome disputed (manual or contract/arbitration path).

Handling:
- enter `contested` state
- freeze downstream “final” badges until dispute closure
- show dispute timeline sub-track:
  - dispute opened
  - evidence submitted
  - arbitration decision
  - dispute resolved

UI:
- high-severity banner while contested
- final outcome labels include `post-dispute` marker when applicable

## 4.4 Reorg/revert edge case

Trigger:
- previously confirmed onchain transition reorged/reverted.

Handling:
- append `reverted` event linked to affected transition
- reopen prior pending state (`execution_pending`, etc.)
- show integrity warning until reconfirmed

---

## 5) Failure and recovery UX

Failure classes:
- source unavailable
- integrity mismatch
- stale verification
- authorization mismatch
- execution revert

Recovery actions (by role):
- user: refresh, view details, contact operator
- operator: retry verification, rebind link, initiate dispute workflow, append remediation notes

All recovery actions must produce audit events and appear in timeline.

---

## 6) Accessibility and usability

- timeline nodes keyboard-focusable
- status and severity not color-only (icon + text)
- evidence drawer supports screen-reader landmarks
- timestamps available in human + machine-readable format

---

## 7) Telemetry hooks

Events:
- `proposal.timeline.rendered`
- `proposal.timeline.node_opened`
- `proposal.evidence.panel_opened`
- `proposal.lifecycle.rebind_requested|applied|failed`
- `proposal.lifecycle.retry_attempted`
- `proposal.lifecycle.dispute_opened|resolved`

KPIs:
- mean time between major lifecycle transitions
- mismatch incidence rate
- dispute resolution duration
- retry success rate

---

## 8) Acceptance mapping

This spec satisfies T644 acceptance by defining:

- **Timeline model for all lifecycle states**: full canonical state set with transition event model.
- **Evidence/audit-trail panel requirements**: required sections, fields, and behavior for transition evidence rendering.
- **Edge cases for rebind/retry/resolution disputes**: explicit trigger handling, state transitions, and UX/audit behavior.
