# WEBREDO-M7-08 — API abuse and rate control spec

Date: 2026-02-28  
Task: T720  
Parent: T602 (META-7)

## Objective

Define endpoint-level abuse prevention and rate limiting controls for critical APIs, including quota/burst policy, detection heuristics, and deterministic blocked/limited response and escalation behavior.

---

## 1) Scope

In scope:
- endpoint-level quotas and burst limits,
- abuse detection heuristics and risk scoring,
- blocked/limited response policy and escalation workflows.

Out of scope:
- WAF vendor-specific rule syntax,
- unrelated authN/authZ model redesign.

---

## 2) Endpoint-level quotas and burst limits (required)

### 2.1 Principal dimensions

Rate controls must apply across explicit principals:
- IP / CIDR,
- API key / app id,
- user/account id (when authenticated),
- endpoint route + method,
- tenant/workspace scope (multi-tenant paths).

Controls should support hierarchical precedence (global -> endpoint -> principal override).

### 2.2 Quota windows and burst model

Each protected endpoint must define:
- sustained quota (requests per minute/hour),
- burst allowance (short window token bucket/leaky bucket),
- concurrent request cap,
- payload-size cap where relevant.

Policy values must be explicit, versioned, and environment-partitioned.

### 2.3 Endpoint policy tiers

Recommended tiering:
- Tier 0 (public read): moderate quota + controlled burst,
- Tier 1 (state-changing): stricter sustained + lower burst,
- Tier 2 (sensitive/expensive): strict quota, low concurrency, optional challenge/gating,
- Tier 3 (admin/internal): allowlisted access + tight quotas.

### 2.4 Fairness and starvation protection

Policy must prevent noisy-neighbor starvation:
- per-tenant ceilings in addition to global limits,
- reserve capacity for privileged/system operations,
- adaptive throttling before hard block when safe.

### 2.5 Retry and backoff hints

When limited, API responses must include deterministic hints:
- `Retry-After`,
- remaining quota metadata where safe,
- recommended exponential backoff guidance for clients.

---

## 3) Abuse detection heuristics (required)

### 3.1 Detection signal families

Minimum heuristic signals:
- request velocity anomalies (sudden spikes),
- high error/4xx/5xx ratio patterns,
- endpoint traversal/scanning behavior,
- repeated token/key rotation from same network fingerprint,
- abnormal payload entropy/shape anomalies,
- repeated near-limit behavior across multiple principals.

### 3.2 Correlation and scoring

Abuse scoring must combine signals over sliding windows:
- weighted risk score per principal and composite identity,
- decay function for historical behavior,
- threshold bands for observe/throttle/block actions.

Scoring policy version must be logged with each decision.

### 3.3 Known-benign exception handling

False-positive controls:
- allowlist for trusted internal services,
- expected traffic profile exceptions (batch jobs, backfills),
- temporary suppression tickets with expiry.

No permanent silent bypass without audit trail.

### 3.4 Bot and automation heuristics

For public endpoints, heuristics may include:
- user-agent consistency checks,
- request header fingerprint coherence,
- repeated identical payload signatures,
- challenge/verification trigger when risk score exceeds threshold.

### 3.5 Drift monitoring

Heuristic quality must be monitored:
- precision/recall proxy metrics,
- false-positive incident counts,
- top heuristic contributors by block/throttle volume,
- periodic threshold recalibration process.

---

## 4) Blocked/limited response policy and escalation (required)

### 4.1 Response classes

Define deterministic action classes:
- `ALLOW` (normal),
- `LIMIT` (429 throttled),
- `BLOCK` (403/429 per policy class),
- `CHALLENGE` (optional step-up verification for eligible surfaces).

Action must map directly from score + quota state.

### 4.2 HTTP/status and payload contract

Response policy:
- 429 for quota/burst exhaustion,
- 403 for hard abuse block policy where appropriate,
- stable machine-readable error codes (`rate_limited`, `abuse_blocked`, `challenge_required`),
- correlation id included for support/escalation.

Do not leak sensitive internals in error payloads.

### 4.3 Escalation thresholds

Escalate when:
- high-severity block volume crosses threshold,
- coordinated multi-principal abuse pattern detected,
- protected Tier 2/3 endpoints targeted repeatedly,
- anomaly persists beyond configured duration.

Escalations route to on-call + security incident channel.

### 4.4 Automated mitigation ladder

Mitigation order (fail-safe):
1. tighten per-principal throttle,
2. temporary block window,
3. wider network/range block if coordinated,
4. emergency endpoint-level guard mode.

Every step must be reversible and audited.

### 4.5 Recovery and unblock policy

Unblock/recovery requires:
- cooldown expiration or manual analyst release,
- verification that abuse signals dropped below threshold,
- optional progressive restoration (block -> limit -> allow),
- post-incident review for rule tuning.

---

## 5) Observability and audit requirements

Emit structured events for:
- `rate_control.limit_applied`,
- `rate_control.block_applied`,
- `abuse_score.threshold_crossed`,
- `abuse_mitigation.escalated`,
- `abuse_mitigation.recovered`.

Required fields:
- principal dimensions,
- endpoint/method,
- quota window and counters,
- heuristic score + matched signals,
- action class,
- policy version,
- timestamp + correlation id.

---

## 6) QA checklist

Must verify:
- endpoint-level quotas/bursts enforced by declared tiers,
- heuristics detect synthetic abuse scenarios with bounded false positives,
- limited/blocked responses follow stable contract,
- escalation and recovery paths are auditable and repeatable.

---

## 7) Acceptance mapping

This spec satisfies T720 acceptance by defining:

- **Endpoint-level quotas and burst limits**: principal dimensions, quota windows, burst/concurrency controls, endpoint tiering, and retry/backoff signaling.
- **Abuse detection heuristics**: signal families, correlated scoring model, exception handling, bot heuristics, and drift monitoring.
- **Blocked/limited response policy and escalation**: deterministic action classes, status/payload contracts, escalation thresholds, mitigation ladder, and recovery policy.
