# T650 — Governance Notifications System Spec

Date: 2026-02-26 UTC  
Parent: T597 (META-2)

## Objective
Define a governance notification model for lifecycle state transitions, deadlines, and failure conditions with:
- canonical event taxonomy
- channel and escalation policy
- dedupe/rate-limit controls
- user preference and opt-out model

Primary surface:
- `townhall.futarchy.ai`

Cross-surface recipients/links:
- `markets.futarchy.ai`
- `fao.futarchy.ai`

---

## 1) Notification architecture (logical)

Event pipeline:
1. Governance domain emits canonical event
2. Notification router resolves recipients + channels
3. Dedupe/rate-limit guard evaluates dispatch eligibility
4. Message rendered by template engine (localized)
5. Delivery provider(s) send notifications
6. Delivery + engagement + failure telemetry recorded

Required message metadata:
- `notification_id`
- `event_code`
- `proposal_id`
- `state`
- `severity`
- `recipient_id`
- `channel`
- `dedupe_key`
- `correlation_id`
- `created_at_utc`
- `delivered_at_utc` (nullable)
- `delivery_status`

---

## 2) Event taxonomy and severity

Event code format:
`GOV_<STATE|DEADLINE|FAILURE>_<ACTION>`

Severity classes:
- `info` (awareness)
- `warning` (needs attention soon)
- `critical` (immediate action)

## 2.1 State transition events

- `GOV_STATE_DRAFT_SUBMITTED` (info)
- `GOV_STATE_REVIEW_CHANGES_REQUESTED` (warning)
- `GOV_STATE_PUBLISHED` (info)
- `GOV_STATE_QUEUED` (info)
- `GOV_STATE_EVALUATING_STARTED` (warning)
- `GOV_STATE_SETTLED` (info)
- `GOV_STATE_FORCED_TRANSITION` (critical)

## 2.2 Deadline events

- `GOV_DEADLINE_QUEUE_WINDOW_24H` (warning)
- `GOV_DEADLINE_QUEUE_WINDOW_1H` (critical)
- `GOV_DEADLINE_EVAL_WINDOW_24H` (warning)
- `GOV_DEADLINE_EVAL_WINDOW_1H` (critical)
- `GOV_DEADLINE_SETTLEMENT_DUE` (critical)

## 2.3 Failure and anomaly events

- `GOV_FAIL_TRANSITION_REJECTED` (warning)
- `GOV_FAIL_TRANSITION_GUARD_BREACH` (critical)
- `GOV_FAIL_LINKED_MARKET_UNAVAILABLE` (warning)
- `GOV_FAIL_DATA_STALE` (warning)
- `GOV_FAIL_SETTLEMENT_INCONSISTENT` (critical)
- `GOV_FAIL_NOTIFICATION_DELIVERY` (warning/critical by retry exhaustion)

---

## 3) Channel policy

Channels:
- In-app inbox (default for all users)
- Email
- Push/webpush (if enabled)
- Ops alert channel (operator/admin only)

## 3.1 User-facing channel defaults

- `info`: in-app only by default
- `warning`: in-app + optional email
- `critical`: in-app + email (default on) + optional push

## 3.2 Operator/admin channel defaults

- `info`: in-app ops feed
- `warning`: in-app + ops channel digest
- `critical`: in-app + ops real-time channel + escalation path

## 3.3 Cross-link policy in messages

Every notification that references actionable state must include deep links:
- proposal detail in `townhall`
- related market in `markets` when applicable
- related FAO context in `fao` when treasury impact exists

---

## 4) Dedupe rules

Deduplication key:
`{recipient_id}:{event_code}:{proposal_id}:{state}:{window_bucket}`

Default windows:
- info: 60 min
- warning: 15 min
- critical: 5 min

Rules:
1. identical key in active dedupe window => suppress duplicate delivery
2. critical events bypass info/warning suppression if severity escalates
3. forced-transition events are never suppressed across different actors/reasons

Special handling:
- deadline countdown events are deduped per milestone (24h, 1h), not globally

---

## 5) Rate limits

Per-recipient limits:
- max 10 notifications / 10 min
- max 40 notifications / 24h

Per-proposal limits:
- max 30 emitted notifications / hour across all users (excluding critical forced-transition/audit alerts)

Per-channel limits:
- email hard cap 20/day per user for governance notifications
- push hard cap 15/day per user

Overflow behavior:
- convert additional low-priority events to digest summary
- never drop critical events silently; send critical with suppression note if limits exceeded

---

## 6) Escalation rules

Escalation ladder for operator-facing failures:

1. First critical event
- send to operator role subscribers (in-app + ops channel)

2. Repeated critical (same proposal/event code >=2 within 15 min)
- escalate to moderator + governance-admin on-call

3. Persistent unresolved critical (>30 min)
- open/attach incident reference
- notify release-manager/security-admin (if policy/security class)

4. Notification system delivery failure
- after 3 failed delivery attempts: route fallback channel
- after 5 failed attempts: emit `GOV_FAIL_NOTIFICATION_DELIVERY` critical and page ops

---

## 7) User preference and opt-out model

## 7.1 Preference dimensions

Users can set preferences by:
- event category (state, deadline, failure)
- severity threshold
- channel
- quiet hours

## 7.2 Opt-out rules

- Users may opt out of `info` and most `warning` messages.
- Users cannot fully opt out of critical account-/role-impacting governance safety notifications if they hold privileged roles.
- Required/system critical notices must be clearly labeled `mandatory`.

## 7.3 Quiet hours

- quiet hours apply to info/warning only
- critical notifications bypass quiet hours

## 7.4 Digest mode

- optional digest for info/warning categories (hourly or daily)
- critical never delayed to digest-only mode

---

## 8) Message copy and localization constraints

- Notification templates must use localization keys, not hardcoded strings.
- Required template tokens:
  - `{proposalTitle}`
  - `{state}`
  - `{deadlineAt}`
  - `{actionUrl}`
  - `{marketUrl}` (optional)
  - `{faoUrl}` (optional)
- Copy style:
  - action-first
  - no raw technical error text
  - include clear next step for warning/critical

Localization requirements:
1. no runtime string concatenation that breaks grammar
2. language fallback to default locale if missing key
3. channel templates share same semantic keys for consistency

---

## 9) Delivery state machine

Notification delivery states:
- `queued`
- `sent`
- `delivered`
- `failed_retryable`
- `failed_terminal`
- `suppressed_dedupe`
- `suppressed_rate_limit`

Retry policy:
- retryable failures: exponential backoff (1m, 5m, 15m)
- terminal after max retries reached
- on terminal for critical: immediate escalation event emitted

---

## 10) Audit and observability

Track and expose:
- sent/delivered/failure counts by event code
- dedupe suppression counts
- rate-limit suppression counts
- mean delivery latency by channel
- engagement metrics (open/click) for non-critical categories
- unresolved critical notification age

Audit requirements:
- all critical notification emissions and suppressions logged with reason
- immutable log for operator/admin-targeted notifications

---

## 11) Compliance and privacy considerations

- Respect user communication preferences and jurisdictional communication constraints.
- Do not include sensitive private payloads in push preview text.
- Role-based notifications should avoid exposing restricted data to unauthorized recipients.

---

## 12) Acceptance check for T650

- Event taxonomy and channel policy: **Yes** (sections 2 and 3)
- Dedupe/rate limits and escalation rules: **Yes** (sections 4, 5, 6)
- User preference/opt-out considerations: **Yes** (section 7)
