# WEBREDO-M2-09 — Oracle/Evaluation Status Panel Spec (TWAP + Pipeline)

Date: 2026-03-03  
Task: T647  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Specify a unified oracle/evaluation status panel that surfaces TWAP integrity, pipeline health, and dependency status clearly for users/operators, including degraded-state UX and escalation guidance.

---

## 1) Panel scope and placement

Surface:
- proposal detail pages
- market/evaluation pages where outcome depends on oracle pipeline

Panel sections:
1. `Overall status`
2. `TWAP integrity`
3. `Evaluation pipeline stages`
4. `Dependency health`
5. `Escalation and remediation hints`

Update cadence:
- live poll/stream where available
- fallback periodic refresh (e.g., every 15s)
- show “last updated” timestamp always

---

## 2) Canonical status indicators and thresholds

## 2.1 Status levels (shared semantics)

- `healthy` (green)
- `warning` (amber)
- `degraded` (orange)
- `critical` (red)
- `unknown` (gray)

Rules:
- status severity is computed from worst critical sub-signal
- color must not be only channel (icon + label + tooltip)

## 2.2 TWAP integrity indicators

Required indicators:
- `twapWindowConfigured` (e.g., 15m/30m)
- `twapWindowCoveragePct`
- `latestSampleAgeSec`
- `sampleCount`
- `priceDeviationVsSpotPct`
- `outlierRejectionRate`
- `finalizedTwapAgeSec`

Threshold defaults (configurable):

- sample age:
  - healthy: <= 2x sampling interval
  - warning: >2x and <=4x
  - degraded: >4x and <=8x
  - critical: >8x

- window coverage:
  - healthy: >= 95%
  - warning: 85–94%
  - degraded: 70–84%
  - critical: < 70%

- deviation vs spot (volatility aware baseline):
  - healthy: <= 2%
  - warning: >2% and <=5%
  - degraded: >5% and <=10%
  - critical: >10%

- outlier rejection:
  - warning if above configured baseline for N windows
  - critical if rejection indicates feed instability pattern

## 2.3 Pipeline stage indicators

Canonical stages:
1. `ingest` (oracle data ingestion)
2. `normalize` (unit/source normalization)
3. `twap_compute`
4. `evaluation_prepare`
5. `evaluation_execute`
6. `result_publish`
7. `result_verify`

Per-stage fields:
- stage status
- `lastSuccessAt`
- `lastFailureAt`
- `lagSec`
- `retryCount`
- `errorCode` (normalized)

Stage lag thresholds:
- healthy <= stageSLA
- warning > stageSLA and <=2x
- degraded >2x and <=4x
- critical >4x or repeated hard failures

Pipeline integrity guards (fail-closed):
- if `result_verify` is `degraded|critical`, finalization-affecting UI actions must show guarded state and cannot claim final certainty,
- if two or more adjacent stages are `critical`, overall status escalates to `critical` regardless of TWAP sub-status,
- if stage telemetry is missing for >2x polling window, stage status becomes `unknown` and overall cannot be `healthy`.

---

## 3) Dependency health disclosures

Dependencies to disclose:
- market data source(s) (subgraph/checkpoint/RPC)
- oracle feed provider(s)
- indexer/head sync state
- evaluation execution service
- snapshot link verifier (if tied to lifecycle decisioning)

For each dependency show:
- status level
- freshness/lag metric
- source identifier (non-sensitive)
- fallback active flag
- redundancy mode (`single|multi|degraded-redundant`)
- last incident/error code (if present)

Dependency health card must additionally include:
- `impactScope` (`twap_only|pipeline_only|full_evaluation`),
- `userImpact` plain-language sentence (e.g., “Resolution timing may drift; final verdict not yet trustworthy”),
- `nextCheckEtaSec` for operator/user expectation setting.

Dependency aggregation:
- dependency critical -> overall status at least degraded/critical depending on impact map

---

## 4) Degraded-state UX and escalation hints

## 4.1 Degraded UX requirements

When status is `degraded|critical`:
- persistent warning banner in panel
- explain impact in plain language:
  - e.g., “Evaluation may be delayed”, “TWAP confidence reduced”
- expose confidence badge:
  - `high|medium|low|insufficient`
- disable or caution downstream actions if integrity guarantees not met

## 4.2 User-facing hints

Provide contextual hints:
- `wait_for_refresh`
- `view_raw_metrics`
- `retry_verification`
- `contact_operator`

## 4.3 Operator escalation hints

For each critical condition show:
- likely root-cause category (`feed_lag`, `indexer_lag`, `pipeline_failure`, `source_divergence`)
- suggested first action (restart stage, switch fallback, verify upstream)
- direct link/ID to runbook section if available

---

## 5) Escalation path model

Escalation triggers:
- overall `critical` for > configured duration
- repeated stage failures beyond retry budget
- TWAP confidence `insufficient` during active resolution window
- dependency divergence/mismatch across redundant sources

Escalation workflow:
1. auto-create incident event with panel snapshot
2. notify operator channel/on-call
3. mark panel as `escalated` with incident ID
4. optionally freeze affected finalization actions until cleared

Panel must display:
- `Escalated at`
- `Incident ID`
- `Current owner/on-call`
- `Next retry/next check ETA`

---

## 6) Data contract for panel payload

Top-level payload:
- `overallStatus`
- `overallReasonCodes[]`
- `updatedAt`
- `twap` object (metrics + status + confidence)
- `pipelineStages[]`
- `dependencies[]`
- `escalation` object

Minimum payload envelope:
```json
{
  "version": "oracle-panel.v1",
  "requestId": "uuid",
  "overallStatus": "degraded",
  "overallReasonCodes": ["INDEXER_LAG", "TWAP_COVERAGE_LOW"],
  "updatedAt": "2026-03-03T17:25:00Z",
  "twap": { "status": "warning", "confidence": "medium" },
  "pipelineStages": [],
  "dependencies": [],
  "escalation": { "active": true, "incidentId": "INC-..." }
}
```

All numeric fields include unit annotations and must be locale-safe formatted at render edge.

---

## 7) Failure and fallback behavior

If panel data source unavailable:
- state = `unknown` with explicit reason
- show last known snapshot timestamp
- mark all actionable integrity-dependent controls as guarded

Fallback data precedence:
1. live health API
2. cached recent panel snapshot
3. minimal dependency heartbeat summary

No silent healthy fallback when source data is missing.

---

## 8) Accessibility requirements

- status chips include text labels and icons
- severity announcements in live region for transitions to degraded/critical
- table/list stage rows keyboard navigable
- tooltips have keyboard and screen-reader equivalents

---

## 9) Telemetry hooks

Events:
- `oracle_panel.rendered`
- `oracle_panel.status_changed`
- `oracle_panel.degraded_banner_shown`
- `oracle_panel.escalation_triggered`
- `oracle_panel.dependency_fallback_activated`

KPIs:
- time in healthy/degraded/critical states
- TWAP insufficient-confidence incidence
- stage failure frequency by stage
- mean time to recovery after escalation

---

## 10) Acceptance mapping

This spec satisfies T647 acceptance by defining:

- **Canonical status indicators + thresholds**: explicit TWAP and pipeline metrics with severity thresholds.
- **Degraded-state UX + escalation hints**: clear degraded/critical behavior, confidence labeling, and operator guidance.
- **Dependency health disclosures**: required dependency-level health fields and aggregation behavior.
