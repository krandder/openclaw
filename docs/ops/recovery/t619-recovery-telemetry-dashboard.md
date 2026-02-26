# T619 — Recovery telemetry + dashboard visualization

Date: 2026-02-26 UTC  
Task: T619  
Parent: T593 (Recovery)

## Objective

Expose every recovery decision so operators can answer "what recovered, why, and should I intervene?" within 30 seconds. Deliver a telemetry contract plus persisted state (cooldowns, breaker/suppression status, recent actions) and a lightweight dashboard that surfaces recovery health, recent automated actions, escalation counters, and a quick triage view grouped by recovered/escalated/blocked.

---

## 1) Telemetry schema and persisted state contract

### 1.1 Recovery telemetry events

| Event | Description | Key fields | Notes |
|---|---|---|---|
| `recovery.action.dispatched` | Auto/manual recovery action triggered | `actionId`, `detectorId`, `commandClass`, `initiator` (`automation`/`operator`), `target`, `cooldownRemainingSec`, `breakerState`, `retryBudget`, `correlationId` | emitted when runner enqueues the action; `initiator` distinguishes overrides vs automation. |
| `recovery.action.result` | Completion of the action | `actionId`, `status` (`success|failed|blocked`), `durationMs`, `nextState`, `incidentId` (if raised), `suppressionState` | includes rollback trigger flags when rollback fires. |
| `recovery.cooldown.update` | Cooldown/circuit state changes | `detectorId`, `commandClass`, `breakerState`, `cooldownExpiresAt`, `hiddenRetryGuard`, `suppressionReason` | keyed by detector+command; feeds the dashboard; includes `reroute` payload for watchers. |
| `recovery.escalation.event` | Manual intervention required | `severity`, `detectorId`, `triggerSignal`, `incidentId`, `currentState`, `operatorsNotified` | used to populate escalation counters and quick triage. |
| `recovery.suppression.update` | Automatic suppression / rollback guard toggled | `commandClass`, `status` (`active|released`), `guardResetAt`, `monitoringWindowSec`, `operatorOverrideId` | ensures hiddenRetryGuard states observable. |

All events include `timestampUtc`, `source` (`recovery-runner`/`operator-console`), `tenantId`, and `correlationId`. Event payloads are written to the enriched telemetry sink and the audit log (T636) so queries can join them with action logs.

### 1.2 Persisted recovery state

Recovery state is stored in Redis (or durable store) keyed by `detectorId + commandClass`. Each entry includes:

- `breakerState` (`CLOSED|OPEN|HALF_OPEN`) with `lastTransitionAt` and `responsibleActionId`.
- `cooldown` object: `active` (bool), `expiresAt`, `repeatCount`.
- `recentActions[]`: sliding window (last 5) of `{actionId, status, initiatedBy, durationMs, target, incidentId}` revealed to the dashboard.
- `suppressionState`: `active` (bool), `reason`, `guardResetAt`, `linkedOverrideId`.
- `escalationLock`: `level`, `since`, `incidents[]` (IDs) for quick triage.
- `lastUpdateAt` for freshness badges.

This state is exposed via `/recovery/state` API (built in T618/T619) so dashboards can hydrate with minimal extra latency. Updates occur atomically when telemetry events write (via event handler) so the dashboard always reflects the latest action without additional back-and-forth.

---

## 2) Dashboard surfaces

### 2.1 Recovery status summary

Top row of cards (simple, low-latency):

1. **Recovery Health** — aggregated view showing `healthy actions / total actions` over the last 10 minutes, plus the current `hiddenRetryGuard` ratio. Green/amber/red pill with tooltip linking to `recovery.cooldown.update` events.
2. **Cooldown status** — stacked timeline (sparkbar) per command class showing active cooldowns and breaker states (`OPEN|HALF_OPEN`). Includes toggles to drill into `paused` automation (per T637) and the ability to release manually.
3. **Escalation counters** — counters for `since 1h`: `auto recovered`, `escalations`, `blocked` (suppressed). Each card shows last incident ID + quick action to open the incident.

Cards refresh via streaming state updates (websocket/poll) so they do not re-fetch heavy data; they rely on the persisted state ship to stay efficient.

### 2.2 Recent actions feed

- Vertical feed listing the last 10 recovery actions (auto/manual), sorted by completion time. Each entry shows:
  - time, actionId, detector, commandClass badge
  - `status` indicator (`success` green, `failed` red, `blocked` amber)
  - `initiatedBy` (automation/operator) and `target` (service/daemon)
  - `cooldown` info (active/expires) and `breakerState` badges.
- Operators can filter by `initiatedBy` or `detector severity` without reloading entire dashboard; filter state is local and uses cached state to avoid hitting backend.
- Icons link to `incident` or `override` details; these open in lightweight drawers (not full page) so the dashboard remains performant.

### 2.3 Escalation & suppression timeline

