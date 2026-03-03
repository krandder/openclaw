# WEBREDO-M2-06 — Proposal Detail Lifecycle Timeline Spec

Date: 2026-03-03  
Task: T644  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define the proposal detail page as the canonical lifecycle source of truth, including:

- full timeline model for all proposal lifecycle states,
- evidence and audit-trail rendering requirements,
- explicit edge-case handling for rebind, retry, and resolution-dispute flows.

This spec defines the UI behavior, data contract, and fail-closed rendering rules for lifecycle evidence.

---

## 1) Lifecycle timeline model (all states)

## 1.1 Canonical lifecycle states

### Authoring
1. `draft_local`
2. `draft_saved`
3. `draft_abandoned` (terminal for never-submitted drafts)

### Submission and verification
4. `submitted_pending_ack`
5. `submitted_acknowledged`
6. `snapshot_link_pending` (conditional)
7. `snapshot_verified_ok`
8. `snapshot_verified_warning`
9. `snapshot_verified_mismatch`
10. `verification_rebind_required` (conditional)

### Voting
11. `voting_scheduled`
12. `voting_live`
13. `voting_paused` (exceptional governance pause)
14. `voting_ended_pending_tally`
15. `tallied`
16. `quorum_failed`
17. `proposal_rejected`

### Execution (conditional)
18. `execution_pending`
19. `execution_in_progress`
20. `executed`
21. `execution_failed`
22. `execution_reverted`

### Resolution and dispute (market-linked / arbitration-linked)
23. `resolution_pending`
24. `resolved`
25. `contested`
26. `dispute_under_review`
27. `dispute_resolved_upheld`
28. `dispute_resolved_overturned`

### Terminal closure
29. `closed_success`
30. `closed_rejected`
31. `closed_void`
32. `closed_canceled`

Notes:
- Not all proposals pass through all states (state graph is type-conditional).
- `closed_*` is mandatory terminal projection for every proposal.

## 1.2 Timeline event schema (append-only)

Each timeline entry uses:

- `eventId` (stable UUID)
- `proposalId`
- `stateFrom`
- `stateTo`
- `occurredAt` (UTC ISO)
- `actor` (`user|system|operator|contract`)
- `actorId` (redacted/pseudonymous where required)
- `source` (`townhall|snapshot|chain|indexer|operator`)
- `status` (`pending|confirmed|failed|reverted`)
- `reasonCode` (stable enum)
- `reasonText` (human-readable explanation)
- `evidenceRefs[]` (tx hash, snapshot URI, attestations, incident refs)
- `traceId` (cross-system correlation)
- `incidentId` (optional)
- `retryOfEventId` (optional)
- `rebindOfEventId` (optional)
- `disputeCaseId` (optional)

Rules:
- Timeline is append-only; no historical deletion/rewrite.
- Corrections are represented as compensating events.
- Pending and confirmed states must be visually distinct.
- If ordering timestamps collide, UI sorts by `occurredAt` then `eventId`.

## 1.3 State transition rules

- `stateTo` must be valid for current workflow type.
- Illegal transitions are still shown if emitted by backend, but flagged `invalid_transition_observed` with severity warning and evidence link.
- If data sources disagree (e.g., chain says `executed`, indexer says `pending`), timeline enters `consistency_warning` visual mode; no silent reconciliation.

---

## 2) Timeline rendering requirements

## 2.1 Primary layout

- Vertical timeline with grouped stages:
  - Authoring
  - Submission/Verification
  - Voting
  - Execution
  - Resolution/Dispute
  - Closure
- Each node includes:
  - state label
  - absolute UTC + localized timestamp
  - actor/source badge
  - status badge (`pending|confirmed|failed|reverted`)
  - quick evidence count indicator

## 2.2 Timeline interaction behavior

- Click/select node opens evidence drawer scoped to node.
- Keyboard navigation:
  - up/down to move node focus
  - Enter/Space opens evidence drawer
- Filters:
  - `all`
  - `governance`
  - `verification`
  - `execution`
  - `disputes`
  - `operator-actions`
- Toggle to collapse noisy system events while preserving count.

## 2.3 Freshness and consistency indicators

Top-of-page status strip must show:
- `lastLifecycleUpdateAt`
- `lastEvidenceSyncAt`
- freshness SLA state (`healthy|stale|degraded`)
- consistency state (`consistent|warning|mismatch`)

If stale/mismatch:
- show non-dismissable warning banner with “view impacted events” CTA,
- affected nodes carry mismatch icon and tooltip.

---

## 3) Evidence/audit-trail panel requirements

For selected transition, evidence drawer includes:

1. **Transition summary**
   - `stateFrom -> stateTo`
   - timestamp
   - reason code + reason text
2. **Source evidence**
   - tx hash/block/log index (when onchain)
   - snapshot reference + verification verdict
   - indexer checkpoint/version
3. **Authorization context**
   - actor role at action time
   - permission/policy version used
   - signer/account identity reference
4. **Integrity checks**
   - payload hash and canonical hash comparison
   - signature/attestation metadata
   - drift/mismatch verdict
5. **Audit linkage**
   - eventId, traceId, incidentId
   - parent event links (`retryOfEventId`, `rebindOfEventId`)
   - dispute case links
