# WEBREDO-M2-04 — Snapshot Linking + Verification Flow

Date: 2026-03-02  
Task: T642  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define deterministic Snapshot linking and verification for Townhall proposals, with:

- strict link validation rules,
- integrity and freshness verification lifecycle,
- explicit fallback behavior when Snapshot data is stale/unavailable,
- operator escalation and audited remediation for mismatches.

This flow must avoid silent trust of unverifiable links and prevent ambiguous governance state.

---

## 1) Scope and canonical entities

## 1.1 In scope

- Create-and-link Snapshot references during proposal creation.
- Attach-existing-link flows for already-created Snapshot proposals.
- Continuous/on-demand link verification (integrity + freshness).
- Stale-link handling and user/operator UX.
- Escalation path for mismatch and repeated verification failure.

## 1.2 Canonical entities

- `TownhallProposal`
- `SnapshotLink`
  - `linkId`
  - `proposalId` (Townhall)
  - `snapshotSpace`
  - `snapshotProposalId`
  - `snapshotUrlCanonical`
  - `linkState`
- `SnapshotVerificationRecord`
  - `verificationId`
  - `checkedAt`
  - `source` (live api/cache/manual override)
  - `checks[]` (field-level results)
  - `resultState`
  - `staleReason` (nullable)
  - `traceId`

All records are append-only; corrections are modeled as new events, never destructive rewrites.

---

## 2) Linking flow

## 2.1 Create-and-link path

1. Proposal submission reaches `snapshot_link_pending`.
2. Snapshot proposal is created (or callback provides ref).
3. `SnapshotLink` is created with `linked_unverified` state.
4. Immediate verification job is enqueued.
5. State transitions to one of:
   - `verified_ok`
   - `verified_warning`
   - `verified_mismatch`
   - `verification_failed`

## 2.2 Attach-existing-link path

1. User/operator supplies Snapshot URL or `(space, proposalId)`.
2. Structural + host validation runs.
3. Existence check confirms proposal resolvable.
4. Link is persisted as `linked_unverified` only if checks pass.
5. Verification runs and state updates as above.

## 2.3 Re-verify path

Triggered by:
- scheduled refresh,
- lifecycle-critical transitions,
- manual user/operator retry,
- post-rebind safety check.

Re-verify appends new `SnapshotVerificationRecord` and updates current derived state.

---

## 3) Link validation rules (required)

## 3.1 Structural validation

Required fields:
- `snapshotSpace` (required)
- `snapshotProposalId` (required)
- `snapshotUrlCanonical` (required in UI/API responses)

Rules:
- URL must parse and match allowed Snapshot host list.
- `snapshotSpace` format must match namespace rules.
- `snapshotProposalId` format/length must match expected identifier pattern.
- Canonical URL normalization removes tracking/query noise where policy allows.

Reject codes (blocking):
- `SNAPSHOT_URL_MALFORMED`
- `SNAPSHOT_HOST_NOT_ALLOWED`
- `SNAPSHOT_SPACE_INVALID`
- `SNAPSHOT_PROPOSAL_ID_INVALID`

## 3.2 Existence validation

Must confirm linked reference is resolvable via Snapshot source.

Reject when:
- proposal does not exist,
- source returns incompatible/invalid schema,
- identity fields in payload are missing.

Reject codes:
- `SNAPSHOT_PROPOSAL_NOT_FOUND`
- `SNAPSHOT_SCHEMA_INVALID`

## 3.3 Integrity validation

Compare normalized Townhall payload against Snapshot payload:

- `titleDigest` comparison (normalized text)
- `bodyDigest` comparison (normalized markdown/plain projection)
- `authorIdentity` compatibility (exact/mapped allowlist)
- `voteWindow` consistency (within tolerance window)
- optional metadata checks (proposal type/category tags)

Outcomes:
- `integrity_ok`
- `integrity_warning` (non-critical drift)
- `integrity_mismatch` (critical mismatch)

Critical mismatches must block dependent sensitive actions until resolved/overridden.

## 3.4 Freshness / stale-link validation

Derived from `lastVerifiedAt` and source health.

Default thresholds (configurable):
- stale warning: `> 10m`
- stale critical: `> 30m`

Stale reasons:
- `verification_overdue`
- `snapshot_unreachable`
- `source_head_lag`

A stale link is never silently treated as fully verified.

---

## 4) Fallback handling (required)

When live verification cannot complete:

1. Preserve link; set state to `stale_warning|stale_critical|verification_failed`.
2. Keep last known good verification record with timestamp and source.
3. Schedule retries with bounded exponential backoff.
4. Render explicit degraded-state banner in UI.

Fallback read order:
1. live Snapshot verification
2. cached verification record (marked with age)
3. operator override record (audited, time-bounded)

