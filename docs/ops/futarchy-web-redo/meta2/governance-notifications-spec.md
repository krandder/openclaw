# T650 — Governance Notifications System Spec (`townhall.futarchy.ai`)

Status: Draft for review  
Owner: Townhall governance surface  
Parent: T597 META-2

## 1) Scope and goal

Define a governance notification model for:
- lifecycle state transitions
- deadline warnings and breaches
- failure/anomaly conditions

This spec standardizes:
- event taxonomy and channel policy
- dedupe/rate-limit behavior and escalation
- user preferences and opt-out boundaries

Cross-surface links referenced in notifications:
- `townhall.futarchy.ai`
- `markets.futarchy.ai`
- `fao.futarchy.ai`

---

## 2) Event taxonomy

Event code convention:
`GOV_<CATEGORY>_<EVENT>`

Categories:
- `STATE` for lifecycle transitions
- `DEADLINE` for upcoming/breached SLAs
- `FAIL` for system/data/process failures

Severity classes:
- `info` (awareness)
- `warning` (action soon)
- `critical` (immediate action)

## 2.1 State transition events

- `GOV_STATE_DRAFT_SUBMITTED` — info
- `GOV_STATE_REVIEW_CHANGES_REQUESTED` — warning
- `GOV_STATE_PUBLISHED` — info
- `GOV_STATE_QUEUED` — info
- `GOV_STATE_EVALUATING_STARTED` — warning
- `GOV_STATE_SETTLED` — info
- `GOV_STATE_FORCED_TRANSITION` — critical

## 2.2 Deadline events

- `GOV_DEADLINE_QUEUE_WINDOW_24H` — warning
- `GOV_DEADLINE_QUEUE_WINDOW_1H` — critical
- `GOV_DEADLINE_EVAL_WINDOW_24H` — warning
- `GOV_DEADLINE_EVAL_WINDOW_1H` — critical
- `GOV_DEADLINE_SETTLEMENT_DUE` — critical

## 2.3 Failure/anomaly events

- `GOV_FAIL_TRANSITION_REJECTED` — warning
- `GOV_FAIL_TRANSITION_GUARD_BREACH` — critical
- `GOV_FAIL_LINKED_MARKET_UNAVAILABLE` — warning
- `GOV_FAIL_DATA_STALE` — warning
- `GOV_FAIL_SETTLEMENT_INCONSISTENT` — critical
- `GOV_FAIL_NOTIFICATION_DELIVERY` — warning or critical (based on retry exhaustion)

---

## 3) Channel policy

Supported channels:
- in-app inbox/feed
- email
- push/webpush (if enabled)
- ops alert channel (operator/admin roles)

## 3.1 Default delivery policy by severity

- `info`:
  - users: in-app only
  - operators/admin: in-app ops feed

- `warning`:
  - users: in-app + optional email
  - operators/admin: in-app + ops digest channel

- `critical`:
  - users: in-app + email default-on + optional push
  - operators/admin: in-app + real-time ops channel + escalation route

## 3.2 Channel policy constraints

- Every actionable notification must include deep links to relevant Townhall page.
- If linked market exists, include Markets deep link.
- If treasury/governance follow-up exists, include FAO deep link.
- Critical delivery must not rely on a single provider path.

---

## 4) Dedupe policy

Dedupe key:
`{recipientId}:{eventCode}:{proposalId}:{state}:{windowBucket}`

Dedupe windows:
- info: 60 min
- warning: 15 min
- critical: 5 min

Rules:
1. Matching key inside window => suppress duplicate delivery.
2. Escalating severity (info/warning -> critical) bypasses prior suppression.
3. Forced-transition and guard-breach critical events are never suppressed when actor/reason differs.
4. Deadline events dedupe per milestone (`24H`, `1H`, `DUE`) rather than globally.

Suppression must be auditable with `suppressionReason` and `dedupeKey`.

---

## 5) Rate limits

Per-recipient ceilings:
- max 10 notifications per 10 min
- max 40 notifications per 24h

Per-channel ceilings:
- email: max 20 governance notifications/day/user
- push: max 15 governance notifications/day/user

Per-proposal ceiling:
- max 30 emitted notifications/hour across all recipients
- exception: critical forced-transition/audit events

Overflow behavior:
- info/warning overages roll into digest summaries
- critical notifications are never silently dropped
- when critical is constrained, send with explicit `rate_limit_context` note

---

## 6) Escalation rules

Escalation ladder for critical governance failures:

1. **First critical occurrence**
   - notify operator subscribers (in-app + ops channel)

2. **Repeated critical (same proposal + event >=2 in 15 min)**
   - escalate to moderator + governance-admin on-call

3. **Persistent unresolved critical (>30 min)**
   - open or attach incident reference
   - notify release manager / security admin for policy/security classes

4. **Notification delivery subsystem failure**
   - after 3 failed attempts: route fallback channel
   - after 5 failed attempts: emit `GOV_FAIL_NOTIFICATION_DELIVERY` critical and page ops

---

## 7) User preferences and opt-out

## 7.1 Preference model

User-configurable dimensions:
- category (`state`, `deadline`, `failure`)
- minimum severity threshold
- channel enablement
- quiet-hours window
- digest cadence (hourly/daily) for non-critical

## 7.2 Opt-out boundaries

- Users may opt out of `info` and most `warning` classes.
- Users may not opt out of mandatory critical safety/compliance notifications tied to privileged governance roles.
- Mandatory notifications must be labeled `mandatory=true` with policy basis.

## 7.3 Quiet-hours behavior

- quiet hours apply to info/warning only
- critical notifications bypass quiet hours
- queued quiet-hour notifications must preserve event timestamp and send reason

## 7.4 Digest behavior

- digest may aggregate info/warning messages by proposal and category
- digest must include count and latest event timestamp
- critical messages are always immediate (never digest-only)

---

## 8) Notification payload contract

Required metadata fields:
- `notificationId`
- `eventCode`
- `proposalId`
- `state`
- `severity`
- `recipientId`
- `channel`
- `dedupeKey`
- `correlationId`
- `createdAtUtc`
- `deliveryStatus`

Recommended context fields:
- `actionUrl`
- `marketUrl` (optional)
- `faoUrl` (optional)
- `mandatory` (boolean)
- `suppressionReason` (nullable)

---

## 9) Audit and observability

Track and expose:
- counts by event code and severity
- dedupe suppressions and reasons
- rate-limit suppressions and overflow actions
- delivery latency by channel
- failure retry depth and terminal failures
- unresolved critical age

Audit requirements:
- all critical emissions, suppressions, and escalations are immutable-log entries
- every suppression/escalation event stores `correlationId`
- operator/admin-targeted notifications require traceable actor/system source

---

## 10) Acceptance mapping (T650)

- **Event taxonomy and channel policy**
  - covered in sections 2 and 3

- **Dedupe/rate limits and escalation rules**
  - covered in sections 4, 5, and 6

- **User preference/opt-out considerations**
  - covered in section 7
