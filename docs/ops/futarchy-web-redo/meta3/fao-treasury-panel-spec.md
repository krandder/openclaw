# T660 — FAO Treasury Panel Spec (Real-Time Metrics + Source Timestamps)

Date: 2026-02-26 UTC  
Parent: T598 (META-3)

## Objective
Define a treasury panel for FAO operators that exposes near-real-time treasury posture with explicit metric definitions, source provenance, freshness/staleness signaling, and discrepancy escalation behavior.

Primary surface:
- `fao.futarchy.ai`

Related surfaces:
- `markets.futarchy.ai` (market-linked balances/positions)
- `townhall.futarchy.ai` (proposal-linked treasury impacts)

---

## 1) Panel scope and operator outcomes

Primary users:
- treasury operator
- governance moderator/admin
- auditor (read-only)

Primary outcomes:
1. see current treasury status in one view
2. understand where each value came from and when it was last updated
3. identify stale/contradictory metrics quickly
4. trigger escalation when discrepancies exceed policy thresholds

---

## 2) Metric catalog and canonical definitions

All metrics must render with:
- value
- unit
- source system
- source timestamp (`sourceUpdatedAtUtc`)
- panel ingest timestamp (`ingestedAtUtc`)
- freshness state (`fresh | degraded | stale`)

## 2.1 Core metrics

1. **Total Treasury Value (USD)**
- Definition: sum of all tracked treasury assets converted to USD using canonical pricing feed.
- Formula: `sum(assetBalance_i * priceUsd_i)`

2. **Liquid Assets (USD)**
- Definition: assets available for immediate deployment under policy (e.g., stablecoins/cash-equivalent holdings).

3. **Illiquid/Locked Assets (USD)**
- Definition: value of locked/vesting/contract-restricted assets.

4. **Cash Runway (months)**
- Definition: `liquid_assets_usd / trailing_30d_average_burn_usd_per_month`

5. **Net Flow (24h)**
- Definition: inflows minus outflows over trailing 24h.

6. **Pending Obligations (USD)**
- Definition: approved but not settled commitments.

7. **Market-Linked Exposure (USD)**
- Definition: treasury-attributed value currently exposed to prediction-market positions.

8. **Protocol Fee Revenue (24h/7d)**
- Definition: fee accrual totals over windows.

9. **Largest Single-Asset Concentration (%)**
- Definition: max asset weight in treasury allocation.

10. **Treasury Health Score (0–100)**
- Definition: weighted composite from liquidity, concentration, runway, and discrepancy risk.

---

## 3) Data-source mapping

Each metric must map to authoritative source(s) and fallback source.

## 3.1 Source classes

- `onchain-indexer` (balances/transfers/positions)
- `price-oracle` (USD valuation)
- `internal-ledger` (obligations, approvals)
- `fee-service` (protocol revenue)
- `governance-state` (proposal/commitment linkage)

## 3.2 Required mapping table

For each metric, record:
- `metricKey`
- `primarySource`
- `fallbackSource`
- `updateCadenceSec`
- `hardStaleAfterSec`
- `owner`
- `dataContractRef`

Minimum default cadences:
- balances/indexer: 30s target, stale at 180s
- prices: 15s target, stale at 90s
- ledger obligations: 60s target, stale at 300s
- fee metrics: 60s target, stale at 300s

---

## 4) Freshness and staleness signaling

## 4.1 Freshness states

- **Fresh (green)**: age <= target cadence * 1.5
- **Degraded (yellow)**: age > fresh threshold and <= hard stale threshold
- **Stale (red)**: age > hard stale threshold or source unavailable

## 4.2 UI placements

Freshness must be visible at:
1. global panel level (overall health badge)
2. metric-card level (inline freshness chip)
3. drill-down provenance panel (per-source age + last success)

Each metric card must show:
- `as of <source timestamp>`
- freshness chip
- hover/expand for source details

## 4.3 Mixed-source freshness

For composite metrics (e.g., Total Treasury Value):
- derive freshness from oldest contributing mandatory source
- show contributing-source breakdown
- if one mandatory source stale, composite cannot be green

---

