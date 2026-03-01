# WEBREDO-M1-10 — Shared Feature-Flag Rollout Plan

Date: 2026-03-01  
Task: T630  
Parent: T596 (META-1)

## Objective

Define a **single shared feature-flag system** for all Futarchy web surfaces (`landing`, `townhall`, `markets`, `fao`) that supports:

- staged rollout and canary control,
- deterministic and default-safe evaluation,
- emergency disable and rollback,
- complete auditability of changes and exposure.

---

## 1) Shared package + operating boundary

Target package: `packages/feature-flags`

Core modules:

- `src/registry/` — typed flag definitions, ownership, lifecycle metadata.
- `src/evaluator/` — rule evaluation + deterministic bucketing.
- `src/provider/` — config source chain (remote snapshot, local signed fallback, compile-time defaults).
- `src/safety/` — default-safe fallback and kill-switch precedence.
- `src/audit/` — immutable mutation audit events and rollout transition events.
- `src/telemetry/` — exposure counters and fallback/killswitch signals.
- `src/testing/` — simulation fixtures for rollout and rollback.

Required shared APIs:

- `isEnabled(flagKey, context)`
- `getVariant(flagKey, context)`
- `evaluateAll(context)`
- `getFlagMetadata(flagKey)`
- `setOverride(flagKey, value, reason, actor)` (ops/admin paths only; always audited)

Rule: app code cannot evaluate ad-hoc environment toggles for launch-critical behavior; all runtime gates must use this package.

---

## 2) Flag lifecycle model

## 2.1 Lifecycle states

1. `draft` — design not ready for runtime.
2. `approved` — definition reviewed and allowed for staging use.
3. `canary` — active under constrained targeting (allowlist/low percentage).
4. `ramp` — progressive increase with explicit gates.
5. `general` — broadly enabled (target 100% scope for intended audience).
6. `sunset` — deprecating; reads allowed, new dependencies forbidden.
7. `retired` — removed from runtime and code path.

## 2.2 Required metadata per flag

- `key` (stable, namespaced)
- `description`
- `ownerTeam` + `ownerDri`
- `surfaceScope` (`shared|landing|townhall|markets|fao`)
- `flagType` (`boolean|variant|kill_switch|ops_guard`)
- `riskClass` (`low|medium|high|critical`)
- `defaultPolicy` (`safe_off|safe_on`) with explicit justification
- `createdAt`, `expiresAt` (TTL required for non-permanent flags)
- `rollbackPlanRef` (runbook/issue link)
- `linkedMetrics` (gate KPI identifiers)
- `changeTicketRef` (required on lifecycle transitions beyond `draft`)

## 2.3 Lifecycle guardrails

- `high/critical` flags must pass through `canary` before `general` (except emergency hotfix, which requires incident reference).
- No promotion to `ramp/general` without gate metrics attached.
- `sunset` flags must be deleted from code within cleanup SLA (default: 2 sprints).
- CI fails if new flag is missing owner, TTL, default policy, or rollback plan.

---

## 3) Targeting model (canary + progressive rollout)

Targeting dimensions supported in context:

- `surface` (`landing|townhall|markets|fao`)
- `environment` (`local|staging|prod`)
- `chainId`
- `walletMode` (`eoa|safe|walletconnect|none`)
- `role` (`admin|operator|user|anonymous`)
- `accountBucket` (stable privacy-safe hash bucket)
- `region` (if policy-compliant)
- `appVersion` / `clientVersion`
- `requestType` (`read|write|high_risk_write`)

Evaluation precedence:

1. emergency kill-switches
2. explicit deny rules
3. explicit allow rules
4. percentage rollout rules (stable bucket)
5. default policy (`safe_off` preferred)

Determinism requirements:

- For a given `(flagKey, context, snapshotVersion)`, evaluation must be deterministic.
- Percentage rollout uses stable hash to avoid user flapping.
- Telemetry includes `snapshotVersion` for traceability.

---

## 4) Default-safe behavior (required)

Principle: **fail closed for risky behavior**.

When provider data is unavailable, stale, invalid, or unsigned:

- `high|critical` flags -> force `safe_off`
- `kill_switch` flags -> preserve last-known-safe `off-path` behavior
- `low-risk` UX flags may use `safe_on` only if explicitly declared in registry

When flag is unknown:

- return compile-time registry default
- emit `flag_unknown` telemetry
- never auto-create runtime flags from remote payload

When context is incomplete:

- evaluate via conservative branch (deny high-risk write)
- emit `context_incomplete` signal

### 4.1 Default-safe matrix by flag class

