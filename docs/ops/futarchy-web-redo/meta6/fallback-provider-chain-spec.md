# WEBREDO-M6-05 — Fallback Provider Chain Spec (checkpoint -> subgraph -> rpc)

Task: T705  
Parent: T601 (META-6)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Specify deterministic fallback provider chain policy for data access from checkpoint to subgraph to rpc, including failover conditions, retry/cooldown behavior, and rollback criteria.

Scope:
- deterministic failover order + trigger conditions,
- retry and cooldown policy per provider tier,
- rollback and escalation criteria when fallback quality degrades.

Non-goals:
- replacing provider implementations,
- introducing non-deterministic provider selection,
- bypassing data quality and consistency constraints.

---

## 2) Deterministic failover order + conditions (required)

### 2.1 Canonical provider priority order

Read/query provider order is fixed:
1. `checkpoint`
2. `subgraph`
3. `rpc`

No direct skip unless provider is administratively disabled by policy.

### 2.2 Provider capability matrix

Each provider declares capabilities:
- `supportsHistoricalRange`
- `supportsLatestSnapshot`
- `supportsPagination`
- `supportsConsistencyLevel` (`eventual|strong`)

Failover only considered to providers that satisfy required capability set for request type.

### 2.3 Provider health gate inputs

For each provider evaluate:
- availability status (`healthy|degraded|critical|unknown`)
- latency p95
- error rate (rolling 5m)
- staleness/freshness lag
- consistency check result against expected invariants

### 2.4 Failover trigger conditions

Failover to next provider when current provider meets any hard trigger:
- status `critical` or `unknown` for > grace window,
- timeout beyond request deadline,
- error class `UPSTREAM_TIMEOUT|UPSTREAM_UNAVAILABLE|DATA_INCONSISTENT`,
- freshness lag exceeds hard threshold for request class,
- response schema/contract violation.

Soft degraded triggers (may still serve with warning):
- degraded latency/error but within degraded tolerance,
- freshness lag above preferred but below hard threshold.

### 2.5 Deterministic selection algorithm

For each request:
1. normalize request + derive required capabilities,
2. evaluate provider list in canonical order,
3. pick first provider passing hard health gates,
4. if selected provider degraded, annotate degraded metadata,
5. if none pass, return explicit failure with attempted-provider diagnostics.

Fail-closed selection rule:
- provider selection MUST be deterministic for identical request + provider-health snapshot,
- when request consistency is `strong`, stale/unknown providers are non-eligible even if lower tiers are fresher but unverifiable.

### 2.6 Data quality precedence

If lower-priority provider returns fresher but inconsistent data vs higher-priority validated source:
- prefer consistency policy over freshness for strong-consistency requests,
- for eventual-consistency requests, allow fresher response with explicit `consistency=eventual` and warning.

### 2.7 Response provenance fields

Every response must include:
- `providerUsed`
- `providerAttemptOrder[]`
- `fallbackDepth` (0/1/2)
- `providerAsOf`
- `stalenessClass`
- `consistencyClass`

---

## 3) Retry/cooldown policy (required)

### 3.1 Per-provider retry policy

Within a provider tier, retry for transient failures:
- max 2 immediate retries per tier,
- backoff per retry: 100ms -> 300ms (+ jitter),
- do not retry non-retryable error classes (schema invalid, auth invalid, deterministic data mismatch).

### 3.2 Tier-switch retry policy

After tier retries exhausted:
- switch to next provider tier,
- continue request using remaining global deadline budget,
- record tier switch reason.

### 3.3 Cooldown windows

After provider hard-failure event:
- mark provider in cooldown (`cooldownUntil`) for request class,
- checkpoint cooldown: 30s baseline,
- subgraph cooldown: 20s baseline,
- rpc cooldown: 10s baseline.

Cooldown may be extended by repeated failures with capped exponential growth.

### 3.4 Half-open recovery probes

When cooldown expires:
- provider enters half-open test state,
- route limited probe traffic,
- require `n` consecutive successes before full reinstatement,
- on failure, return to cooldown.