Prohibited behavior:
- no implicit promotion to `verified_ok` when verification is unavailable.

---

## 5) Verification state model (backend + UI)

Canonical states:
- `unlinked`
- `link_pending`
- `linked_unverified`
- `verifying`
- `verified_ok`
- `verified_warning`
- `verified_mismatch`
- `stale_warning`
- `stale_critical`
- `verification_failed`
- `operator_override`

Required transition behaviors:
- `linked_unverified -> verifying -> verified_* | verification_failed`
- `verified_ok|verified_warning -> stale_warning -> stale_critical` (time-driven)
- `verified_mismatch -> operator_override` only via authorized operator action with reason
- any `operator_override` must expire or require periodic reaffirmation (policy-defined)

---

## 6) Verification UI states (required)

## 6.1 Status badges

- green: `Verified`
- amber: `Verified with warnings` / `Stale warning`
- red: `Mismatch` / `Stale critical` / `Verification failed`
- gray: `Unlinked` / `Pending`

Status rendering must include icon + text (not color-only).

## 6.2 Link verification panel

Must display:
- canonical Snapshot URL
- current verification state
- last verified timestamp + source
- check-by-check integrity result table
- stale reason (if any)
- available actions by role

## 6.3 User-visible actions by state

- `verified_ok`: open link
- `verified_warning`: view warnings + retry verify
- `stale_warning`: retry verify
- `stale_critical`: retry + contact/escalate CTA
- `verified_mismatch`: show diff + escalation CTA; disable sensitive dependent actions
- `verification_failed`: show fallback mode and retry schedule

---

## 7) Operator escalation path for mismatches (required)

## 7.1 Escalation triggers

- state enters `verified_mismatch`
- `stale_critical` persists beyond configured SLA
- verification fails repeatedly above threshold in rolling window

## 7.2 Escalation workflow

1. Emit incident event with proposal + snapshot references and mismatch diff.
2. Notify configured operator channel/on-call target.
3. Apply protection policy:
   - freeze dependent governance actions when mismatch is critical.
4. Operator performs one audited action:
   - `reverify_now`
   - `rebind_snapshot_reference`
   - `operator_override_false_positive`
   - `invalidate_link_and_require_relink`
5. Post-action verification is mandatory and logged.

## 7.3 Audit requirements

Every escalation/remediation action must include:
- `actorId`
- `reasonCode` + free-text rationale
- `timestamp`
- `beforeState` / `afterState`
- `incidentId` and `traceId`

No anonymous overrides allowed.

---

## 8) Retry, scheduling, and stale recovery policy

Default retry backoff (transient failure):
- 30s, 60s, 120s, 300s, 600s (cap)

Baseline verify cadence:
- active/live proposals: every 5m
- scheduled but not live: every 15m
- closed proposals: every 1h or on-demand

Stale recovery:
- successful verification immediately clears stale flags,
- mismatch results supersede stale state and trigger escalation logic.

---

## 9) Security and abuse guardrails

- strict Snapshot host allowlist
- sanitize all externally sourced text before rendering
- deny non-HTTPS links
- rate-limit attach/reverify requests per actor + proposal
- preserve canonicalized URL to prevent phishing-style visual spoofing

---

## 10) Telemetry hooks

Required events:
- `snapshot.link.created`
- `snapshot.link.validation.failed`
- `snapshot.verify.started`
- `snapshot.verify.ok|warning|mismatch|failed`
- `snapshot.link.stale.warning|critical`
- `snapshot.link.escalation.triggered`
- `snapshot.link.operator.action`

Core KPIs:
- link validation failure rate
- verification success/mismatch rates
- stale-critical dwell time
- mean time to mismatch resolution

---

## 11) Spec-level verification scenarios

1. Valid create-and-link transition reaches `verified_ok`.
2. Malformed/unsupported URL rejected with deterministic error code.
3. Not-found Snapshot proposal rejected.
4. Integrity mismatch detection across title/body/author/window checks.
5. Freshness decay transitions verified -> stale warning -> stale critical.
6. Snapshot outage triggers fallback mode without false `verified_ok`.
7. Escalation path fires on mismatch and records audit metadata.
8. Operator rebind/override requires reason and post-action re-verification.

---

## 12) Acceptance mapping (T642)

- **Link validation rules + fallback handling**
  - Sections 3 and 4 define structural/existence/integrity/freshness rules and deterministic degraded fallback behavior.

- **Verification UI states**
  - Sections 5 and 6 define canonical state machine plus required user-facing status/action mapping.

- **Operator escalation path for mismatches**
  - Section 7 defines triggers, workflow, protection actions, and auditable operator remediation.
