# T660 — FAO Treasury Panel Spec (Real-Time Metrics, Provenance, and Freshness)

Date: 2026-03-01 UTC  
Parent: T598 (META-3)

## Objective
Define the FAO treasury panel so operators can trust treasury numbers in real time, understand exactly where each metric came from, and react fast when sources diverge.

This spec is intentionally strict on:
- metric definitions + data-source mapping
- freshness/staleness signaling
- discrepancy escalation behavior

Primary surface:
- `fao.futarchy.ai`

Related surfaces:
- `markets.futarchy.ai` (market-linked exposure inputs)
- `townhall.futarchy.ai` (approved obligations / governance context)

---

## 1) Panel outcomes and scope

Primary users:
- treasury operator
- governance moderator/admin
- auditor (read-only)

Operator outcomes:
1. see treasury posture at a glance (value, liquidity, obligations, runway)
2. verify provenance without leaving the panel
3. detect stale data and source mismatches quickly
4. escalate discrepancies with a deterministic workflow

Out of scope:
- creating/editing treasury policy thresholds
- full incident management UI (panel links out to incident system)

---

## 2) Canonical metric definitions

Every metric card MUST render:
- `value`
- `unit`
- `sourceUpdatedAtUtc` (authoritative upstream timestamp)
- `ingestedAtUtc` (platform ingest timestamp)
- freshness state (`fresh | degraded | stale`)
- discrepancy state (`none | warning | critical`)

### 2.1 Core metric set

1) **Total Treasury Value (USD)**
- Definition: sum of all tracked treasury asset balances converted to USD.
- Formula: `Σ(balance_i * priceUsd_i)` across allowlisted treasury assets.

2) **Liquid Assets (USD)**
- Definition: assets available for immediate deployment under treasury policy.
- Formula: `Σ(balance_i * priceUsd_i)` where `liquidityClass = liquid`.

3) **Illiquid / Locked Assets (USD)**
- Definition: treasury assets currently locked/vested/restricted.
- Formula: `Σ(balance_i * priceUsd_i)` where `liquidityClass = locked`.

4) **Cash Runway (months)**
- Definition: how many months liquid assets can sustain recent burn.
- Formula: `liquidAssetsUsd / trailing30dAvgMonthlyBurnUsd`.
- Guardrail: if burn <= 0, show `∞` and reason code `TR_RUNWAY_NON_POSITIVE_BURN`.

5) **Net Flow (24h, USD)**
- Definition: net inflow to treasury during trailing 24h.
- Formula: `inflows24hUsd - outflows24hUsd`.

6) **Pending Obligations (USD)**
- Definition: approved but unsettled commitments.
- Formula: `Σ(obligationAmountUsd)` where status in `{approved, scheduled}`.

7) **Market-Linked Exposure (USD)**
- Definition: treasury-attributed notional currently exposed to market positions.
- Formula: `Σ(positionExposureUsd)` over treasury-owned market accounts.

8) **Protocol Fee Revenue (24h / 7d, USD)**
- Definition: realized protocol fee accrual.
- Formula:
  - `feeRevenue24hUsd = Σ(fees within trailing 24h)`
  - `feeRevenue7dUsd = Σ(fees within trailing 7d)`

9) **Largest Single-Asset Concentration (%)**
- Definition: percentage share of the largest treasury asset by USD value.
- Formula: `max(assetValueUsd_i) / totalTreasuryValueUsd * 100`.

10) **Treasury Health Score (0–100)**
- Definition: weighted index of liquidity strength, concentration risk, runway, and discrepancy risk.
- Initial weighting (v1):
  - Liquidity coverage: 35%
  - Runway: 25%
  - Concentration risk: 20%
  - Data confidence/discrepancy penalties: 20%
- If any mandatory input is stale/critical discrepancy, cap score at 59.

---

## 3) Data-source mapping (authoritative + fallback)

Source classes:
- `onchain-indexer` (balances, transfers, positions)
- `price-oracle` (USD pricing)
- `internal-ledger` (obligations/approvals)
- `fee-service` (protocol fee aggregates)
- `governance-state` (proposal-approved commitments)

Each metric MUST register:
- `metricKey`
- `primarySource`
- `fallbackSource`
- `updateCadenceSec`
- `hardStaleAfterSec`
- `owner`
- `dataContractRef`

### 3.1 Required per-metric mapping

- `totalTreasuryValueUsd`
  - Primary: `onchain-indexer:treasury_balances_v2` + `price-oracle:canonical_prices_v1`
  - Fallback: `onchain-indexer:balances_snapshot_v1` + `price-oracle:backup_prices_v1`
  - Cadence/stale: balances 30s/180s; prices 15s/90s

