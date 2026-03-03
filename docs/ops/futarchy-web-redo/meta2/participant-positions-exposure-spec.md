# WEBREDO-M2-11 — Participant Positions & Exposure Panel Spec

Date: 2026-03-03  
Task: T649  
Parent: T597 (META-2)  
Status: Execution-ready

## Objective

Specify a participant positions/exposure panel that communicates holdings, scenario exposure, and PnL clearly while preserving privacy boundaries and freshness transparency.

---

## 1) Panel scope

Panel appears on:
- proposal detail pages with market exposure,
- market detail pages,
- portfolio summary views.

Primary jobs:
- show current positions (YES/NO/collateral/related assets),
- summarize scenario outcomes and downside risk,
- communicate unrealized/realized PnL in consistent format,
- indicate data freshness and confidence.

---

## 2) Canonical position model + aggregation rules

## 2.1 Position model (per market per participant)

Fields:
- `participantRef` (pseudonymous internal/account reference)
- `marketId`
- `yesQty`
- `noQty`
- `collateralLocked`
- `avgEntryYes`
- `avgEntryNo`
- `feesPaid`
- `realizedPnl`
- `unrealizedPnl`
- `markPriceYes`
- `markPriceNo`
- `asOf` (timestamp)

Derived:
- `grossExposure`
- `netDirectionalExposure`
- `maxLossEstimate`
- `bestCaseEstimate`

## 2.2 Aggregation levels

- market-level (single proposal/market)
- proposal-level (sum of linked markets)
- organization-level (portfolio rollup)
- global account-level

## 2.3 Aggregation rules

- normalize units before rollup (token decimals + quote currency)
- aggregate by canonical base currency
- weighted average entry computed by quantity
- realized and unrealized PnL stored separately; never merge silently
- mark-to-market uses latest trusted mark source with freshness metadata

Fail-closed aggregation guards:
- if any required position primitive is missing (`yesQty|noQty|collateralLocked|markPrice`), derived totals must be flagged incomplete and not shown as authoritative,
- if source disagreement exceeds configured threshold, mark aggregation as `degraded` and suppress confidence-sensitive labels (`final`, `settled view`) until reconciled,
- if conversion rate source is stale/unknown, show base-unit exposure only and label converted totals as estimate.

Conflict handling:
- if source disagreement exceeds threshold, mark aggregation as `degraded` and show confidence warning.

---

## 3) PnL and risk communication standards

## 3.1 Display conventions

- show both absolute and percent PnL
  - e.g., `+$123.45 (+8.2%)`
- color + icon + label for gain/loss/flat (not color-only)
- display basis note:
  - `Mark-to-market` vs `settled`

## 3.2 PnL classes

- `realizedPnl`: settled from closed/redeemed outcomes
- `unrealizedPnl`: current mark-based estimate
- `totalPnl = realized + unrealized`

## 3.3 Risk labels

- `low`, `moderate`, `high`, `critical`
- based on max loss relative to account collateral and concentration thresholds

---

## 4) Scenario/exposure summaries (required)

## 4.1 Scenario cards

At minimum show:
- `If YES wins` -> projected value and PnL delta
- `If NO wins` -> projected value and PnL delta
- optional additional scenario branches for multi-outcome markets

## 4.2 Exposure metrics

- directional bias (`net yes` / `net no` / neutral)
- concentration by market (% of portfolio risk)
- collateral-at-risk
- liquidation/insolvency proximity if applicable to product model

## 4.3 Sensitivity summaries

- impact of ±1%, ±5% mark move on unrealized PnL (where meaningful)
- confidence badge if scenario based on stale inputs

Scenario payload minimums (for deterministic rendering):
- `scenarioId`
- `assumptionsVersion`
- `markSourceVersion`
- `projectedValue`
- `projectedPnlDelta`
- `confidence` (`high|medium|low|insufficient`)
- `computedAt`

If scenario confidence is `insufficient`, CTA should switch from decision framing to caution framing (`Scenario currently unreliable; refresh data before acting`).

---

## 5) Privacy boundary requirements

## 5.1 Public vs private views

Public/default view:
- anonymized participant references only
- no full wallet addresses by default
- aggregate cohort stats allowed (count, aggregate exposure ranges)

Private owner view:
- full personal position detail for authenticated owner
- export capability controlled by permissions

Operator/audit view:
- expanded identifiers only with explicit privileged role
- all access audited

Scope boundary matrix (required):
- `public`: no wallet, no tx-level counterparties, rounded ranges only for cohort stats,
- `owner`: full self position + own transaction lineage,
- `operator`: privileged identifiers + incident/debug links; requires role check and audit log row,
- any scope downgrade/failure must default to least-privileged view (never leak from cached higher-privilege payload).

## 5.2 Data minimization rules

- do not expose raw personally identifying metadata in panel payload
- hash/pseudonymize account refs in telemetry
- redact sensitive fields in logs and screenshots where possible

---

## 6) Data freshness and confidence indications

Required freshness fields:
- `asOf`
- `dataLagMs`
- `primarySource`
- `fallbackUsed`
- `freshnessState` (`fresh|stale|degraded|unknown`)

Threshold defaults:
- fresh <= 20s for active market marks
- stale > 20s and <= 120s
- degraded > 120s or source mismatch

UI behavior:
- stale/degraded badge near PnL/exposure summary
- tooltip explains impact: “Values may be delayed and differ from on-chain state.”
- critical stale state triggers retry/fallback CTA

Freshness escalation policy:
- `fresh` -> normal rendering,
- `stale` -> warning badge + keep estimates visible,
- `degraded` -> caution banner + confidence reduced,
- `unknown` -> block “current PnL certainty” labels and show last known snapshot only.

---

## 7) Failure and recovery UX

Failure classes:
- source unavailable
- partial data (missing one side or mark)
- mismatch across sources
- permission denied for private view

Recovery behavior:
- preserve last known snapshot with timestamp
- show clear degraded message and retry option
- switch to aggregate-only fallback view when private details unavailable

No silent fallback to “healthy” when confidence is low.

---

## 8) Accessibility and formatting requirements

- keyboard accessible tables/cards
- sortable columns with accessible labels
- compact + expanded view modes for mobile/desktop
- standardized number formatting from shared formatting package

---

## 9) Telemetry hooks

Events:
- `positions.panel.rendered`
- `positions.panel.freshness_state_changed`
- `positions.scenario.expanded`
- `positions.privacy_scope_changed`
- `positions.export.requested`

KPIs:
- stale/degraded exposure rate
- scenario interaction rate
- mismatch incidence
- median data lag by surface

---

## 10) Acceptance mapping

This spec satisfies T649 acceptance by defining:

- **Position model + aggregation rules**: canonical per-position schema and deterministic rollup rules.
- **Scenario/exposure summaries**: explicit yes/no scenario outcomes, concentration and risk metrics.
- **Privacy boundary + freshness indications**: public/private/operator scope rules plus freshness/confidence signaling requirements.
