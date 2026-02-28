# WEBREDO-M2-02 — Proposal Creation Wizard Spec (Validation + Preview)

Date: 2026-02-26  
Task: T640  
Parent: T597 (META-2)

## Objective

Specify a Townhall proposal creation wizard that is safe-by-default, validates inputs early, supports reliable draft autosave, and provides a high-fidelity preview before submission.

---

## 1) Wizard structure

Steps:

1. **Basics**
   - proposal title
   - short summary
   - proposal type/category
2. **Governance parameters**
   - organization/context selection
   - voting window (start/end)
   - quorum/threshold settings (where applicable)
3. **Body + metadata**
   - full proposal description (markdown/rich text)
   - links/references
   - optional attachments
4. **Economic/market linkage** (if proposal creates/links market)
   - market question fields
   - resolution criteria text
   - chain/contract context
5. **Review + Preview**
   - read-only rendered preview
   - validation summary
   - submission confirmation

Navigation:
- next/previous with step-level validation
- save draft always available
- leave guard when unsaved local edits exist

---

## 2) Field-level validation and guardrails

## 2.1 Basics

- `title`
  - required
  - 8–140 chars
  - no all-whitespace / no repeated punctuation spam
- `summary`
  - required
  - 20–300 chars
- `proposalType`
  - required enum

## 2.2 Governance parameters

- `organizationId`
  - required and permission-checked for current account
- `startAt`, `endAt`
  - required timestamps
  - `startAt >= now + minLeadTime`
  - `endAt >= startAt + minDuration`
  - max duration guardrail to prevent accidental long-open votes
- `quorum`, `threshold`
  - numeric ranges validated against org policy

## 2.3 Body + metadata

- `description`
  - required
  - min 200 chars (configurable)
- links
  - URL validation + allowed protocol (`https`)
  - duplicate link dedupe warning
- attachments
  - file type and size allowlist

## 2.4 Economic/market linkage

- market question fields required when proposal type requires market
- resolution criteria required and min-length validated
- chain/network must be supported set

## 2.5 Cross-field guardrails

- proposal type -> required sections matrix
- vote window cannot overlap prohibited governance windows if policy configured
- preview submission blocked if any error-level validation remains

Validation severity classes:
- `error`: blocks step progression/submission
- `warning`: allows progression with explicit acknowledgment
- `info`: guidance only

---

## 3) Draft autosave model

Save targets:
- local persistent cache (immediate)
- optional server-side draft endpoint (best effort)

Autosave triggers:
- debounced field changes (e.g., 800ms)
- step transitions
- window blur / before unload

Draft states:
- `clean`
- `dirty`
- `saving_local`
- `saving_remote`
- `saved`
- `save_error_local`
- `save_error_remote`
- `conflict`

Conflict behavior:
- versioned draft revisions (`draftVersion`)
- detect server version mismatch
- offer merge/reload/duplicate draft options

Recovery behavior:
- on wizard open, prompt restore if unsent draft exists
- show last saved timestamp and source (local/remote)

---

## 4) Preview states and requirements

Preview must render final submission shape including:
- title/summary/body formatting
- governance window/timings in human and UTC formats
- market/resolution fields (if applicable)
- references/attachments list

Preview states:
- `preview_ready`
- `preview_degraded` (non-blocking rendering issue; text fallback)
- `preview_blocked` (missing required fields)

Submission precondition:
- preview must be `preview_ready`
- validation summary must have zero errors
- user must confirm final checklist

---

## 5) Submission flow

1. run full validation pass
2. lock draft snapshot and compute `idempotencyKey`
3. submit create-proposal request/tx
4. track submission state (`submitting`, `submitted`, `confirmed`, `failed`)
5. mark draft as `submitted` and archive

Idempotency guard:
- repeated submit clicks reuse active submission context until terminal result

---

## 6) Failure and recovery UX (invalid/partial submissions)

## 6.1 Failure classes

- validation failure (client)
- permission/authorization failure
- network/API timeout
- chain mismatch / wallet rejection
- onchain revert / proposal create failure
- partial submission (request accepted but confirmation pending)

## 6.2 UX requirements

- always preserve draft on any failure
- show clear error classification and next action
- recover actions by class:
  - `fix_field`
  - `switch_chain`
  - `reconnect_wallet`
  - `retry_submit`
  - `resume_pending_submission`

## 6.3 Partial submission handling

If submission accepted but final confirmation unknown:
- show `pending_confirmation` state with reference id/hash
- poll status + allow user to leave safely
- wizard resume path restores pending state and avoids duplicate create calls

---

## 7) Accessibility and usability requirements

- full keyboard navigation across wizard steps
- field errors linked via `aria-describedby`
- step progress indicator accessible to screen readers
- autosave status announced in polite live region
- preview content uses semantic headings and landmarks

---

## 8) Telemetry hooks

Key events:
- `proposal.wizard.opened`
- `proposal.wizard.step_validated`
- `proposal.wizard.autosave.success|failure`
- `proposal.wizard.preview.ready|blocked`
- `proposal.wizard.submit.started|success|failure|pending`

Funnel KPIs:
- step drop-off rate
- autosave failure rate
- validation error density by field
- submit success rate and time-to-confirm

---

## 9) Test scenarios (spec-level)

- field validation boundaries and cross-field rules
- autosave local/remote success and failure fallback
- draft restore and conflict resolution
- preview readiness gating
- partial submission resume and idempotent retry
- permission and chain mismatch recovery flows

---

## 10) Acceptance mapping

This spec satisfies T640 acceptance by defining:

- **Field-level validations + guardrails**: explicit per-section constraints and cross-field policy checks.
- **Draft autosave + preview states**: autosave triggers/state machine, restore/conflict behavior, preview readiness states.
- **Failure/recovery UX for invalid/partial submissions**: failure taxonomy, recovery actions, pending/partial submission handling with resume and idempotency protections.
