# T646 — Active Evaluation Dashboard Spec (`townhall.futarchy.ai`)

Status: Draft for review  
Owner: Townhall surface pod  
Parent: T597 META-2

## 1) Purpose and scope

Define an operator-clear dashboard for governance proposals in active lifecycle windows, focused on:
- state segmentation (`queued`, `evaluating`, `settled`)
- fast drill-down from summary to root cause
- stale-data visibility for decision confidence
- operator-facing diagnostics required for intervention

This document specifies behavior and information architecture, not final UI visual design.

---

## 2) State segmentation model

The dashboard MUST expose three top-level segments as first-class tabs/filters:

1. **Queued**
   - proposals approved/published and waiting for evaluation start conditions
   - primary operator question: "what is blocked from starting and why?"

2. **Evaluating**
   - proposals with live evaluation windows/linked markets in progress
   - primary operator question: "is evaluation healthy and data trustworthy right now?"

3. **Settled**
   - proposals with completed evaluation and final outcome recorded
   - primary operator question: "did settlement finalize cleanly and are downstream actions complete?"

### Required per-segment counters

For each segment, show:
- total item count
- healthy count
- warning count
- critical count
- stale-data flagged count

Severity bucket source must come from canonical error taxonomy (T626).

---

## 3) Information hierarchy per segment

Each segment view MUST have:

1. **Summary strip**
   - SLA-style health snapshot
   - stale-data summary
   - unresolved action-required count

2. **Primary table/list**
   - sortable, filterable rows
   - row-level status badges
   - quick diagnostics chips

3. **Drill-down side panel or route**
   - proposal timeline
   - dependency health
   - latest events/errors
   - operator actions (if permitted)

### Required row fields

- proposalId / slug
- title
- current state (`queued`|`evaluating`|`settled`)
- state entered at
- linked market id (if present)
- stale-data status (green/yellow/red)
- diagnostics summary (last failing guard/error code)
- last updated timestamp

---

## 4) Drill-down flows

## 4.1 Queue-to-root-cause flow (`queued`)

Flow:
1. open queued segment
2. pick proposal row with warning/critical
3. drill into "Start blockers"
4. view guard evaluation list
5. view exact failed guard code + reason
6. if role permits, trigger allowed remediation action

Required blocker categories:
- missing linked market wiring
- schedule window invalid
- policy/compliance prerequisite unmet
- dependency service unhealthy

## 4.2 Live health flow (`evaluating`)

Flow:
1. open evaluating segment
2. sort by risk severity/stale indicators
3. open proposal drill-down
4. inspect live dependencies (market feed, index freshness, settlement pipeline)
5. inspect event timeline with correlation IDs
6. route to linked market detail when needed

## 4.3 Settlement verification flow (`settled`)

Flow:
1. open settled segment
2. filter by "settled with warnings" or "post-settlement action pending"
3. drill into settlement event
4. verify outcome integrity + downstream completion
5. route to FAO destination if treasury/governance follow-up exists

---

## 5) Stale-data indicators (mandatory)

Dashboard must render stale-data confidence at three levels:

1. **Global badge** (header)
   - none / partial / severe stale state
2. **Segment badge**
   - stale percentage for queued/evaluating/settled
3. **Row badge**
   - per-proposal freshness confidence

### Required freshness metrics shown

- `registry_freshness_lag_sec`
- `candles_freshness_lag_sec` (if linked market)
- `last_successful_sync_at`
- `stale_threshold_profile` (normal/degraded/critical)

### Threshold contract

- **Green**: within normal SLO
- **Yellow**: exceeds warning threshold, still usable with caution
- **Red**: exceeds critical threshold, operator action required

If red, the dashboard MUST show "Data may be stale" warning and suppress any "all healthy" aggregate claims.

---

## 6) Operator-facing diagnostics visibility

Diagnostics must be visible without opening external logs for first triage.

Required diagnostics surfaces:

1. **Dependency health panel**
   - market feed health
   - indexer health
   - settlement worker health
   - auth/session guard health (for operator actions)

2. **Guard evaluation panel**
   - transition guard list
   - pass/fail state per guard
   - rejection codes (e.g., `REJ_*`)

3. **Event timeline panel**
   - lifecycle events in order
   - actor/system source
   - correlation/request IDs
   - timestamp + outcome

4. **Error panel**
   - canonical error code
   - severity
   - retryability
   - action hint for operator

### Access control note

Diagnostics that expose sensitive internals must respect role/capability checks from shared auth model (T631). Viewer roles may see status but not privileged remediation controls.

---

## 7) Cross-surface links

Where relevant, dashboard entries must link to:

- **Markets** (`markets.futarchy.ai`)
  - active evaluation market detail
  - settlement outcome references

- **FAO** (`fao.futarchy.ai`)
  - treasury/governance impact records
  - post-settlement execution state

Links must carry stable identifiers (proposalId, marketId, correlationId) to preserve operator context.

---

## 8) Non-functional UX requirements

- Segment switch latency target: <= 400ms for cached filters
- Drill-down open target: <= 800ms p95
- Diagnostics data staleness indicator refresh: <= 60s polling window
- Every warning/critical status must include machine-readable code and human-readable explanation

---

## 9) Acceptance mapping (T646)

- **State segmentation and drill-down flows**
  - Covered in sections 2, 3, and 4 (`queued`/`evaluating`/`settled` flows)

- **Stale-data indicators**
  - Covered in section 5 (global/segment/row stale model + thresholds)

- **Operator diagnostics visibility**
  - Covered in section 6 (dependency, guard, timeline, error panels)

---

## 10) Rollout safety note

Initial rollout should default diagnostics actions to read-only for non-operator roles and gate remediation actions behind explicit capability checks to reduce accidental intervention risk.
