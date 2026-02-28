# WEBREDO-M1-10 — Feature-Flag System for Staged Rollout Plan

Date: 2026-02-26  
Task: T630  
Parent: T596 (META-1)

## Objective

Design a shared feature-flag system for all Futarchy apps/packages enabling:

- progressive/canary rollout,
- emergency disable (kill-switch) controls,
- deterministic default-safe evaluation,
- auditable flag changes with rollback paths.

---

## 1) Shared package boundary

Target package: `packages/feature-flags`

Modules:

- `src/model/`
  - flag definitions, lifecycle states, ownership metadata
- `src/evaluator/`
  - deterministic rule evaluation and bucketing
- `src/providers/`
  - local/static provider
  - remote control-plane provider (optional)
- `src/audit/`
  - immutable audit event emitter adapters
- `src/safety/`
  - default-safe fallback, kill-switch semantics
- `src/testing/`
  - deterministic fixtures and rule simulation harness

Core API:
- `isEnabled(flagKey, context)`
- `getVariant(flagKey, context)`
- `evaluateAll(context)`
- `getFlagMetadata(flagKey)`

---

## 2) Flag lifecycle model

Lifecycle states:

1. `proposed`
2. `approved`
3. `active_canary`
4. `active_general`
5. `stabilizing`
6. `sunset_pending`
7. `retired`

Required metadata per flag:

- `key`
- `owner` (team/person)
- `type` (`boolean|multivariate|kill_switch|ops_guard`)
- `surfaceScope` (`markets|townhall|fao|landing|shared`)
- `createdAt`, `expiresAt` (TTL mandatory)
- `riskClass` (`low|medium|high|critical`)
- `defaultPolicy` (`safe_off|safe_on`)
- `rollbackPlanRef`
- `linkedMetrics` (SLO/telemetry keys)

Lifecycle rules:
- no `active_general` without canary phase for `riskClass >= medium` (unless emergency patch override)
- every non-permanent flag needs expiration/cleanup owner
- `retired` flags removed from runtime evaluation path after deprecation window

---

## 3) Targeting dimensions

Supported targeting context dimensions:

- `surface` (app name)
- `environment` (`local|staging|prod`)
- `chainId`
- `walletMode` (`eoa|safe|walletconnect`)
- `accountHashBucket` (privacy-safe stable hash)
- `region` (if available and compliant)
- `clientVersion`/`appVersion`
- `role` (`admin|operator|user`)
- `requestType` (`read|write|high_risk_write`)

Rule precedence:
1. emergency kill-switch overrides
2. explicit deny rules
3. explicit allow rules
4. percentage rollout rules
5. default policy fallback

Determinism requirement:
- same `(flag, context)` must evaluate identically for session duration unless flagged refresh epoch changes.

---

## 4) Default-safe behavior

Principle: **fail closed for risky capabilities**.

When provider/config unavailable:
- for `riskClass high|critical` flags: evaluate to `safe_off`
- for low-risk UX flags: configurable `safe_on` allowed only if explicitly set

When flag undefined:
- evaluation returns default from compile-time registry
- runtime cannot create implicit unknown flags

When context missing:
- evaluator uses conservative fallback branch and emits `context_incomplete` telemetry

---

## 5) Canary and progressive rollout model

Rollout modes:

- fixed allowlist (accounts/roles)
- percentage rollout by stable hash bucket
- environment-gated rollout (staging -> prod)
- chain-gated rollout (e.g., gnosis first)

Suggested progression for medium/high risk flags:

1. `staging 100%`
2. `prod allowlist` (internal/operators)
3. `prod 1%`
4. `prod 5%`
5. `prod 25%`
6. `prod 100%`

Advancement gate:
- error and latency metrics under thresholds for minimum observation window
- no unresolved critical incidents linked to flag

---

## 6) Emergency disable and rollback controls

## 6.1 Kill-switch classes

- global kill switch (`shared`) for catastrophic regressions
- domain kill switch (`tx_orchestration`, `wallet_flow`, `chart_live_updates`, etc.)
- operation kill switch (`high_risk_write`)

## 6.2 Rollback controls

- instant remote toggle to `off` for target flag
- optional rollback bundle (set of dependent flags) applied atomically
- fallback static config if remote provider unreachable

## 6.3 Safety behavior

- kill-switch evaluation path must not depend on optional remote call success
- local emergency override file/env is allowed for ops with strict audit logging

---

## 7) Auditability requirements

Every flag change emits immutable audit event with:

- `flagKey`
- previous/new value or rule set hash
- actor identity (human/service)
- reason/change ticket
- timestamp
- environment/surface scope
- rollout stage transition

Audit sinks:
- append-only audit log store
- incident correlation ID when change is emergency-driven

Evaluation telemetry:
- aggregate exposure counts per variant
- fallback/default-safe invocation counts
- kill-switch trigger counts

---

## 8) Runtime architecture

Provider chain:

1. in-memory cache (current epoch)
2. remote provider snapshot (if enabled)
3. local signed snapshot fallback
4. compile-time defaults

Refresh policy:
- polling with jitter (server)
- event-stream or polling (client-safe subset)
- stale snapshot threshold emits `flags_stale` signal

Consistency model:
- per-request evaluation uses a single snapshot version
- snapshot version attached to telemetry for traceability

---

## 9) Governance and hygiene

- each flag has named owner + expiry date
- weekly stale-flag report (expired or orphaned)
- CI check fails if new flag lacks owner/expiry/defaultPolicy/rollbackPlanRef
- `retired` flags must be removed from code within defined cleanup SLA

---

## 10) Test strategy

## 10.1 Evaluator tests

- deterministic rule evaluation snapshots
- precedence tests (kill-switch > deny > allow > percentage > default)
- missing-context and provider-failure default-safe tests

## 10.2 Rollout tests

- bucket consistency tests across sessions
- staged rollout progression simulation
- rollback bundle atomicity tests

## 10.3 Audit tests

- every mutation creates audit record
- mutation without reason/ticket rejected
- emergency override path generates high-priority audit event

## 10.4 Resilience tests

- remote provider outage -> fallback snapshot/default behavior
- stale snapshot alerts and degraded-mode signaling

---

## 11) Adoption strategy

Phase 1:
- ship shared package with local/static provider and compile-time defaults

Phase 2:
- integrate remote provider for staging, then prod canary
- wire telemetry and audit sinks

Phase 3:
- enforce no ad hoc per-app flags outside shared package
- migrate existing env-toggle patterns to managed flags

---

## 12) Acceptance mapping

This plan satisfies T630 acceptance by defining:

- **Flag lifecycle model**: explicit state progression with metadata and governance rules.
- **Targeting + default-safe behavior**: supported dimensions, precedence, deterministic evaluation, fail-closed defaults.
- **Auditability + rollback controls**: immutable change logs, kill-switch controls, atomic rollback, and resilience behavior.
