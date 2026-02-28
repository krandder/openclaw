# WEBREDO-M2-04 — Snapshot Linking + Verification Flow

Date: 2026-02-26  
Task: T642  
Parent: T597 (META-2)

## Objective

Define the end-to-end flow for linking proposals to Snapshot spaces/proposals and verifying integrity, freshness, and consistency, including stale-link handling and operator escalation for mismatches.

---

## 1) Scope and entities

Entities:
- `TownhallProposal` (local governance proposal record)
- `SnapshotLink` (link metadata and verification status)
- `SnapshotProposalRef` (`space`, `proposalId`, `url`, `createdAt`)
- `VerificationRecord` (checks, outcomes, timestamps)

Use cases:
- create new Snapshot proposal from Townhall flow
- attach existing Snapshot proposal link
- verify linked Snapshot state during lifecycle

---

## 2) Linking flow overview

Paths:

1. **Create-and-link**
   - user submits Townhall proposal
   - system creates Snapshot proposal (or receives callback reference)
   - link record created with verification pending

2. **Attach-existing-link**
   - user/operator provides Snapshot URL or `(space, proposalId)`
   - system validates and links if checks pass

3. **Re-verify link**
   - periodic or on-demand verification refreshes integrity/freshness state

---

## 3) Link validation rules

## 3.1 Structural validation

Required fields:
- `snapshotSpace` (required)
- `snapshotProposalId` (required)
- canonical `snapshotUrl` (required for UI)

Format rules:
- URL host allowlist includes official Snapshot host(s)
- proposal id shape validation (length/pattern)
- space format validation (namespace rules)

Reject if:
- malformed URL
- unsupported host
- missing space/proposal id

## 3.2 Existence validation

- linked proposal must resolve from Snapshot API/index
- response must include expected canonical proposal metadata

Reject if:
- proposal not found
- API schema invalid/unparseable

## 3.3 Integrity validation

Integrity checks compare Townhall and Snapshot fields:
- title hash match (normalized)
- body/content hash match (normalized markdown)
- author/creator compatibility rule (exact or mapped-author allowlist)
- timeline consistency (snapshot start/end vs townhall governance window tolerance)

Outcomes:
- `integrity_ok`
- `integrity_warning` (non-critical drift)
- `integrity_mismatch` (critical mismatch)

## 3.4 Staleness validation

- link freshness computed from last verified timestamp + source age
- stale thresholds:
  - warning: `> 10m`
  - critical: `> 30m` (configurable)

Stale reasons:
- `snapshot_unreachable`
- `verification_overdue`
- `head_lag_exceeded`

---

## 4) Fallback handling

When Snapshot API unavailable or stale:

1. preserve existing link but mark status `degraded`
2. keep last known good verification record
3. schedule retry with backoff
4. show UI banner: `verification temporarily unavailable`

Fallback precedence for verification reads:
1. live Snapshot API
2. cached last verified record (within max stale window)
3. operator-confirmed frozen snapshot state (manual override, audited)

No silent “valid” fallback when integrity cannot be checked.

---

## 5) Verification state model (UI and backend)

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

State transitions:
- `linked_unverified -> verifying -> verified_ok|verified_warning|verified_mismatch|verification_failed`
- freshness decay can move `verified_ok|warning -> stale_warning -> stale_critical`
- operator action can transition to `operator_override`

---

## 6) Verification UI states and behavior

## 6.1 Proposal detail card indicators

- green: `Verified`
- amber: `Verified with warnings` / `Stale`
- red: `Mismatch` / `Verification failed`
- gray: `Unlinked` / `Pending`

## 6.2 Detail panel content

Show:
- linked Snapshot URL
- last verified timestamp
- verification checks summary
- mismatch details (field-level)
- retry action availability

## 6.3 UX actions by state

- `verified_ok`: view link
- `verified_warning`: view warnings + re-verify
- `stale_warning`: retry verification
- `stale_critical`: retry + operator notify CTA
- `verified_mismatch`: lock sensitive actions + operator escalation CTA
- `verification_failed`: fallback info + retry schedule

---

## 7) Operator escalation path for mismatches

Escalation triggers:
- `verified_mismatch`
- `stale_critical` beyond escalation SLA
- repeated verification failures above threshold

Escalation workflow:
1. auto-create incident/event with proposal + snapshot refs
2. notify operator channel and assigned owner
3. freeze dependent governance actions if mismatch is critical
4. operator reviews diff and chooses action:
   - relink to correct snapshot
   - mark false-positive (operator override with reason)
   - invalidate proposal link and require re-link

Audit requirements:
- all overrides and relinks require reason + actor + timestamp
- immutable audit trail for compliance/review

---

## 8) Retry and scheduling policy

Verification retries:
- exponential backoff for transient failures
- capped retry attempts per window
- periodic baseline re-verify cadence for active proposals

Suggested defaults:
- transient retry: 30s, 60s, 120s, 300s
- periodic active proposal verify: every 5m
- archived/closed proposal verify: every 1h or on-demand

---

## 9) Security and abuse guardrails

- host/domain allowlist for snapshot links (prevent phishing injection)
- sanitize rendered external metadata fields
- prohibit arbitrary script-bearing URLs
- rate limit link verification requests to prevent abuse

---

## 10) Telemetry and observability hooks

Events:
- `snapshot.link.created`
- `snapshot.link.validation.failed`
- `snapshot.verify.started|success|warning|mismatch|failed`
- `snapshot.link.stale.warning|critical`
- `snapshot.link.operator.override`

KPIs:
- link verification success rate
- mismatch rate
- stale-critical dwell time
- mean time to operator resolution

---

## 11) Test scenarios (spec-level)

- valid link attach/create flows
- malformed/unsupported URL rejection
- not-found proposal rejection
- integrity mismatch detection for title/body/author/timing
- stale transition behavior and retry scheduling
- fallback behavior during API outage
- operator override and relink audit path

---

## 12) Acceptance mapping

This flow satisfies T642 acceptance by defining:

- **Link validation rules + fallback handling**: structural/existence/integrity/staleness checks and deterministic degraded fallback behavior.
- **Verification UI states**: explicit state model and user-visible state/action mapping.
- **Operator escalation path for mismatches**: trigger rules, incident workflow, freeze/relink/override actions, and audit requirements.
