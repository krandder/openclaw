# T700 — Content Ops Process for Announcements + Changelog (Landing Hub)

Date: 2026-02-27 UTC  
Task: T700  
Parent: T600 (META-5)

## Objective

Define the operating process for publishing and maintaining landing-hub announcements and changelog entries on `futarchy.ai`, including ownership, approvals, cadence, rollback/edit policy, and reusable communication templates.

---

## 1) Scope and channels

In scope:
- landing announcement module (high-visibility notices)
- landing changelog feed (release/update timeline)
- links from landing entries to product surfaces (Townhall/FAO/Markets)

Out of scope:
- long-form docs authoring standards,
- social media campaign execution,
- legal policy drafting (referenced but separately governed).

---

## 2) Ownership and approval workflow

## 2.1 Roles

- **Content owner (primary)**
  - drafts announcement/changelog copy
  - ensures message clarity and audience fit

- **Product owner (domain approver)**
  - validates factual product scope and destination routing

- **Engineering/release owner (technical approver)**
  - validates shipped status, version facts, and known limitations

- **Legal/compliance reviewer (conditional)**
  - required for risk-sensitive, legal, or policy-impacting copy

- **Publisher/on-call operator**
  - executes publish/unpublish actions and verifies live state

## 2.2 Approval path by message type

1. **Routine changelog entry**
- required: Content owner + Product owner

2. **Release-impact announcement**
- required: Content owner + Product owner + Engineering/release owner

3. **Risk/incident/user-safety announcement**
- required: Content owner + Engineering/release owner + Legal/compliance (if applicable)
- escalation to incident commander if active incident

## 2.3 Workflow states

`draft -> review -> approved -> scheduled|publish_now -> live -> archived`

Rules:
- no direct publish from `draft`
- edits after `approved` require re-approval if semantic impact exists
- every publish action records actor, timestamp, and approval references

---

## 3) Publish cadence + rollback/edit policy

## 3.1 Publish cadence

Baseline cadence:
- changelog: minimum weekly summary or per material release
- announcements: event-driven only (avoid noise)

Cadence guardrails:
- do not publish >1 high-priority banner announcement in a 24h window unless incident-driven
- bundle minor updates into grouped changelog notes
- preserve chronological ordering and clear effective timestamps

## 3.2 Edit policy (post-publish)

Allowed edits without full republish (minor):
- typo fixes
- broken link correction
- formatting/accessibility improvements

Requires re-approval (major):
- scope/impact claim changes
- timeline/status changes
- risk language changes
- CTA destination changes

Edit transparency:
- changelog items must show `updated_at` when materially edited
- major edits require “Update note” line describing what changed

## 3.3 Rollback policy

Rollback triggers:
- materially incorrect release claim
- unsafe/misleading instruction
- wrong destination links or broken critical CTA
- legal/compliance objection

Rollback procedure:
1. unpublish or demote incorrect item immediately
2. publish correction notice if user impact occurred
3. log incident ticket and owner
4. issue corrected version through normal approval path

Target rollback SLA:
- critical misinformation: <= 15 minutes
- non-critical factual error: <= 4 hours

---

## 4) Announcement + changelog templates

## 4.1 Announcement template (high-visibility)

Required fields:
- `title` (<= 70 chars)
- `summary` (<= 160 chars)
- `impact_scope` (who/what is affected)
- `user_action` (what user should do now)
- `effective_time` (UTC)
- `status` (`info|warning|critical`)
- `cta_primary` (label + URL)
- `cta_secondary` (optional)
- `owner`
- `source_ticket`

Suggested structure:
1. What changed
2. Who is affected
3. What to do
4. Where to learn more

## 4.2 Changelog template (timeline entry)

Required fields:
- `release_tag` or `change_id`
- `date_time_utc`
- `components_affected`
- `change_summary`
- `user_impact`
- `known_limitations` (optional)
- `links` (docs/PR/status)
- `approvals` (role references)

Tone:
- factual, concise, non-promotional,
- avoid vague claims like “improved performance” without context.

## 4.3 Severity guidance

- `info`: routine release/update
- `warning`: degraded behavior or partial unavailability
- `critical`: active incident/safety-impacting issue

Severity must match status-page and incident taxonomy when incident exists.

---

## 5) Checklist for release communications

Before publish:
1. confirm facts against release artifact/ticket
2. confirm destination links resolve correctly
3. verify approval set for message type
4. verify time references use UTC
5. verify copy includes user-action clarity
6. verify risk/legal language where required
7. verify accessibility (readability + link text)

After publish:
1. verify item is visible in correct module and order
2. verify analytics events emitted (`announcement.view`, `announcement.click`, `changelog.view`)
3. monitor user feedback/support for confusion signals
4. log publish record with actor + timestamp + approval refs

---

## 6) Governance and audit requirements

Every item must keep immutable metadata:
- author,
- approvers,
- publish timestamp,
- edit history,
- rollback history,
- linked release/incident ticket.

Retention:
- changelog entries retained long-term unless superseded by archival policy
- announcements archived with searchable history and timestamps

Review cadence:
- monthly audit of announcement/changelog quality and SLA compliance

---

## 7) Acceptance mapping (T700)

- **Ownership and approval workflow**
  - Covered in section 2

- **Publish cadence + rollback/edit policy**
  - Covered in section 3

- **Template/checklist for release communications**
  - Covered in sections 4 and 5