- `liquidAssetsUsd`
  - Primary: `onchain-indexer:treasury_balances_v2` + `internal-ledger:asset_policy_tags_v1`
  - Fallback: `onchain-indexer:balances_snapshot_v1` + cached policy tags (last-known-good)
  - Cadence/stale: 30s/180s

- `illiquidAssetsUsd`
  - Primary: `onchain-indexer:locked_positions_v1` + `internal-ledger:asset_policy_tags_v1`
  - Fallback: `governance-state:vesting_commitments_v1`
  - Cadence/stale: 60s/300s

- `cashRunwayMonths`
  - Primary: `liquidAssetsUsd` + `internal-ledger:burn_ledger_30d_v1`
  - Fallback: `liquidAssetsUsd` + `internal-ledger:burn_ledger_90d_smoothed_v1`
  - Cadence/stale: 60s/300s

- `netFlow24hUsd`
  - Primary: `onchain-indexer:treasury_transfers_v2` + `price-oracle:canonical_prices_v1`
  - Fallback: `internal-ledger:cash_movements_v1`
  - Cadence/stale: 30s/180s

- `pendingObligationsUsd`
  - Primary: `internal-ledger:obligations_v2`
  - Fallback: `governance-state:approved_disbursements_v1`
  - Cadence/stale: 60s/300s

- `marketLinkedExposureUsd`
  - Primary: `onchain-indexer:market_positions_v1` + `price-oracle:canonical_prices_v1`
  - Fallback: `markets-api:portfolio_exposure_v1`
  - Cadence/stale: 30s/180s

- `protocolFeeRevenue24hUsd` / `protocolFeeRevenue7dUsd`
  - Primary: `fee-service:revenue_rollups_v2`
  - Fallback: `onchain-indexer:fee_events_v1`
  - Cadence/stale: 60s/300s

- `largestAssetConcentrationPct`
  - Primary: derived from `totalTreasuryValueUsd` asset breakdown
  - Fallback: `internal-ledger:allocation_snapshot_v1`
  - Cadence/stale: 30s/180s

- `treasuryHealthScore`
  - Primary: score engine over all core metrics
  - Fallback: none (if score inputs unavailable, score marked stale)
  - Cadence/stale: 60s/300s

---

## 4) Source provenance and timestamp contract

Every rendered metric value must provide click-through provenance containing:
- source system and dataset name
- source reference (`blockNumber`, `txHash`, or upstream event id when available)
- source timestamp (`sourceObservedAtUtc`, `sourceUpdatedAtUtc`)
- ingest metadata (`ingestedAtUtc`, pipeline id/version)
- compute metadata (`computedAtUtc`, transformation hash/version)
- UI render marker (`renderedAtUtc`)
- `correlationId` linking all pipeline stages

Required API fields per metric payload:
- `sourceObservedAtUtc`
- `sourceUpdatedAtUtc`
- `ingestedAtUtc`
- `computedAtUtc`
- `renderedAtUtc`

If any required timestamp is missing, metric state becomes `degraded` with reason `TR_PROVENANCE_INCOMPLETE`.

---

## 5) Freshness and staleness signaling

### 5.1 Freshness state rules

For each source-backed component:
- `ageSec = nowUtc - sourceUpdatedAtUtc`

State thresholds:
- **Fresh (green):** `ageSec <= updateCadenceSec * 1.5`
- **Degraded (yellow):** above fresh threshold and `<= hardStaleAfterSec`
- **Stale (red):** `ageSec > hardStaleAfterSec` OR source unavailable OR timestamp missing

### 5.2 Composite metric freshness

For derived/composite metrics:
- freshness = worst state of mandatory contributors
- effective age = max age among mandatory contributors
- a composite metric can never be `fresh` if any mandatory source is `degraded`/`stale`

### 5.3 UI signaling requirements

Must be visible at:
1. panel header (overall freshness badge + stale metric count)
2. each metric card (`as of <sourceUpdatedAtUtc>`, freshness chip)
3. metric drill-down (per-source age timeline for last 60 min)

Panel-level overall freshness:
- `fresh`: all mandatory metrics fresh
- `degraded`: no stale metrics, at least one degraded
- `stale`: at least one stale mandatory metric

---

## 6) Discrepancy detection model

### 6.1 Discrepancy classes

1. **Source mismatch**
- Primary and fallback for same metric diverge beyond tolerance.

2. **Cross-metric inconsistency**
- Invariant/sanity relationship broken (examples below).