- `kill_switch`: defaults to **protective mode** (`enabled` means "stop hazardous path"); if uncertain, keep protection on.
- `ops_guard` for writes/transactions: default `off` (operation blocked unless explicitly enabled).
- `boolean` UX/read-path flags: default `off` unless registry explicitly marks `safe_on`.
- `variant` flags: default to control variant (`control` / existing stable path).
- Unknown flag class: treat as `high-risk boolean` and force `off`.

---

## 5) Canary and ramp protocol

Recommended progression for medium/high-risk changes:

1. `staging` at 100%
2. `prod` operator allowlist
3. `prod` 1%
4. `prod` 5%
5. `prod` 25%
6. `prod` 50%
7. `prod` 100%

Promotion gate (all must pass over observation window):

- error rate below threshold
- p95 latency within SLO budget
- no unresolved critical incident linked to flag
- no increase in tx-funnel drop-off (where applicable)

Any gate failure freezes progression and opens rollback decision.

---

## 6) Emergency disable + rollback controls

## 6.1 Kill-switch layers

- **global kill switch**: disables hazardous write paths platform-wide.
- **domain kill switch**: e.g., tx orchestration, approvals, quote submission.
- **operation kill switch**: specific high-risk action class.

## 6.2 Rollback mechanics

- Instant flag disable from control plane (single-flag rollback).
- Atomic rollback bundles for coupled flags (all-or-nothing apply).
- Local signed fallback snapshot available if remote control plane fails.
- Optional env/file emergency override for break-glass operations (time-limited and audited).

## 6.3 Operational constraints

- Kill-switch path must work even during partial outage.
- Rollback action must include reason, actor, incident/change reference.
- Emergency overrides auto-expire unless renewed with justification.

---

## 7) Auditability and observability

All flag mutations emit immutable audit records with:

- `flagKey`
- previous/new rule hash and effective scope
- actor identity (human/service principal)
- reason + ticket/incident reference
- timestamp
- environment/surface
- lifecycle transition (if any)

Mandatory telemetry:

- exposure counts per flag/variant/surface
- fallback/default-safe invocation counts
- kill-switch activation counts and duration
- stale snapshot detections
- rollout-stage KPI outcomes

Retention and access controls:

- audit log is append-only (no silent rewrite)
- access restricted to authorized ops/security roles
- audit export supports incident postmortems
- critical-flag state changes require two-party authorization (`actor` + `approver`) and both identities are logged

### 7.1 Rollback accountability controls

- rollback events are first-class audit records (not just generic flag edits)
- every rollback must include `rollbackMode` (`single|bundle|global`), `blastRadiusEstimate`, and `incidentRef`
- weekly rollback drill required in staging; drill events are audited and reviewed in ops retro

---

## 8) Runtime config and provider chain

Provider resolution order:

1. in-memory active snapshot
2. remote signed snapshot
3. local signed snapshot fallback
4. compile-time defaults

Runtime requirements:

- snapshot signature/version validation before activation
- bounded refresh interval + jitter
- per-request snapshot pinning (no mid-request drift)
- stale threshold emits alert and enters degraded-safe mode

---

## 9) Governance + hygiene

- Flag review included in release checklist for affected surfaces.
- Weekly stale-flag report (expired, ownerless, long-lived canary).
- Monthly cleanup review for flags in `sunset` > SLA.
- New feature PRs must declare whether they introduce/consume flags.

---

## 10) Verification strategy

## 10.1 Evaluator tests

- precedence tests (`kill > deny > allow > percentage > default`)
- deterministic bucket assignment tests
- missing-context and unknown-flag safety tests

## 10.2 Rollout tests

- staged ramp simulation with gate pass/fail branches
- canary freeze behavior on SLO breach
- rollback bundle atomicity

## 10.3 Resilience tests

- remote provider outage -> fallback snapshot/default-safe mode
- invalid signature -> reject snapshot + alert
- stale snapshot -> degraded-safe mode + telemetry

## 10.4 Audit tests

- every mutation creates immutable audit event
- mutation without reason/ticket rejected
- emergency path tagged and high-priority logged

---

## 11) Acceptance mapping

This plan satisfies T630 acceptance:

- **Flag lifecycle model**: defined state machine (`draft -> ... -> retired`), metadata contract, and transition guardrails.
- **Targeting dimensions + default-safe behavior**: explicit context dimensions, deterministic precedence, and fail-closed rules.
- **Auditability + rollback controls**: immutable audit trail, kill-switch layers, atomic rollback bundles, and outage-safe fallback path.
