# WEBREDO-M7-08 — API Abuse Prevention and Rate Control Spec

Date: 2026-03-03 UTC  
Task: T720  
Parent: T602 (META-7)  
Status: Execution-ready

## Objective

Define enforceable abuse prevention controls for critical APIs, including endpoint-level quotas and burst limits, abuse detection heuristics, and deterministic blocked/limited response plus escalation policy.

---

## 1) Scope and principles

In scope:
- request-rate controls (sustained + burst) by endpoint and principal,
- abuse scoring and mitigation decisions,
- response contracts for throttled or blocked traffic,
- escalation and incident handling for sustained abuse.

Out of scope:
- vendor-specific WAF syntax,
- auth model redesign,
- anti-phishing UI controls (covered in M7-04).

Control principles:
- **Deterministic:** same state + same inputs => same enforcement outcome.
- **Layered:** quota checks and abuse checks run together.
- **Auditable:** every enforcement decision produces structured evidence.
- **Fail-safe:** uncertain/high-risk behavior degrades toward tighter controls, not permissive bypass.

---

## 2) Enforcement model

## 2.1 Protected principals

Rate and abuse controls must evaluate the following principal keys:
- source IP (and /24 network grouping),
- API key / client id,
- authenticated user id (if present),
- tenant/workspace id (if present),
- endpoint route + method.

Composite identity format:
- `principalFingerprint = hash(ip_group, api_key, user_id, tenant_id)`

Evaluation order:
1. allowlist/denylist checks,
2. quota and burst evaluation,
3. abuse score evaluation,
4. action mapping (`ALLOW|LIMIT|BLOCK|CHALLENGE`),
5. response contract + telemetry emission.

## 2.2 Endpoint sensitivity classes

Every endpoint must be assigned one of these classes:
- **E0 Public Read:** low-cost, read-only metadata.
- **E1 Authenticated Read:** user context reads, moderate compute.
- **E2 State Change:** creates/updates/deletes orders, votes, withdrawals.
- **E3 Privileged/Admin:** ops/internal endpoints, elevated blast radius.

No critical endpoint may remain unclassified.

## 2.3 Quotas, burst limits, and concurrency caps

Default policy baseline (unless endpoint-specific override is approved):

- **E0 Public Read**
  - per IP: 120 req/min sustained
  - per IP burst: 40 requests / 10s
  - concurrent in-flight per IP: 20
- **E1 Authenticated Read**
  - per user: 90 req/min
  - per API key burst: 30 / 10s
  - concurrent per user: 12
- **E2 State Change**
  - per user: 30 req/min
  - per API key burst: 10 / 10s
  - concurrent per user: 4
  - idempotency-key required on write endpoints
- **E3 Privileged/Admin**
  - allowlisted identities only
  - per identity: 12 req/min
  - burst: 4 / 10s
  - concurrent per identity: 2

Global tenant guardrail:
- tenant ceiling = 20% of shared cluster request budget in any rolling 60s window.

Emergency mode multiplier (incident toggle):
- reduce sustained quota to 0.5x and burst to 0.4x for targeted endpoint class or tenant.

## 2.4 Windowing and algorithm requirements

- Use token bucket for burst absorption and leaky-bucket/rolling-window for sustained rate.
- Quota windows: rolling 10s, 60s, and 1h.
- All limit counters must be maintained in a shared low-latency store (no per-pod isolated counters).
- Clock skew tolerance: +/-2s maximum.

---

## 3) Abuse detection heuristics

## 3.1 Signal families (minimum)

At minimum, abuse scoring must incorporate:
- velocity anomaly: sudden request acceleration vs baseline,
- error-shape anomaly: elevated 401/403/404/429 mix indicating probing,
- endpoint spray: high cardinality endpoint traversal in short windows,
- credential churn: frequent API key/token rotation from same IP group,
- payload entropy anomaly: repeated high-entropy or structurally malformed bodies,
- distributed near-limit behavior: multiple principals staying just under hard limits.

## 3.2 Scoring and thresholds

Risk score range: `0..100`, with decaying memory over 24h.

Action thresholds:
- `0-39` => `ALLOW`
- `40-64` => `LIMIT` (tighten active quota by 30%)
- `65-84` => `BLOCK` (temporary 15-minute block)
- `85-100` => `BLOCK` + escalation and optional broader network containment

Threshold crossing must be sticky for 5 minutes (hysteresis) to avoid oscillation.

## 3.3 False-positive controls

- explicit trusted-service allowlists for internal automation,
- exception profiles for approved batch jobs with expiry timestamp,
- suppression requires ticket id + owner + expiry; no permanent silent bypass.

