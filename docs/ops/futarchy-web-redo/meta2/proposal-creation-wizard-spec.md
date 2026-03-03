# WEBREDO-M2-02 — Proposal Creation Wizard Spec (Validation + Preview)

Date: 2026-03-03  
Task: T640  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Define the Townhall proposal creation wizard so proposal authors can safely create high-quality proposals with:

- strict field and cross-field validation,
- resilient draft autosave and restore,
- high-fidelity preview with submission gating,
- explicit failure and recovery UX for invalid/partial submissions.

This spec covers product behavior, client/server contract expectations, and operator-safe guardrails.

---

## 1) Wizard information architecture

## 1.1 Steps

1. **Basics**
   - title
   - summary
   - proposal category/type
   - tags (optional)
2. **Governance settings**
   - organization/context
   - voting schedule (`startAt`, `endAt`)
   - policy-linked settings (`quorum`, `threshold`, optional veto/supermajority modes)
3. **Body and references**
   - full body (markdown or rich text serialized to markdown)
   - references/links
   - attachments (optional)
4. **Market linkage** (conditional)
   - required only for proposal types requiring a linked market
   - market question, resolution criteria, network/context fields
5. **Review + preview + submit**
   - read-only canonical payload preview
   - validation summary
   - final acknowledgment + submit

## 1.2 Navigation rules

- `Next` requires current step to have zero blocking errors.
- `Back` is always available.
- `Save draft` is always available.
- Stepper allows direct jump only to completed/unlocked steps.
- Leaving wizard with unsaved local edits triggers unsaved-change guard.

## 1.3 Canonical wizard state

- `editing`
- `validating`
- `preview_ready | preview_blocked | preview_degraded`
- `submitting`
- `submitted_pending_confirmation`
- `submitted_confirmed`
- `submit_failed`

---

## 2) Validation and guardrails

Validation runs at three levels:

1. **inline field-level** (on blur / debounced input)
2. **step-level** (on Next)
3. **full-form validation** (on Submit)

Severity model:
- `error` = blocks progression/submit
- `warning` = allows progression with explicit user acknowledgment when configured
- `info` = guidance only

## 2.1 Field-level constraints

### Basics

- `title`
  - required
  - 8–140 chars
  - trimmed string must contain at least one alphanumeric character
  - reject repeated punctuation spam patterns (`!!!`, `???`, etc. over configured limit)
- `summary`
  - required
  - 20–300 chars
- `proposalType`
  - required enum
  - determines conditional required fields downstream
- `tags` (optional)
  - max 10 entries
  - each tag 2–24 chars, normalized lowercase

### Governance settings

- `organizationId`
  - required
  - author must have create-proposal permission for selected org/context
- `startAt`
  - required
  - must be `>= now + minLeadTime` (org policy)
- `endAt`
  - required
  - must be `>= startAt + minVotingDuration`
  - must be `<= startAt + maxVotingDuration`
- `quorum`, `threshold`
  - required or optional depending on policy/profile
  - numeric range checks (e.g., 0–100%)
  - threshold precision bounded by policy (e.g., 2 decimal places)

### Body and references

- `description`
  - required
  - minimum 200 chars (configurable per proposal type)
  - sanitized content: no unsafe HTML/script payloads
- `references[]`
  - each URL must be valid absolute HTTPS URL
  - duplicate URL detection emits warning
  - optional host allow/deny list checks per org policy
- `attachments[]` (optional)
  - type allowlist (e.g., pdf/png/jpeg/md)
  - size limits per file and total
  - blocked content types produce explicit error reason

### Market linkage (conditional)

Required when `proposalType.requiresMarketLinkage=true`:

- `marketQuestion` required; 15–200 chars
- `resolutionCriteria` required; minimum 120 chars
- `networkId` required; must be in supported network set
- `marketReference` optional prebind, but if provided must pass format + network consistency checks

## 2.2 Cross-field guardrails

- Type-to-section matrix enforcement (conditional required fields).
- Governance schedule conflict checks (if org has blackout windows).
- Proposal window cannot end in the past at submission time.
- Network consistency checks across market fields + wallet/selected chain context.
- Submission blocked if unresolved error-level validations exist.