3. **Temporal inconsistency**
- Mandatory sources for one metric are too far apart in time.

4. **Source unavailable**
- Primary source fetch fails beyond retry budget.

### 6.2 Invariant checks

Minimum checks executed every evaluation interval:
- `totalTreasuryValueUsd >= liquidAssetsUsd`
- `totalTreasuryValueUsd >= illiquidAssetsUsd`
- `abs((liquid + illiquid) - total) / total <= 0.02`
- `largestAssetConcentrationPct <= 100`
- `pendingObligationsUsd <= totalTreasuryValueUsd * 1.25` (soft ceiling, warning-only)

### 6.3 Tolerance defaults

- valuation mismatch: warning `>1.0%`, critical `>3.0%`
- balance mismatch: warning `>0.5%`, critical `>2.0%`
- timestamp skew between mandatory contributors: warning `>120s`, critical `>300s`

### 6.4 Reason codes (required)

- `TR_DISCREPANCY_SOURCE_MISMATCH`
- `TR_DISCREPANCY_CROSS_METRIC`
- `TR_DISCREPANCY_TIMESTAMP_SKEW`
- `TR_DISCREPANCY_SOURCE_UNAVAILABLE`
- `TR_PROVENANCE_INCOMPLETE`

---

## 7) Escalation behavior and operator workflow

### 7.1 Warning path

When discrepancy state enters `warning`:
1. metric card turns yellow with explicit reason code
2. panel queue creates a triage task (`severity=warning`)
3. treasury operator notification is emitted
4. automation remains enabled

SLO:
- warning notification dispatch within 60s of detection

### 7.2 Critical path

When discrepancy state enters `critical`:
1. metric card turns red + “data confidence compromised” message
2. freeze automation-dependent actions tied to affected metric(s)
3. emit high-priority alert to operator/admin channels
4. auto-create or link incident record
5. require explicit manual acknowledgment to unfreeze

SLO:
- critical alert dispatch within 30s of detection

### 7.3 Recovery path

Critical/warning state clears only when:
- discrepancy remains below threshold for 3 consecutive evaluations, OR
- operator switches to approved fallback and mismatch clears

All transitions must be audit logged (no silent clear).

---

## 8) Drill-down diagnostics and actions

Per-metric drill-down must show:
- current value, freshness, discrepancy state
- primary vs fallback comparison snapshot
- raw source sample references (latest)
- timestamp chain (`sourceObservedAtUtc` → `ingestedAtUtc` → `computedAtUtc`)
- discrepancy history (last 24h)
- incident links + remediation runbook link

Role-gated actions:
- `Refresh metric`
- `Switch to fallback source` (temporary, audited)
- `Acknowledge discrepancy`
- `Escalate to incident`
- `Export evidence snapshot`

Role policy:
- operator/admin: full diagnostics + actions
- auditor: full diagnostics, read-only
- standard viewer: value + basic freshness only

---

## 9) Backend payload minimum contract

Per metric object:
- `metricKey`, `displayName`, `value`, `unit`
- `freshnessState`, `freshnessAgeSec`
- `discrepancyState`, `discrepancyReasonCode`
- `primarySource`, `fallbackSource`
- `sourceObservedAtUtc`, `sourceUpdatedAtUtc`
- `ingestedAtUtc`, `computedAtUtc`, `renderedAtUtc`
- `correlationId`, `auditRef`

Panel summary object:
- `overallFreshnessState`
- `staleMetricCount`
- `warningDiscrepancyCount`
- `criticalDiscrepancyCount`
- `lastPanelRefreshUtc`

---

## 10) Non-functional and audit requirements

Performance:
- initial panel load p95 <= 2.0s
- refresh-to-render delay <= 5s for 30s cadence metrics
- drill-down open p95 <= 800ms
- discrepancy evaluation interval <= 30s

Audit logging for every discrepancy transition and operator action:
- `eventId`
- `metricKey`
- `oldState`
- `newState`
- `reasonCode`
- `actorId` (system/user)
- `timestampUtc`
- `correlationId`
- `incidentRef` (nullable)

Retention:
- >=180 days online operational audit
- append-only immutable history for critical events

---

## 11) Acceptance mapping (T660)

- **Metric definitions and data-source mapping**
  - Sections 2 and 3 provide canonical formulas and explicit primary/fallback mappings.

- **Freshness/staleness signaling**
  - Sections 4 and 5 define timestamp contract, state thresholds, and required UI placements.

- **Discrepancy escalation behavior**
  - Sections 6 and 7 define discrepancy classes, tolerances, reason codes, and warning/critical escalation workflows.