- Horizontal swimlane showing `escalations` (red) vs `suppression guards` (grey). Each stripe includes the reason and links to the incident or override log.
- Paused guard states (hiddenRetryGuard) display as transverse blocks; clicking reveals when automation can resume and the required verification steps (section 4). This timeline is intentionally text-light: the row is a simple timeline with tooltips to keep latency low.

### 2.4 Quick triage view (Goal: answer "what recovered, why, should I intervene?")

Split panel with three vertical cards:

1. **Recovered automatically** — lists detectors/actions that succeeded without escalation in the last 30 minutes. Each entry shows the detector name, command class, and `why` (dynamic text from telemetry e.g., "queue stall resolved by restart"). An inline `details` button opens raw telemetry payload (JSON) for diagnosis.
2. **Escalated** — collection of escalations currently pending or resolved in the past hour. Each item surfaces severity, incident ID, escalation reason, and `should I intervene?` guidance (Y/N) based on guard state.
3. **Blocked / suppressed** — shows `hiddenRetryGuard` entries and other suppressions (cooldowns preventing repeated actions). Each block states the release time, reason, and optionally a `request override` action (which jumps to the operator override flow if allowed).

This triage view uses cards with textual cues (colored dots) for readability and minimal visual complexity. All data is loaded from the persisted state API and kept under 1s latency by caching/streaming updates.

---

## 3) Verification steps + example payloads

Operators verify telemetry/dashboard behavior via deterministic API payloads and mock screens.

### 3.1 Verification checklist

1. **Telemetry ingestion** — send `recovery.action.dispatched` event through the pipeline (example payload below). Confirm it appears within the dashboard feed and the persisted state update reflects the cooldown.
2. **Persistent state snapshot** — query `/recovery/state?detector=gateway-health&command=restart` after the event; verify fields (`breakerState`, `cooldown.active`, `recentActions`) match the action.
3. **Dashboard rendering** — refresh the dashboard and ensure the action appears in the Recent Actions feed with correct status badges; confirm the Quick Triage view categorizes it as `Recovered automatically`.
4. **Escalation path** — trigger `escalation.event` payload with severity SEV-2; ensure escalation counter increments, the timeline shows a new block, and the triage card notes `should I intervene? – yes`. Validate the panel links to the incident ID.
5. **Suppression/guard** — emit `recovery.suppression.update` with `active` true; confirm cooldown card flips to the `hiddenRetryGuard` state, and the blocked card shows the new guard with release time.

### 3.2 Example payloads

**Action dispatched**
```json
{
  "event": "recovery.action.dispatched",
  "timestampUtc": "2026-02-26T06:00:00Z",
  "actionId": "auto-retry-1234",
  "detectorId": "gateway-health",
  "commandClass": "restart",
  "initiator": "automation",
  "cooldownRemainingSec": 600,
  "breakerState": "OPEN",
  "retryBudget": 1,
  "target": "gateway.service",
  "correlationId": "journey-abc",
  "source": "recovery-runner"
}
```

**Suppression update**
```json
{
  "event": "recovery.suppression.update",
  "commandClass": "restart",
  "status": "active",
  "guardResetAt": "2026-02-26T06:15:00Z",
  "monitoringWindowSec": 600,
  "operatorOverrideId": "override-789",
  "reason": "double_open",
  "timestampUtc": "2026-02-26T06:01:05Z"
}
```

### 3.3 Screenshot references

- Mock GUI for the dashboard's top row is stored in `docs/ops/recovery/assets/recovery-dashboard-toprow.png` (see README).  
- Quick triage card layout uses `docs/ops/recovery/assets/recovery-triage-cards.png` for visual reference. Include these image references in verification reports to align the UX with reality.

---

## 4) Acceptance mapping

- **Telemetry schema + persisted state**: Section 1 enumerates events, fields, and the persisted state contract (cooldown, breaker state, recent actions, suppression info).  
- **Dashboard surfaces**: Section 2 describes the status summary, recent actions feed, escalation timeline, and triage view while keeping visuals simple and low-latency.  
- **Quick triage view**: Section 2.4 specifically answers the question by grouping recovered/escalated/blocked items with guidance on intervention.  
- **Verification + examples**: Section 3 provides checklist steps, concrete payloads, and screenshot references covering the required instrumentation.  
- **Readability and latency constraints**: cards are kept textual, streaming updates used instead of heavy refreshes, and section 2 mentions lightweight drawers + caching to avoid dashboard delay.

---

## 5) Next steps

- Implement telemetry ingestion in `scripts/recovery_guard.py` (T618/T619).  
- Wire the persisted state API to the dashboard components; ensure the `recovery.state` endpoint is throttled to avoid extra latency.  
- Validate the triage view with simulated events during the next run.  

Once live, operators should be able to answer "what recovered, why, and should I intervene" by glancing at the dashboard within 30 seconds.
