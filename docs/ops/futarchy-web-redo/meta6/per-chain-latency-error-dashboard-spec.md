# T711 — Per-Chain Latency/Error Dashboard Spec

Date: 2026-02-28 UTC  
Task: T711  
Parent: T601 (META-6)

## Objective

Define per-chain observability dashboard requirements for data-plane latency and error behavior, with controlled metric cardinality, actionable alert/burn-rate signals, and operator-first drill-down paths.

---

## 1) Scope and dashboard goals

In scope:
- per-chain data-plane request/response telemetry,
- latency and error monitoring for chain-facing dependencies,
- alerting/burn-rate overlays,
- operator triage workflows from overview to root-cause slices.

Primary goals:
1. identify degraded chain-specific behavior within minutes,
2. prevent alert fatigue via bounded metric cardinality,
3. enable deterministic triage from high-level SLO breach to failing component.

---

## 2) Core metrics and cardinality limits

## 2.1 Core metric set

Required per-chain metrics:

1. **Request volume**
- `requests_total` by chain
- segmented by operation class (`read`, `write-prep`, `broadcast`)

2. **Latency**
- `latency_ms` distribution (p50/p90/p95/p99)
- report by chain + operation class

3. **Error rates**
- `error_rate` overall
- split by error class (`timeout`, `5xx`, `rate_limit`, `validation`, `upstream_inconsistent`)

4. **Freshness and lag**
- data freshness lag (`source_to_served_ms`)
- chain head/finality lag for chain-critical views

5. **Availability and saturation signals**
- success ratio per chain
- retry attempt rate
- circuit-breaker/open-state counts

6. **User-impact proxy metrics**
- stale-data warning rate by chain
- blocked action count due to chain degradation

## 2.2 Mandatory dimensions

Allowed high-value dimensions:
- `chain_id`
- `network` (mainnet/testnet where applicable)
- `operation_class`
- `provider_tier` (`P0`, `P1`, `P2`)
- `status_class` (`ok|error|timeout|throttled`)

Optional, constrained dimensions:
- `route_group` (coarse buckets only)
- `service_component`

## 2.3 Cardinality limits

Hard limits to avoid metric explosion:
- no raw `poolId`, `marketId`, `wallet`, `requestId` labels in primary metrics,
- `route_group` must be capped to <= 20 values,
- `service_component` must be controlled enum <= 30 values,
- dynamic/free-form error strings must be normalized into fixed error classes.

Policy:
- any new label requires observability-owner approval and projected cardinality estimate.
- dashboards must prefer top-K panels or sampled traces for deep entity-level debugging.

---

## 3) Alert thresholds and burn-rate signals

## 3.1 Latency thresholds (per chain)

Baseline alert tiers:
- **warning**: p95 latency exceeds budget by >20% for 10 min
- **high**: p95 exceeds budget by >35% for 10 min or p99 exceeds by >50%
- **critical**: p95 exceeds budget by >50% for 15 min or trade-critical path unavailable

## 3.2 Error-rate thresholds (per chain)

- **warning**: error rate > 1% for 10 min
- **high**: error rate > 2.5% for 10 min
- **critical**: error rate > 5% for 5 min or sustained write-path failure

## 3.3 Burn-rate SLO signals

Use multi-window burn-rate signals for data-plane SLO:

Example policy (adapt to chosen SLO target):
- fast burn check: 5m/1h window pair
- slow burn check: 30m/6h window pair

Trigger guidance:
- page when both fast and slow burn exceed configured multipliers,
- warn when slow burn only exceeds threshold,
- suppress duplicate pages when incident already open for same chain/severity.

## 3.4 Alert routing

Routing by severity:
- warning -> channel notification + dashboard annotation
- high -> on-call engineer page
- critical -> incident commander + platform/data owners

All alerts must include:
- affected chain,
- dominant failure mode,
- top drill-down links,
- last change/deploy marker context.

---

## 4) Operator drill-down paths

## 4.1 Overview to detail path

Required drill path sequence:
1. **Global overview**
- chain health tiles with latency/error summary

2. **Per-chain detail**
- latency percentile trends
- error class breakdown
- freshness lag and breaker states

3. **Dependency view**
- provider-tier contribution (`P0/P1/P2`)
- timeout/rate-limit split

4. **Operation-class view**
- read vs write-prep vs broadcast behavior

5. **Incident trace linkouts**
- logs/traces for representative failing requests
- runbook shortcuts and mitigation toggles

## 4.2 Required dashboard interactions

Operators must be able to:
- filter by `chain_id` quickly,
- pivot time window presets (15m, 1h, 6h, 24h),
- compare chain vs platform baseline,
- open top error classes and provider contributors in one click,
- annotate incidents and correlate with deploy events.

## 4.3 Runbook integration

Each per-chain panel should link to:
- stale-data warning runbook,
- chain/RPC failover runbook,
- rollback/kill-switch policy,
- incident checklist for degraded write path.

---

## 5) Data quality and operational safeguards

- enforce consistent metric naming + units (`ms`, `%`, ratio),
- verify time sync and timestamp quality for all telemetry sources,
- reject dashboards that mix incompatible aggregation windows without labels,
- include “data delayed” indicator when telemetry pipeline itself is stale.

Operational checks:
- weekly review of top cardinality contributors,
- monthly threshold tuning using incident/postmortem data,
- dashboard load-time budget to keep operator UX responsive.

---

## 6) QA checklist

1. verify core metrics present for each supported chain
2. verify cardinality limits enforced and no high-cardinality labels leak in
3. verify alert thresholds trigger correctly in simulation
4. verify burn-rate calculations and multi-window logic
5. verify drill-down links resolve to expected chain/provider/operation views
6. verify runbook and incident annotation integrations

---

## 7) Acceptance mapping (T711)

- **Core metrics and cardinality limits**
  - Covered in section 2

- **Alert thresholds and burn-rate signals**
  - Covered in section 3

- **Operator drill-down paths**
  - Covered in section 4