## 5) Provenance and timestamp requirements

Every displayed value must support click-through provenance including:
- primary source name and endpoint/class
- source event/block/time reference
- ingest pipeline ID/version
- transformation version/hash (if derived)
- last successful fetch timestamp
- correlation ID for last pipeline run

Timestamp fields required in API payload:
- `sourceObservedAtUtc`
- `sourceUpdatedAtUtc`
- `ingestedAtUtc`
- `computedAtUtc`
- `renderedAtUtc`

---

## 6) Discrepancy detection and escalation behavior

## 6.1 Discrepancy classes

1. **Source mismatch**
- same metric from primary vs fallback diverges above tolerance

2. **Cross-metric inconsistency**
- dependent metrics fail sanity relation (e.g., total < liquid)

3. **Temporal inconsistency**
- metric derived from materially misaligned source timestamps

## 6.2 Tolerance defaults

- USD valuation mismatch: >1.0% warning, >3.0% critical
- balance delta mismatch: >0.5% warning, >2.0% critical
- timestamp skew between mandatory sources: >120s warning, >300s critical

## 6.3 Escalation policy

On warning discrepancy:
1. flag metric card yellow with reason code
2. create operator task in panel queue
3. emit warning notification to treasury operators

On critical discrepancy:
1. flag metric card red and freeze automation-dependent actions
2. emit high-priority operator/admin alert
3. open/attach incident reference automatically
4. require manual acknowledgment before unfreezing

Mandatory discrepancy reason codes:
- `TR_DISCREPANCY_SOURCE_MISMATCH`
- `TR_DISCREPANCY_CROSS_METRIC`
- `TR_DISCREPANCY_TIMESTAMP_SKEW`
- `TR_DISCREPANCY_SOURCE_UNAVAILABLE`

---

## 7) Operator drill-down diagnostics

Per-metric drill-down must include:
- current value + confidence state
- raw source snapshots (latest)
- comparison primary vs fallback values
- freshness timeline (last 60 minutes)
- recent discrepancy history
- incident links and remediation playbook link

Role visibility:
- operator/admin: full diagnostics + acknowledge/escalate controls
- auditor: full read-only diagnostics
- non-privileged user: aggregated values only (no deep diagnostics)

---

## 8) Alerting and action model

Actions available (role-gated):
- `Refresh metric`
- `Switch to fallback source` (temporary)
- `Acknowledge discrepancy`
- `Escalate to incident`
- `Export evidence snapshot`

No action may silently clear discrepancy status without audit event.

---

## 9) Backend data contract (minimum)

Per metric payload object:
- `metricKey`
- `displayName`
- `value`
- `unit`
- `freshnessState`
- `freshnessAgeSec`
- `primarySource`
- `fallbackSource`
- `sourceUpdatedAtUtc`
- `ingestedAtUtc`
- `computedAtUtc`
- `discrepancyState` (`none|warning|critical`)
- `discrepancyReasonCode` (nullable)
- `correlationId`
- `auditRef`

Panel summary payload:
- `overallFreshnessState`
- `staleMetricCount`
- `warningDiscrepancyCount`
- `criticalDiscrepancyCount`
- `lastPanelRefreshUtc`

---

## 10) Non-functional requirements

- panel initial load p95 <= 2.0s
- metric refresh render delay <= 5s from ingest for hot metrics
- provenance drill-down open p95 <= 800ms
- discrepancy detection evaluation interval <= 30s
- no silent failures; must display reason code + retry context

---

## 11) Auditability requirements

For every discrepancy state change and operator action, log:
- `eventId`
- `metricKey`
- `oldState`
- `newState`
- `reasonCode`
- `actorId` (system/user)
- `timestampUtc`
- `correlationId`
- `incidentRef` (if present)

Retention:
- 180 days online minimum for operational audit
- immutable append-only event history for critical discrepancies

---

## 12) Acceptance mapping (T660)

- **Metric definitions and data-source mapping**
  - Covered in sections 2 and 3

- **Freshness/staleness signaling**
  - Covered in sections 4 and 5

- **Discrepancy escalation behavior**
  - Covered in section 6