## 2.3 Validation message contract (UI)

Each surfaced issue includes:
- `code` (stable machine code)
- `fieldPath`
- `severity`
- `message`
- `suggestedAction` (optional)

Example codes:
- `TITLE_TOO_SHORT`
- `VOTING_WINDOW_INVALID`
- `UNSUPPORTED_NETWORK`
- `DESCRIPTION_TOO_SHORT`
- `REFERENCE_PROTOCOL_NOT_ALLOWED`

## 2.4 Client/server parity and fail-closed rules

- Server-side validation is authoritative; client checks are advisory acceleration.
- Any server `error` response not representable by a known client code maps to `VALIDATION_UNKNOWN_SERVER_RULE` and blocks submit until resolved.
- If policy/ruleset version changes while wizard is open, user must revalidate before submit.
- Wizard must never silently coerce governance-critical fields (`startAt`, `endAt`, `quorum`, `threshold`, market linkage fields).
- If preview rendering fails catastrophically (cannot render canonical payload), submit is blocked (`preview_blocked`) even if field validations pass.

---

## 3) Draft autosave and restore model

## 3.1 Persistence strategy

Dual-layer draft persistence:

1. **Local draft store** (required): immediate and resilient
2. **Remote draft endpoint** (best effort): sync for cross-device/session continuity

Both stores use a stable `draftId` and monotonically increasing `draftVersion`.

## 3.2 Autosave triggers

- debounced content edit (target 800ms)
- step transition
- explicit Save Draft action
- window blur / app background event
- beforeunload (best effort local flush)

## 3.3 Autosave states

- `clean`
- `dirty`
- `saving_local`
- `saving_remote`
- `saved_local_only`
- `saved_local_and_remote`
- `save_error_local`
- `save_error_remote`
- `conflict_detected`

UX requirements:
- display last saved timestamp + storage source
- show non-blocking banner when remote save fails but local succeeds
- never drop user edits on remote failure

## 3.4 Conflict and recovery behavior

Conflict detection on remote write:
- if incoming `draftVersion` is stale vs server current, set `conflict_detected`

Conflict resolution actions:
- `reload_server`
- `keep_local_and_overwrite` (with explicit confirmation)
- `duplicate_as_new_draft`

On wizard open:
- if recoverable local or remote draft exists, prompt restore with metadata:
  - last updated time
  - source (local/remote)
  - proposal type/title snapshot

## 3.5 Draft payload contract (minimum)

```json
{
  "draftId": "uuid",
  "draftVersion": 12,
  "schemaVersion": "proposal-wizard.v1",
  "policyVersion": "org-policy-2026-03-01",
  "step": "governance",
  "updatedAt": "2026-03-03T16:20:00Z",
  "values": { "...": "wizard fields" },
  "validationSnapshot": {
    "errors": ["VOTING_WINDOW_INVALID"],
    "warnings": []
  }
}
```

Rules:
- `schemaVersion` mismatch triggers safe migration or `duplicate_as_new_draft` fallback.
- `policyVersion` mismatch forces revalidation before preview/submit.
- Local storage must be encrypted-at-rest where platform support exists.

---

## 4) Preview requirements and submission gating

## 4.1 Preview payload

Preview must render canonical submission payload exactly as backend receives it:
- title, summary, description
- governance schedule (local timezone + UTC)
- policy-relevant fields (quorum/threshold)
- market linkage block when applicable
- references and attachments list

## 4.2 Preview states

- `preview_ready`: full render, no blocking errors
- `preview_degraded`: partial render fallback (e.g., rich renderer unavailable), still shows canonical plain-text sections
- `preview_blocked`: missing required fields or validation errors

## 4.3 Gating rules

`Submit` enabled only if:
- full-form validation has zero `error` items
- preview is `preview_ready` or `preview_degraded` with no data-loss indicators
- user completes final checklist acknowledgment (policy/legal text if configured)

---

## 5) Submission lifecycle and idempotency

## 5.1 Submit flow