### 3.5 Global request deadline policy

- request carries hard deadline budget,
- tier retries + switches must respect deadline,
- if deadline exhausted, return deterministic timeout error with attempts metadata.

### 3.6 Retry suppression rules

Suppress retries when:
- client cancelled request,
- request marked non-idempotent (if applicable),
- system in incident mode that disallows tier churn.

---

## 4) Rollback criteria when fallback quality degrades (required)

### 4.1 Fallback quality signals

Track quality during fallback usage:
- sustained high staleness
- elevated inconsistency rate
- latency breach rate
- error budget burn
- mismatch vs cross-check reference samples

### 4.2 Rollback objective

Rollback means moving traffic back toward higher-priority providers once quality recovers, while avoiding flapping and regressions.

### 4.3 Rollback eligibility criteria

Rollback to previous higher-priority tier allowed when:
- candidate tier healthy for recovery window,
- consistency checks pass,
- freshness and latency within thresholds,
- no active incident lock preventing rollback.

### 4.4 Rollback execution strategy

- staged rollback (canary percentage -> ramp),
- monitor quality deltas at each stage,
- abort rollback and revert to fallback tier on threshold breach,
- log rollback transition with reason.

### 4.5 Fallback degradation escalation

Escalate when:
- currently active fallback tier becomes degraded beyond hard thresholds,
- deepest tier (`rpc`) cannot satisfy request quality policy,
- repeated fallback oscillation exceeds flapping threshold.

Escalation payload includes:
- request class impacted,
- provider states and cooldowns,
- quality metrics deltas,
- user impact severity,
- recommended operator action.

### 4.6 Safe-fail behavior when all tiers fail

If all tiers fail quality gates:
- return explicit `NO_PROVIDER_AVAILABLE` or `DATA_QUALITY_UNACCEPTABLE`,
- include attempted providers + reason codes,
- avoid silent stale data return for strong-consistency paths.

---

## 5) Error taxonomy

Canonical error codes:
- `PROVIDER_TIMEOUT`
- `PROVIDER_UNAVAILABLE`
- `PROVIDER_DATA_INCONSISTENT`
- `PROVIDER_STALE_HARD_LIMIT`
- `PROVIDER_SCHEMA_INVALID`
- `NO_PROVIDER_AVAILABLE`
- `FALLBACK_DEGRADED_ESCALATED`

Each error must include:
- `errorCode`
- `providerUsed`
- `attemptedProviders[]`
- `retryCount`
- `fallbackDepth`
- `traceId`

---

## 6) Auditability and observability

Required events:
- `provider_selected`
- `provider_retry`
- `provider_failover`
- `provider_cooldown_started`
- `provider_half_open_probe`
- `provider_rollback_started`
- `provider_rollback_aborted`
- `provider_escalation_triggered`

Required dimensions:
- requestClass
- provider
- fallbackDepth
- latencyMs
- stalenessMs
- consistencyResult
- cooldownMs

---

## 7) Validation scenarios

1. Checkpoint timeout, subgraph healthy:
   - failover checkpoint -> subgraph with retry metadata.
2. Subgraph stale hard-limit, rpc fresh:
   - failover to rpc with staleness reason.
3. Checkpoint recovers after cooldown:
   - half-open probe passes and staged rollback completes.
4. All tiers degraded:
   - explicit no-provider-quality error with escalation.
5. Flapping between checkpoint/subgraph:
   - cooldown and rollback gating prevent oscillation.

---

## 8) Acceptance mapping

- **Deterministic failover order + conditions** → Section 2 defines fixed provider order, health gates, selection algorithm, and provenance fields.
- **Retry/cooldown policy** → Section 3 defines per-tier retries, cooldown windows, half-open recovery, and deadline-aware behavior.
- **Rollback criteria when fallback quality degrades** → Section 4 defines rollback eligibility/execution, degradation escalation, and safe-fail semantics.
