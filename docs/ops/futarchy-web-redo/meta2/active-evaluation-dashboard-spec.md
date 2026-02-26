# T646 — Active Evaluation Dashboard Spec

Date: 2026-02-26 UTC  
Parent: T597 (META-2)

## Objective
Define an operator-usable dashboard for proposal lifecycle states with emphasis on:
- clear segmentation for `queued`, `evaluating`, `settled`
- drill-down workflows from summary to proposal-level diagnostics
- stale-data visibility and remediation guidance

Surface: `townhall.futarchy.ai` (operator and governance roles)

---

## 1) Dashboard scope and personas

Primary personas:
1. **Governance operator** — monitors active pipeline health and timing
2. **Moderator/reviewer** — validates state transitions and anomalies
3. **Auditor (read-only)** — inspects historical lifecycle and diagnostics trails

Primary jobs-to-be-done:
- quickly answer "what needs attention now?"
- identify late/blocked proposals by state
- verify whether issues are data freshness vs lifecycle logic
- trace to root cause via diagnostics panel

---

## 2) State segmentation model

Top-level segmented control:
- `Queued`
- `Evaluating`
- `Settled`
- `All` (optional convenience)

Each segment displays:
1. **Count** (total proposals in segment)
2. **Urgency count** (overdue/blocked/stale-impacted)
3. **Freshness health** (% with fresh data)
4. **Last updated timestamp**

Segment definitions:
- **Queued**: accepted and awaiting evaluation start window
- **Evaluating**: active evaluation period in progress
- **Settled**: finalized outcomes with immutable status

Required segment KPIs:
- queued: `queue_overdue_count`, `queue_time_p95`
- evaluating: `eval_active_count`, `eval_deadline_risk_count`
- settled: `settled_last_24h`, `settlement_error_count`

---

## 3) Information architecture (page regions)

## Region A — Global header
- Environment badge (`prod/canary/staging`)
- Data freshness summary badge (`Fresh`, `Degraded`, `Stale`)
- Last refresh timestamp + manual refresh action
- Global incident indicator (if active)

## Region B — Segment summary cards
- Three state cards (`queued`, `evaluating`, `settled`)
- Card click sets active segment and filters table

## Region C — Active state table
Columns (minimum):
- proposal id
- proposal title
- organization
- current state
- state entered at
- next expected transition
- deadline/eta
- market link status
- freshness status
- diagnostics status

Sorting:
- default by urgency desc then deadline asc

## Region D — Drill-down side panel
On row click, open detailed panel with:
1. state timeline
2. linked market and FAO context
3. freshness metrics (registry lag, candles lag)
4. transition guard checks
5. last transition actor + audit id
6. actionable operator controls (role-gated)

## Region E — Diagnostics drawer (operator-facing)
- dependency health snapshot (registry/candles/rpc)
- stale detector status
- recent errors for selected proposal
- correlation IDs and incident links

---

## 4) Drill-down flows

## Flow D1 — Queued backlog triage
Entry: queued segment card -> row select
Steps:
1. view overdue queue items
2. inspect `next expected transition`
3. open diagnostics drawer
4. classify issue: schedule/permission/dependency
5. take action (role-gated) or escalate

Exit outcomes:
- proposal remains queued with reason documented
- proposal moved to evaluating
- incident/escalation created

## Flow D2 — Evaluating risk inspection
Entry: evaluating segment -> deadline risk filter
Steps:
1. list proposals near deadline
2. compare market link status + freshness
3. if stale, open data diagnostics
4. apply retry/refresh actions (where allowed)

Exit outcomes:
- risk cleared
- proposal flagged for manual intervention
- rollback/freeze recommendation for systemic issue

## Flow D3 — Settled verification
Entry: settled segment -> recent settled
Steps:
1. validate settlement consistency checks
2. inspect any settlement errors
3. open audit trail for transition actor/guard outcome

Exit outcomes:
- settlement validated
- inconsistency case opened with reference ID

---

## 5) Stale-data indicators (required)

Stale states:
- **Fresh (green)**: all freshness SLIs within threshold
- **Degraded (yellow)**: p95 lag over threshold but under hard max
- **Stale (red)**: lag exceeds hard max or missing data

Indicator placement:
1. global header badge
2. per-segment freshness metric
3. per-row freshness chip
4. drill-down diagnostics section

Required stale metrics:
- `registry_lag_seconds`
- `candles_lag_seconds`
- `last_successful_sync_at`
- `freshness_sli_window_status`

Stale thresholds (from NFR baseline):
- registry p95 <= 60s (hard max 180s)
- candles p95 <= 90s (hard max 240s)

Stale UX behavior:
- stale rows automatically pinned to top in active segment
- operator sees remediation hint by stale class:
  - dependency unavailable
  - sync lag
  - partial result

---

## 6) Operator-facing diagnostics visibility

Diagnostics must expose:
1. proposal transition checks (pass/fail + rejection codes)
2. linked dependency status at event time
3. last 5 relevant errors with canonical codes
4. correlation id for each failed operation
5. actor/session metadata for last successful transition
6. incident linkage (if existing)

Role visibility:
- operator/moderator/admin: full diagnostics
- auditor: read-only full diagnostics (mutations hidden)
- non-privileged users: diagnostics hidden

---

## 7) Alerting and attention model

In-dashboard alerts:
- queued overdue > threshold
- evaluating deadline risk
- stale-data red status
- settlement inconsistency

Alert severity mapping:
- red stale across >20% evaluating proposals => high
- queued overdue >15% of queued backlog => medium-high
- single settled inconsistency => medium (high if repeated)

Action buttons (role-gated):
- `Retry fetch`
- `Recompute status`
- `Open incident`
- `Escalate`

---

## 8) Data contract requirements for dashboard backend

Required response fields per proposal card/table row:
- `proposalId`
- `state`
- `stateEnteredAt`
- `nextExpectedTransition`
- `deadlineAt`
- `organizationId`
- `linkedMarketId` + `marketStatus`
- `freshness` object:
  - `registryLagSec`
  - `candlesLagSec`
  - `status` (`fresh|degraded|stale`)
- `diagnostics` object summary:
  - `lastErrorCode`
  - `lastErrorAt`
  - `correlationId`
- `auditRef`

---

## 9) Non-functional requirements for this dashboard

- initial dashboard load p95 <= 2.0s
- segment switch p95 <= 500ms (cached) / <= 1.2s (uncached)
- stale indicator update interval <= 60s
- diagnostics drawer load p95 <= 800ms
- no silent failure on diagnostics fetch (must show error code + retry)

---

## 10) Acceptance check for T646

- State segmentation and drill-down flows: **Yes** (sections 2 and 4)
- Stale-data indicators: **Yes** (section 5)
- Operator-facing diagnostics visibility: **Yes** (section 6)