1. run full validation pass
2. freeze draft snapshot (`snapshotHash`)
3. generate `idempotencyKey`
4. call create-proposal API / submission transaction pipeline
5. transition to:
   - `submitted_pending_confirmation` (async confirmation path), or
   - `submitted_confirmed`, or
   - `submit_failed`

## 5.2 Idempotency requirements

- repeated submit attempts for same frozen snapshot must reuse same `idempotencyKey`
- duplicate clicks must not create duplicate proposals
- if prior submission is pending, UI must offer `resume_pending_submission` instead of re-creating request

---

## 6) Failure and recovery UX (invalid + partial submissions)

## 6.1 Failure taxonomy

- `validation_error` (client/server validation mismatch)
- `authorization_error` (permission changed or missing)
- `network_timeout`
- `wallet_or_chain_mismatch`
- `submission_reverted` (backend/onchain failure)
- `partial_submission_pending` (request accepted; final confirmation not yet known)

## 6.2 UX response requirements

For every failure class:
- preserve draft and cursor context
- show explicit reason + next best action
- include trace/reference id when available
- provide deterministic recovery actions

Required recovery actions by class:
- validation: `fix_fields`
- auth: `switch_account_or_request_access`
- network: `retry_submit`
- wallet/chain: `switch_chain`, `reconnect_wallet`
- revert/failure: `retry_submit_with_same_idempotency_context` or `edit_and_resubmit`
- partial: `resume_pending_submission`

## 6.3 Required UX copy semantics (deterministic)

For each failure state, UI copy must include:
- what failed,
- whether data is safe,
- exactly one primary next action,
- optional secondary action to exit safely.

Examples:
- `validation_error`: “Some required fields need updates before submission. Your draft is saved.”
- `network_timeout`: “Submission did not complete due to network timeout. Your draft is safe; retry with the same request context.”
- `partial_submission_pending`: “Submission received and is awaiting confirmation. Do not resubmit; use Resume pending submission.”

## 6.4 Partial submission pattern

When backend acknowledges but final status unknown:
- enter `submitted_pending_confirmation`
- show pending banner with reference id/hash
- poll status with backoff
- allow safe leave/return
- on return, wizard resumes pending state and blocks duplicate create calls

---

## 7) Accessibility and usability requirements

- full keyboard support (stepper, form, preview, submit)
- all field errors connected via `aria-describedby`
- stepper progress announced to screen readers
- autosave state updates in polite live region
- preview uses semantic headings/landmarks and readable focus order

---

## 8) Telemetry and observability

Required events:
- `proposal.wizard.opened`
- `proposal.wizard.step_next_attempted`
- `proposal.wizard.validation_failed`
- `proposal.wizard.autosave.local.success|failure`
- `proposal.wizard.autosave.remote.success|failure`
- `proposal.wizard.preview.ready|blocked|degraded`
- `proposal.wizard.submit.started|pending|success|failure`
- `proposal.wizard.restore_prompt.shown|accepted|dismissed`

Core KPIs:
- step drop-off rate
- validation error density by field code
- autosave failure rate (local vs remote)
- pending-confirmation duration percentiles
- final submit success rate

---

## 9) Spec-level verification scenarios

1. Field boundary validation for each required field.
2. Cross-field schedule/type validation and guardrail enforcement.
3. Autosave local success + remote failure fallback without data loss.
4. Draft restore prompt and conflict resolution flow correctness.
5. Preview gating (`ready/degraded/blocked`) behavior.
6. Invalid submit shows deterministic remediation paths.
7. Partial submission resume avoids duplicate proposal creation.
8. Idempotency behavior across repeated submit actions.

---

## 10) Acceptance mapping (T640)

- **Field-level validations and guardrails**
  - Covered in Sections 2.1–2.3 (field constraints, cross-field rules, severity/message contract).

- **Draft autosave and preview states**
  - Covered in Sections 3 and 4 (autosave triggers/states/conflicts, preview states, submit gating).

- **Failure/recovery UX for invalid/partial submissions**
  - Covered in Section 6 (failure taxonomy, required UX responses, pending/partial recovery flow).