6. **Operator notes (audited append-only)**
   - visible chronology of remediation notes
   - author + timestamp + note category

Panel behavior requirements:
- Read-only for non-operators.
- External links open with safe target and host validation.
- Evidence fetch failures show explicit fallback (`evidence_unavailable`) and keep timeline usable.

---

## 4) Edge cases and resolution behavior

## 4.1 Rebind edge case (snapshot/market relink)

Trigger:
- linked snapshot/market reference invalid, stale, or policy-rejected.

Required timeline events:
- `rebind_requested`
- `rebind_validated` or `rebind_rejected`
- `rebind_applied` (if approved)
- follow-up verification event (`snapshot_verified_*` recalculated)

Rules:
- Prior link is retained and visible (never overwritten in place).
- Rebind requires operator reason and approval evidence.
- UI marks impacted downstream states as “derived from rebound link”.

## 4.2 Retry edge case (submission/verification/execution)

Trigger:
- timeout, transient RPC/indexer failure, or idempotent submit replay.

Required behavior:
- each retry creates explicit `retry_attempted` event with attempt index,
- retries chain to parent via `retryOfEventId`,
- success path keeps full attempt history,
- retry budget exhaustion emits `retry_exhausted` + escalation marker.

UI:
- grouped retry stack under parent event,
- expandable per-attempt diagnostics (latency, error code, endpoint/source).

## 4.3 Resolution dispute edge case

Trigger:
- outcome challenged by eligible actor or automated integrity detector.

Required behavior:
- transition to `contested` freezes final-success badge,
- dispute sub-track shows:
  - `dispute_opened`
  - `evidence_submitted`
  - `review_started`
  - `decision_recorded`
  - `dispute_resolved_upheld|overturned`
- closure state updated accordingly (`closed_success` vs `closed_void`/adjusted path).

UI:
- persistent high-severity contested banner,
- dispute case ID always visible,
- final label must include `post-dispute` when applicable.

## 4.4 Reorg/revert edge case

Trigger:
- previously confirmed onchain transition removed/reverted.

Required behavior:
- append `reverted` event linked to original transition,
- return workflow to the nearest valid pending state,
- require reconfirmation before terminal badges reappear.

## 4.5 Partial evidence availability

Trigger:
- some sources available (e.g., chain) while others unavailable (e.g., indexer).

Required behavior:
- timeline remains visible with per-source confidence tags,
- evidence drawer shows unavailable sections explicitly,
- submit/execute controls outside permitted scope remain fail-closed.

---

## 5) Failure and recovery UX

Failure classes:
- `source_unavailable`
- `timeline_mismatch`
- `stale_evidence`
- `authorization_mismatch`
- `execution_revert`
- `dispute_sync_error`

For each failure class, UI must provide:
- plain-language failure reason,
- data safety statement,
- primary deterministic next action,
- reference IDs (trace/incident/event) when available.

Role-based recovery actions:
- user: `refresh`, `view_evidence`, `contact_operator`
- operator: `retry_sync`, `retry_verification`, `rebind_reference`, `open_dispute`, `append_remediation_note`

All recovery actions must emit new timeline/audit events.

---

## 6) Accessibility and usability requirements

- Timeline nodes are keyboard focusable and screen-reader labeled.
- Status/severity encoding is never color-only (icon + text).
- Evidence drawer uses landmarks/headings and maintains focus trap.
- Timestamps include machine-readable and localized formats.
- Motion/animation is reduced when user prefers reduced motion.

---

## 7) Telemetry and observability

Required events:
- `proposal.timeline.rendered`
- `proposal.timeline.filter_changed`
- `proposal.timeline.node_opened`
- `proposal.evidence.panel_opened`
- `proposal.lifecycle.rebind_requested|applied|rejected`
- `proposal.lifecycle.retry_attempted|retry_exhausted`
- `proposal.lifecycle.dispute_opened|decision_recorded|resolved`
- `proposal.lifecycle.reverted_detected`

Core KPIs:
- mean time between lifecycle milestones,
- mismatch incidence rate,
- evidence availability rate by source,
- retry success rate and retry-exhaustion rate,
- dispute duration percentiles.

---

## 8) Spec-level verification scenarios

1. Render full lifecycle for each proposal class (non-market, market-linked, executable governance).
2. Verify append-only timeline behavior with compensating events.
3. Validate evidence drawer fields for chain + snapshot + indexer sourced events.
4. Rebind flow: requested -> approved -> applied -> reverified.
5. Retry flow: multiple failed attempts then success, preserving attempt chain.
6. Dispute flow: contested banner + sub-track + final post-dispute marker.
7. Reorg/revert flow: revert event appended and terminal badge removed until reconfirmed.
8. Partial evidence outage: timeline usable, unavailable evidence clearly surfaced.

---

## 9) Acceptance mapping (T644)

- **Timeline model for all lifecycle states**
  - Covered in Section 1 (comprehensive state inventory, event schema, transition rules).

- **Evidence/audit-trail panel requirements**
  - Covered in Section 3 (required sections, fields, audit linkage, behavior constraints).

- **Edge cases for rebind/retry/resolution disputes**
  - Covered in Section 4 (explicit triggers, required events, UI behavior, and recovery semantics).
