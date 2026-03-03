# WEBREDO-M6-03 — Registry + Candles Health Probes Spec

Task: T703  
Parent: T601 (META-6)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Specify health probes and SLO checks for registry and candles services with deterministic degraded-state behavior and incident escalation hooks.

Scope:
- probe endpoints, payloads, and threshold policy,
- degraded-state detection and consumer-facing behavior,
- alerting/escalation integration contract.

Non-goals:
- replacing infra observability stack,
- defining non-health product analytics,
- provider-specific probe implementation internals.

---

## 2) Probe endpoints and thresholds (required)

### 2.1 Service probe endpoints

Registry service endpoints:
- `GET /health/live` (liveness)
- `GET /health/ready` (readiness)
- `GET /health/slo` (SLO-oriented probe details)

Candles service endpoints:
- `GET /health/live`
- `GET /health/ready`
- `GET /health/slo`

Optional deep diagnostics endpoint (operator-only):
- `GET /health/diagnostics`

### 2.2 Probe response contract

Each probe response must include:
- `service` (`registry|candles`)
- `status` (`healthy|degraded|critical|unknown`)
- `asOf`
- `checks[]` with per-check:
  - `name`
  - `status`
  - `latencyMs`
  - `thresholdMs`
  - `errorRatePct`
  - `thresholdErrorRatePct`
  - `stalenessMs` (if data freshness check)
  - `thresholdStalenessMs`
  - `reasonCode`
- `version`
- `policyVersion`

### 2.3 Registry probe checks

Mandatory checks:
- dependency store connectivity
- registry read latency
- registry write-path readiness (if enabled)
- data freshness for latest registry snapshot

Baseline thresholds (configurable, policy-versioned):
- p95 read latency <= 400ms healthy, <= 900ms degraded, >900ms critical
- error rate (5m) < 1% healthy, < 5% degraded, >= 5% critical
- snapshot staleness <= 15s healthy, <= 60s degraded, > 60s critical

### 2.4 Candles probe checks

Mandatory checks:
- ingestion stream connectivity
- candle compute latency
- latest candle publication freshness
- query API latency

Baseline thresholds:
- p95 query latency <= 500ms healthy, <= 1200ms degraded, >1200ms critical
- ingest/publish error rate (5m) < 1% healthy, < 4% degraded, >= 4% critical
- latest candle staleness <= 10s healthy, <= 45s degraded, >45s critical

### 2.5 SLO probe rollups

`/health/slo` must include rolling windows:
- 5m
- 1h
- 24h

Required SLO rollup fields:
- availabilityPct
- latencyP95Ms
- latencyP99Ms
- freshnessBreachCount
- errorBudgetRemainingPct

### 2.6 Probe cadence

- liveness checks: every 10s
- readiness checks: every 15s
- SLO rollup updates: every 60s

Backoff under transport failure:
- 10s -> 20s -> 40s (cap 60s) with jitter.

---

## 3) Degraded-state policy (required)

### 3.1 State derivation rules

Service state is derived by worst check severity, with critical-path weighting:
- any critical check in critical path => service critical,
- two or more degraded checks => service degraded,
- all healthy => healthy,
- no trustworthy checks => unknown.

Critical path checks:
- registry: store connectivity, snapshot freshness
- candles: ingestion connectivity, publication freshness

### 3.2 Consumer behavior in degraded states

Registry degraded:
- allow reads with warning metadata,
- gate write/registration operations by risk policy.

Registry critical/unknown:
- block unsafe write actions,
- serve last-known-good read snapshots with stale marker where possible.

Fail-closed readiness rule:
- `/health/ready` MUST return non-ready whenever any critical-path check is `critical|unknown`; readiness MUST NOT be inferred from liveness-only success.

Candles degraded:
- allow chart reads with stale indicator and reduced confidence,
- disable freshness-dependent trading hints.

Candles critical/unknown:
- stop claiming live-candle reliability,
- degrade chart features to historical/cache-only mode when available.

### 3.3 Transition smoothing

To reduce flapping:
- require 2 consecutive failing probe intervals before upshifting severity,
- require 2 consecutive healthy intervals before downshifting severity,
- track and expose transition counts in last 30 minutes.

### 3.4 User/operator messaging policy

Status messaging must include:
- deterministic `reasonCode`
- impact statement
- suggested next step (`retry`, `wait`, `contact operator`, `view incident`)

Never present degraded or stale outputs as fully live/healthy.

### 3.5 Degraded mode metadata contract

When degraded/critical/unknown, include:
- `degraded=true`
- `degradedSince`
- `impactLevel` (`low|medium|high`)
- `fallbackMode` (`none|lkg_cache|read_only|disabled`)

---

## 4) Alerting/escalation hooks (required)

### 4.1 Alert trigger thresholds

Trigger alert/escalation when:
- service critical > 2 minutes,
- unknown > 3 minutes on critical-path checks,
- error budget burn rate exceeds configured threshold,
- status flapping > 8 transitions / 30 minutes.

### 4.2 Alert payload contract

Escalation payload must include:
- `incidentCandidateId`
- `service`
- `currentStatus`
- `triggerType`
- `triggeredAt`
- `failedChecks[]`
- `sloWindowMetrics`
- `errorBudgetRemainingPct`
- `impactSummary`
- `policyVersion`

### 4.3 Hook integration points

Hooks support:
- on-call paging channel
- incident management queue
- webhook/event stream for automation

All hook deliveries must carry stable correlation IDs (`requestId`, `traceId`, `incidentCandidateId`).

### 4.4 Escalation states

Escalation lifecycle:
- `triggered`
- `acknowledged`
- `mitigating`
- `resolved`

UI and API should surface current incident state and reference ID.

### 4.5 De-escalation criteria

De-escalate when:
- service returns healthy and remains stable for configured recovery window,
- failing checks cleared,
- operator/system acknowledgment recorded.

---

## 5) Auditability and observability

Required events:
- `health_probe_run`
- `health_status_changed`
- `health_slo_breach`
- `health_alert_triggered`
- `health_alert_resolved`

Required dimensions:
- service
- checkName
- statusBefore/statusAfter
- latencyMs
- errorRatePct
- stalenessMs
- policyVersion

---

## 6) Validation scenarios

1. Registry store latency spike:
   - service transitions healthy -> degraded by threshold policy.
2. Candles ingest outage:
   - critical state reached after transition smoothing window.
3. Probe transport failure with no trusted fallback:
   - state becomes unknown and escalation timer starts.
4. Recovery from critical:
   - state downshifts only after consecutive healthy intervals.
5. Repeated flapping:
   - flapping-based alert hook triggers with transition metrics.

---

## 7) Acceptance mapping

- **Probe endpoints and thresholds** → Section 2 defines endpoint set, response contract, service checks, thresholds, and probe cadence.
- **Degraded-state policy** → Section 3 defines deterministic state derivation, consumer behavior, transition smoothing, and degraded metadata.
- **Alerting/escalation hooks** → Section 4 defines trigger criteria, escalation payload, integration points, lifecycle states, and de-escalation.