## 3.4 Drift and quality monitoring

Track weekly:
- block-to-appeal ratio,
- percent of blocked principals later cleared as benign,
- top contributing heuristic signals by block volume,
- precision proxy by endpoint class (E0-E3).

If false-positive proxy > 3% for any class, trigger threshold review.

---

## 4) Response policy for limited/blocked requests

## 4.1 Action mapping

Possible enforcement actions:
- `ALLOW`: pass request.
- `LIMIT`: return HTTP 429 with retry hints.
- `BLOCK`: return HTTP 403 or 429 per endpoint policy.
- `CHALLENGE`: for eligible public/auth flows, require proof-of-work/captcha/step-up before retry.

Mapping source:
- hard quota exhaustion => `LIMIT`
- abuse score threshold >= 65 => `BLOCK`
- abuse score 40-64 on challenge-capable endpoint => `CHALLENGE` else `LIMIT`

Fail-closed enforcement rule:
- if quota backend or abuse-scoring service is unavailable for protected E2/E3 endpoints, default action is `LIMIT` (or `BLOCK` in emergency mode), never unconditional `ALLOW`.

## 4.2 Error payload contract

All non-allow responses must include:
- stable machine code: `rate_limited | abuse_blocked | challenge_required`,
- human-readable message without leaking detection internals,
- `correlation_id`,
- `retry_after_seconds` (for `LIMIT` and temporary `BLOCK`),
- optional `policy_version` for support diagnostics.

Example body:
```json
{
  "error": "rate_limited",
  "message": "Too many requests. Retry after the indicated delay.",
  "correlation_id": "rc_01J...",
  "retry_after_seconds": 18,
  "policy_version": "m7-abuse-v1"
}
```

## 4.3 Client backoff requirements

Client integration guidance (must be documented in SDKs):
- honor `Retry-After`/`retry_after_seconds`,
- exponential backoff with jitter (base 1s, cap 60s),
- stop retries after 5 consecutive `abuse_blocked` responses,
- include idempotency key for retried writes.

---

## 5) Escalation and incident handling

## 5.1 Escalation triggers

Raise security/ops escalation when any condition is met:
- >200 `BLOCK` actions in 5 minutes on E2/E3 endpoints,
- >3 tenants impacted by coordinated endpoint spray pattern,
- attack persists >15 minutes despite mitigation,
- privileged endpoint targeting from new autonomous network clusters.

## 5.2 Mitigation ladder

Apply in order, with telemetry at each step:
1. tighten per-principal quotas,
2. temporary principal block,
3. IP range containment (/24) when coordination confidence is high,
4. endpoint class emergency mode,
5. manual incident command review for wider controls.

Each step requires:
- reason code,
- actor (`system` or operator id),
- start time and planned expiry.

## 5.3 Recovery and unblock policy

Unblock flow:
- auto-expire temporary blocks unless renewed,
- move principal from `BLOCK` -> `LIMIT` for 10-minute probation,
- return to `ALLOW` only if risk score stays <40 during probation,
- open post-incident review ticket for recurring patterns.

---

## 6) Observability and audit requirements

Emit structured events:
- `api.rate.limit_applied`
- `api.rate.block_applied`
- `api.abuse.score_threshold_crossed`
- `api.abuse.escalation_triggered`
- `api.abuse.recovery_completed`

Minimum event fields:
- timestamp, endpoint, method,
- principal dimensions (hashed where required),
- current counters (10s/60s/1h),
- risk score and top matched signals,
- action and reason code,
- policy version,
- correlation/trace id.

Retention:
- hot logs: 30 days,
- cold/audit logs: 365 days for incident forensics.

---

## 7) Acceptance mapping (T720)

- **Endpoint-level quotas and burst limits:** covered in Sections 2.2-2.4 with endpoint classes, numeric defaults, burst/concurrency caps, and tenant ceilings.
- **Abuse detection heuristics:** covered in Sections 3.1-3.4 with signal families, risk scoring thresholds, exception handling, and drift monitoring.
- **Blocked/limited response policy and escalation:** covered in Sections 4 and 5 with action mapping, response contract, mitigation ladder, and recovery/unblock rules.

---

## 8) Implementation checklist

- [ ] Classify all critical endpoints into E0-E3.
- [ ] Configure quota + burst + concurrency policies in shared rate-control store.
- [ ] Implement score computation and threshold action mapping.
- [ ] Return standardized error payloads on `LIMIT/BLOCK/CHALLENGE`.
- [ ] Wire event telemetry and escalation trigger rules.
- [ ] Run load/abuse simulations and tune thresholds before production enablement.
